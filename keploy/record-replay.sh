#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! command -v keploy >/dev/null; then
    printf '%s\n' 'Keploy CLI is required. See keploy/README.md.' >&2
    exit 1
fi

run_dir="$(mktemp -d "${TMPDIR:-/tmp}/dueszero-keploy.XXXXXX")"
printf 'Keploy artifacts: %s\n' "$run_dir"
cd "$run_dir"
ln -s "$repo/backend" backend
export DATABASE_PATH="$run_dir/record.db"
export SECRET_KEY="disposable-local-recording-signing-key"
export ENVIRONMENT=development
export RECOVERY_MODEL_PROVIDER=deterministic
export CRUSTDATA_API_KEY= OLOSTEP_API_KEY= N8N_BASE_URL=
export PYTHONUNBUFFERED=1
port="${KEPLOY_TEST_PORT:-48182}"
app="backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port $port"
keploy record -c "$app" >record.log 2>&1 &
recorder=$!
trap 'kill -INT "$recorder" 2>/dev/null || true' EXIT
backend/.venv/bin/python "$repo/keploy/exercise.py" "http://127.0.0.1:$port"
kill -INT "$recorder"
wait "$recorder" || test "$?" -eq 130
trap - EXIT
test -n "$(find keploy -name 'test-*.yaml' -print -quit)"
export DATABASE_PATH="$run_dir/replay.db"
keploy test -c "$app" --delay 5
