#!/usr/bin/env bash
set -euo pipefail

condition=${1:?usage: run_task16_one.sh baseline|hindsight|hierarchical seed}
seed=${2:?usage: run_task16_one.sh baseline|hindsight|hierarchical seed}
case "$condition" in
  baseline|hindsight|hierarchical) ;;
  *) echo "invalid Task-16 condition: $condition" >&2; exit 2 ;;
esac
case "$seed" in
  17|41) ;;
  *) echo "invalid Task-16 seed: $seed" >&2; exit 2 ;;
esac

runtime_root=/mnt/data/ywj/rlsd_terminal_runtime08
project_root="$runtime_root/project"
task16_root=/mnt/data/ywj/task16_hierarchical_gate_v1
run_root="$task16_root/runs/$condition/seed_${seed}"
config_path="$task16_root/runtime/configs/${condition}_seed${seed}.json"
# Ray appends a session/socket suffix.  Keep this under YWJ but short enough
# for Ray's AF_UNIX 107-byte socket limit.
ray_root="/mnt/data/ywj/t16_${condition}_${seed}"
# vLLM's ZMQ IPC endpoint is derived from TMPDIR and must also stay below
# Linux's 107-byte AF_UNIX path limit.  Keep this per-run temp root short;
# run-local artifacts remain under run_root.
short_tmp_root="$ray_root/tmp"
helper_root=/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64

test -f "$config_path"
mkdir -p "$run_root"/{logs,metrics,checkpoints,exports,home,tmp,cache}
mkdir -p "$ray_root" "$short_tmp_root"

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
export TMPDIR="$short_tmp_root"
export TMP="$short_tmp_root"
export TEMP="$short_tmp_root"
export APPTAINER_CACHEDIR="$run_root/cache/apptainer"
export APPTAINER_TMPDIR="$run_root/cache/apptainer_tmp"
export HF_HOME="$run_root/cache/hf"
export TORCH_HOME="$run_root/cache/torch"
export XDG_CACHE_HOME="$run_root/cache/xdg"
mkdir -p "$HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$HF_HOME" "$TORCH_HOME" "$XDG_CACHE_HOME"

cd "$project_root"
exec "$runtime_root/venv/bin/python" scripts/turn_credit_pilot_train.py \
  --resolved-config "$config_path" \
  2>&1 | tee "$run_root/logs/training.log"
