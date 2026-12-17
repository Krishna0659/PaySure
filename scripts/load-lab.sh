#!/usr/bin/env bash
set -euo pipefail
mkdir -p output/load
export PYTHONPATH=backend
run_case() (
  set -euo pipefail
  label="$1-$2"
  export PAYSURE_LOAD_FIXTURE=0
  if [[ "$1" == allocations ]]; then export PAYSURE_LOAD_FIXTURE=1; fi
  backend/.venv/bin/python -m tests.browser_server > "output/load/$label.log" 2>&1 &
  server=$!
  cleanup() {
    kill -TERM "$server" 2>/dev/null || true
    wait "$server" || true
  }
  trap cleanup EXIT
  for _ in $(seq 1 90); do
    if curl -fsS http://127.0.0.1:58110/test-invariants >/dev/null 2>&1; then break; fi
    if ! kill -0 "$server" 2>/dev/null; then
      grep -E '^[[:alnum:]_.]+(Error|Exception):' "output/load/$label.log" | cut -d: -f1 || true
      exit 1
    fi
    sleep 1
  done
  curl -fsS http://127.0.0.1:58110/test-invariants >/dev/null
  k6 run -e CASE="$2" --summary-export="output/load/$label.json" "scripts/$1.k6.js" &
  load=$!
  while kill -0 "$load" 2>/dev/null; do
    ps -o pcpu=,rss= -p "$server" >> "output/load/$label.samples" || true
    sleep .2
  done
  wait "$load"
  awk '{if($1>cpu) cpu=$1; if($2>rss) rss=$2} END{print "API peak lifetime CPU percent",cpu,"peak RSS KiB",rss}' "output/load/$label.samples"
)
failures=0
for pair in invoices:success invoices:reject allocations:success allocations:conflict; do
  set +e
  run_case "${pair%:*}" "${pair#*:}"
  result=$?
  set -e
  if (( result != 0 )); then echo "FAILED $pair"; failures=$((failures+1)); fi
done
exit "$failures"
