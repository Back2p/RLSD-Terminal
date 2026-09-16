#!/usr/bin/env bash
set -euo pipefail

root=/mnt/data/ywj/formal_poc_v1
venv=/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python
project="$root/project"

wait_for_run() {
  local condition=$1
  local seed=$2
  local marker="$root/$condition/seed_${seed}/TRAINING_COMPLETE"
  while [[ ! -f "$marker" ]]; do
    sleep 30
  done
}

validate_and_cleanup() {
  local condition=$1
  local seed=$2
  local run="$root/$condition/seed_${seed}"
  local export="$run/exports/global_step_20/policy"
  "$venv" "$project/scripts/check_formal_update20_semantics.py" \
    --root "$root" \
    --run "$condition/seed_${seed}" \
    --output "$root/manifests/update20_semantics_${condition}_seed_${seed}.json"
  "$venv" "$project/scripts/verify_formal_export.py" --path "$export"
  "$venv" "$project/scripts/formal_export_load_smoke.py" \
    --path "$export" \
    --output "$root/manifests/load_smoke_${condition}_seed_${seed}.json"
  {
    echo "# $condition/seed_${seed}"
    sha256sum "$run/resolved_config.json" "$run/metrics/training.json"
    find "$export" -maxdepth 1 -type f -print0 | sort -z | xargs -0 sha256sum
  } > "$root/manifests/export_hash_${condition}_seed_${seed}.sha256"
  touch "$root/manifests/export_hash_${condition}_seed_${seed}.COMPLETE"
  rm -rf -- \
    "$run/checkpoints" \
    "$run/exports/global_step_21" \
    "$run/home" \
    "$run/tmp" \
    "$run/apptainer_cache" \
    "$run/apptainer_tmp" \
    "$run/hf_home" \
    "$run/torch_home"
  df -h /mnt/data | tail -1
}

cd "$project"

wait_for_run rlsd 53
validate_and_cleanup rlsd 53

bash "$project/scripts/run_formal_training.sh" baseline 53
validate_and_cleanup baseline 53

bash "$project/scripts/run_formal_training.sh" baseline 71
validate_and_cleanup baseline 71

bash "$project/scripts/run_formal_training.sh" rlsd 71
validate_and_cleanup rlsd 71

echo FORMAL_REMAINING_TRAINING_COMPLETE
