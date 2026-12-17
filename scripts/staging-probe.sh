#!/usr/bin/env bash
# Run only inside the disposable GitHub service-container job.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${DATABASE_URL:-}" == postgresql://paysure:paysure@127.0.0.1:5432/paysure_test ]]
export LIVE_MONEY_ENABLED=false PAYMENT_OPERATING_MODEL_APPROVED=false ROUTE_SETTLEMENT_APPROVED=false
export PUBLIC_HOST=localhost CLERK_HOST=identity.example.invalid
work=$(mktemp -d)
umask 077
openssl rand -hex 32 > "$work/secret"
export SECRET_KEY="$(cat "$work/secret")"
openssl req -x509 -newkey rsa:2048 -sha256 -days 1 -nodes -subj /CN=localhost \
  -addext subjectAltName=DNS:localhost -keyout "$work/tls_key" -out "$work/tls_certificate" 2>/dev/null
(cd backend && .venv/bin/python -m alembic upgrade head)
PYTHONPATH=backend backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log &
api=$!
name="paysure-probe-$GITHUB_RUN_ID"
cleanup() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  kill -TERM "$api" 2>/dev/null || true
  wait "$api" || true
}
trap cleanup EXIT
for i in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then break; fi
  sleep 1
done
docker run --rm -d --network host --add-host api:127.0.0.1 --name "$name" \
  -e PUBLIC_HOST -e CLERK_HOST \
  -v "$PWD/infra/deploy/nginx.conf:/etc/nginx/templates/default.conf.template:ro" \
  -v "$work/tls_certificate:/run/secrets/tls_certificate:ro" \
  -v "$work/tls_key:/run/secrets/tls_key:ro" nginx:1.28-alpine >/dev/null
probe() { curl --resolve localhost:443:127.0.0.1 --cacert "$work/tls_certificate" -sS "$@"; }
for i in $(seq 1 20); do
  if probe https://localhost/ >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$name" nginx -t
probe -D "$work/headers" https://localhost/ >/dev/null
grep -qi '^strict-transport-security:' "$work/headers"
grep -qi '^content-security-policy:' "$work/headers"
status=$(probe -o /dev/null -w '%{http_code}' https://localhost/api/v1/invoices/)
[[ "$status" == 401 || "$status" == 403 ]]
[[ "$(probe -D "$work/webhook" -X POST -o /dev/null -w '%{http_code}' https://localhost/payments/webhook)" == 503 ]]
grep -qi '^x-request-id:' "$work/webhook"
echo "TLS chain, CSP, HSTS, authorization and fail-closed webhook proxy verified"
