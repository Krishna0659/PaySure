#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../backend"
# Canonical lock is uv.lock; these hashed exports also support pip installations.
uv export --frozen --no-emit-project --no-header --no-default-groups -o requirements.txt >/dev/null
uv export --frozen --no-emit-project --no-header --no-default-groups --all-extras -o requirements-providers.txt >/dev/null
uv export --frozen --no-emit-project --no-header --all-extras --group dev -o requirements-dev.txt >/dev/null
