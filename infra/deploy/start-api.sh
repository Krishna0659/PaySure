#!/bin/sh
set -eu
: "${TRUSTED_PROXY_IPS:?Set the exact reverse-proxy IP or CIDR}"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips "$TRUSTED_PROXY_IPS" --no-access-log --timeout-graceful-shutdown 30 --ws-max-size 16384
