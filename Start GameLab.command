#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  print "Create the virtual environment and install dependencies as described in README.md."
  exit 1
fi
.venv/bin/python scripts/serve_build.py fixtures/seeded-game --port 9151 &
fixture_pid=$!
trap 'kill "$fixture_pid" 2>/dev/null || true' EXIT INT TERM
print "Open http://127.0.0.1:9140/ and create a local account. Close this terminal to stop."
GAMELAB_WORKER=1 .venv/bin/python -m gamelab serve --port 9140
