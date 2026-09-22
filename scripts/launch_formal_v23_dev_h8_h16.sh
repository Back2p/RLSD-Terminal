#!/usr/bin/env bash
set -euo pipefail

run_root=${1:?usage: launch_formal_v23_dev_h8_h16.sh OUTPUT_ROOT}
repo=/mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/repo
python=/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python
skyrl_root=/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream
pythonpath="$repo/src:$repo/scripts:$skyrl_root/skyrl-train:$skyrl_root/skyrl-gym"
log_path="${run_root}.log"

if [[ -e "$run_root" || -e "$log_path" ]]; then
  echo "refusing to reuse existing run root or log: $run_root" >&2
  exit 2
fi

nohup env PYTHONPATH="$pythonpath" "$python" \
  "$repo/scripts/formal_v23_dev_h8_h16.py" \
  --model /mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B \
  --source-root /mnt/data/ywj/rlsd_reproduction_20260907/formal_v22_endless_fresh_canary/source \
  --sif-root /mnt/data/ywj/rlsd_reproduction_20260907/formal_v22_endless_fresh_canary/sif \
  --readiness-root /mnt/data/ywj/formal_v22_endless_readiness \
  --bundle /mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/bundle_nested_e687fa4 \
  --bundle-manifest /mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/phase_a_forward_3cfb91c/evidence/r2_offline_bundle_manifest.json \
  --positive-control-summary /mnt/data/ywj/formal_v23_dev_h8_h16_20260922/positive_control_68970b4/positive_control_summary.json \
  --apptainer /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer \
  --output-root "$run_root" > "$log_path" 2>&1 < /dev/null &
printf 'runner_pid=%s\nlog=%s\n' "$!" "$log_path"
