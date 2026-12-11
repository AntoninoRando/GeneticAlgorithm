#!/usr/bin/env bash
# Start the desktop app (app/): the onboarding guide, a run configurator,
# live monitoring and analysis.  Extra arguments go to `python3 -m app`:
#
#     scripts/app.sh                 open a window on http://127.0.0.1:8765
#     scripts/app.sh --no-open       serve only
#     scripts/app.sh --port 9000
#
# Which Python runs the app (and every job it starts): $GA_PYTHON, else
# .venv/bin/python, else python3.  Settings for one machine (for example a
# venv and a PYTHONPATH with the compiled module outside the repository) can
# go in ~/.config/ga-scheduler/app.env, which is read first if it exists:
#
#     GA_PYTHON=$HOME/.cache/ga-scheduler-env/venv/bin/python
#     export PYTHONPATH=$HOME/.cache/ga-scheduler-env/build
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

env_file="${XDG_CONFIG_HOME:-$HOME/.config}/ga-scheduler/app.env"
if [[ -f "$env_file" ]]; then
  # shellcheck source=/dev/null
  source "$env_file"
fi

py="${GA_PYTHON:-}"
if [[ -z "$py" ]]; then
  if [[ -x .venv/bin/python ]]; then py=.venv/bin/python; else py=python3; fi
fi
exec "$py" -m app "$@"
