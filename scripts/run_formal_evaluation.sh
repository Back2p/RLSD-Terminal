#!/usr/bin/env bash
set -euo pipefail

formal_root=/mnt/data/ywj/formal_poc_v1
runtime08=/mnt/data/ywj/rlsd_terminal_runtime08
project_root="$formal_root/project"
model_root=/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B
task_root="$formal_root/evaluation/heldout_tasks"
eval_root="$formal_root/evaluation"

conditions=(baseline rlsd baseline rlsd rlsd baseline baseline rlsd baseline rlsd)
seeds=(11 11 23 23 37 37 53 53 71 71)

source "$runtime08/venv/bin/activate"
export CUDA_VISIBLE_DEVICES=0,1
export VLLM_USE_V1=1
export VLLM_ENABLE_V1_MULTIPROCESSING=0
export VLLM_ALLOW_INSECURE_SERIALIZATION=1
export VLLM_USE_RAY_SPMD_WORKER=1
export VLLM_USE_RAY_COMPILED_DAG=0
export VLLM_RAY_PER_WORKER_GPUS=1
export PATH=/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin:$PATH
export PYTHONPATH="$project_root/src:$runtime08/tmp/skyrl-upstream/skyrl-train:$runtime08/tmp/endless-terminals-upstream"
export HOME="$eval_root/home"
export TMPDIR="$eval_root/tmp"
export APPTAINER_CACHEDIR="$eval_root/apptainer_cache"
export APPTAINER_TMPDIR="$eval_root/apptainer_tmp"
export HF_HOME="$eval_root/hf_home"
export TORCH_HOME="$eval_root/torch_home"
export RAY_TMPDIR=/mnt/data/ywj/fp1_eval
mkdir -p "$eval_root/raw" "$HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$HF_HOME" "$TORCH_HOME" "$RAY_TMPDIR"

if [[ $(find "$task_root" -mindepth 1 -maxdepth 1 -type l -o -type d | wc -l) -ne 8 ]]; then
  echo "held-out task root must contain exactly 8 staged task directories" >&2
  exit 3
fi

for index in "${!conditions[@]}"; do
  condition=${conditions[$index]}
  seed=${seeds[$index]}
  run_root="$formal_root/$condition/seed_${seed}"
  canonical_model_path="$run_root/exports/global_step_20/policy"
  model_path="$run_root/eval_compat/global_step_20/policy"
  output="$eval_root/raw/${condition}_seed_${seed}.json"
  checkpoint_id="${condition}_seed_${seed}_global_step_20"
  [[ -f "$run_root/TRAINING_COMPLETE" ]] || { echo "missing completed run: $run_root" >&2; exit 4; }
  [[ -d "$canonical_model_path" ]] || { echo "missing canonical final export: $canonical_model_path" >&2; exit 4; }
  [[ -d "$model_path" ]] || { echo "missing evaluation-compatible export: $model_path" >&2; exit 4; }
  [[ ! -e "$output" ]] || { echo "evaluation output already exists: $output" >&2; exit 5; }
  python "$project_root/scripts/formal_eval_rollouts.py" \
    --model "$model_path" \
    --task-root "$task_root" \
    --output "$output" \
    --checkpoint-id "$checkpoint_id"
done

echo "formal held-out evaluation complete: 640 trajectories"
