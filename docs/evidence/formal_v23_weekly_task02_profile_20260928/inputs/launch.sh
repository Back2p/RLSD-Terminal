#!/usr/bin/env bash
set -uo pipefail
ROOT="/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928"
RUN_DIR="/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928/runs/task02_grpo_fullft_4task_seed17_update10001"
STATUS_DIR="$ROOT/status"
PYTHON="/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
SCRIPT="/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928/runtime/turn_credit_pilot_train.py"
CONFIG="/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928/configs/grpo_task02_resolved.json"
export PYTHONPATH="/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928/runtime:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/terminal_rlsd_diag_overlay_20260928_v1:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1
cd "$ROOT"
printf '%s\n' "$(date -Is)" > "$STATUS_DIR/start_time"
printf '%s\n' "$BASHPID" > "$STATUS_DIR/launcher_pid"
nvidia-smi --query-gpu=index,timestamp,memory.used,utilization.gpu,power.draw --format=csv,noheader,nounits -l 5 > "$RUN_DIR/gpu_telemetry.csv" 2> "$RUN_DIR/gpu_telemetry.stderr" &
GPU_SAMPLER_PID=$!
set +e
"$PYTHON" "$SCRIPT" --resolved-config "$CONFIG" > "$RUN_DIR/runner.log" 2>&1
RUN_RC=$?
set -e
kill "$GPU_SAMPLER_PID" 2>/dev/null || true
wait "$GPU_SAMPLER_PID" 2>/dev/null || true
printf '%s\n' "$RUN_RC" > "$STATUS_DIR/exit_code.tmp"
mv "$STATUS_DIR/exit_code.tmp" "$STATUS_DIR/exit_code"
printf '%s\n' "$(date -Is)" > "$STATUS_DIR/end_time"
exit "$RUN_RC"
