#!/usr/bin/env bash
set -euo pipefail

TASK94_SOURCE_ROOT=/mnt/data/ywj/task94_weight_interp_20261019_source
TASK94_PYTHON=/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python

export PYTHONPATH="/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/skyrl_fc591_clean/skyrl-gym:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/pydeps_skyrl_fc591_20260927"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export PYTHONDONTWRITEBYTECODE=1

exec "$TASK94_PYTHON" "$TASK94_SOURCE_ROOT/task94_eval.py" "$@"
