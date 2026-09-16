#!/usr/bin/env bash
set -euo pipefail

condition=${1:?usage: run_turn_credit_pilot_one.sh baseline|nll_turn|hindsight seed}
seed=${2:?usage: run_turn_credit_pilot_one.sh baseline|nll_turn|hindsight seed}
case "$condition" in
  baseline|nll_turn|hindsight) ;;
  *) echo "invalid condition: $condition" >&2; exit 2 ;;
esac
case "$seed" in
  13|29) ;;
  *) echo "invalid Task-14 seed: $seed" >&2; exit 2 ;;
esac

runtime_root=/mnt/data/ywj/rlsd_terminal_runtime08
project_root="$runtime_root/project"
pilot_root=/mnt/data/ywj/turn_credit_pilot_v1
run_root="$pilot_root/runs/$condition/seed_${seed}"
ray_root="/mnt/data/ywj/t14_${condition}_${seed}"
model_path=/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B
config_path="$pilot_root/configs/seed_${seed}/${condition}.json"
helper_root=/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64

test -f "$config_path"
mkdir -p "$run_root"/{logs,metrics,checkpoints,exports,home,tmp,cache}
rm -rf "$ray_root"
mkdir -p "$ray_root"

export CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7
export RAY_TMPDIR="$ray_root"
export VLLM_USE_V1=1
export VLLM_ENABLE_V1_MULTIPROCESSING=0
export VLLM_ALLOW_INSECURE_SERIALIZATION=1
export VLLM_USE_RAY_SPMD_WORKER=1
export VLLM_USE_RAY_COMPILED_DAG=0
export VLLM_RAY_PER_WORKER_GPUS=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PATH="$helper_root/bin:$helper_root/utils/bin:$helper_root/utils/sbin:$PATH"
export LD_LIBRARY_PATH="$helper_root/utils/lib:${LD_LIBRARY_PATH:-}"
export PYTHONPATH="$project_root/src:$runtime_root/tmp/skyrl-upstream/skyrl-train:$runtime_root/tmp/endless-terminals-upstream"
export HOME="$run_root/home"
export TMPDIR="$run_root/tmp"
export APPTAINER_CACHEDIR="$run_root/cache/apptainer"
export APPTAINER_TMPDIR="$run_root/cache/apptainer_tmp"
export HF_HOME="$run_root/cache/hf"
export TORCH_HOME="$run_root/cache/torch"
mkdir -p "$HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$HF_HOME" "$TORCH_HOME"

cd "$project_root"
exec "$runtime_root/venv/bin/python" scripts/turn_credit_pilot_train.py \
  --resolved-config "$config_path" \
  2>&1 | tee "$run_root/logs/training.log"
