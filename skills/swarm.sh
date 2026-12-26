#!/usr/bin/env bash
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
venv=$(python3 - <<'PY'
import json,pathlib
files=list((pathlib.Path.home()/'.hermes/installs').glob('*/facts.json'))
if len(files)!=1: raise SystemExit('Check active Hermes installation')
print(json.loads(files[0].read_text())['packages']['venv']['environment'])
PY
)
export HERMES_HOME="$HOME/.hermes/profiles/swarm-pumper"
export PYTHONPATH="$(dirname "$venv")/workspace"
exec "$venv/bin/python" -B "$here/swarm.py" "$@"
