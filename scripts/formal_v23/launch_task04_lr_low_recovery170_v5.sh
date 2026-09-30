#!/usr/bin/env bash
set -euo pipefail

# Protocol170 keeps this independent scientific path disabled. The Python
# helper checks the hard-coded switch before reading auth or creating outputs.
PYTHON="/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
LAUNCHER="$(cd "$(dirname "$0")" && pwd)/task04_lr_low_recovery170_launcher.py"
[[ -x "$PYTHON" && -f "$LAUNCHER" ]]
exec "$PYTHON" -B "$LAUNCHER" "$@"
