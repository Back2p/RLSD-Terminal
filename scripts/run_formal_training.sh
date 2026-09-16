#!/usr/bin/env bash
set -euo pipefail

condition=${1:?usage: run_formal_training.sh baseline|rlsd seed}
seed=${2:?usage: run_formal_training.sh baseline|rlsd seed}
case "$condition" in
  baseline) enabled=false; evidence_dir="" ;;
  rlsd) enabled=true; evidence_dir="/mnt/data/ywj/formal_poc_v1/rlsd/seed_${seed}/evidence" ;;
  *) echo "unknown condition: $condition" >&2; exit 2 ;;
esac
case "$seed" in
  11|23|37|53|71) ;;
  *) echo "seed is outside the frozen Task 11 set: $seed" >&2; exit 2 ;;
esac

formal_root=/mnt/data/ywj/formal_poc_v1
runtime08=/mnt/data/ywj/rlsd_terminal_runtime08
project_root="$formal_root/project"
run_root="$formal_root/$condition/seed_${seed}"
data_path="$formal_root/data/train_seed_${seed}.parquet"
model_path=/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B
endless_root="$runtime08/tmp/endless-terminals-upstream"
skyrl_config_root="$runtime08/tmp/skyrl-upstream/skyrl-train/skyrl_train/config"

if [[ ! -f "$run_root/resolved_config.json" ]]; then
  echo "missing pre-materialized resolved config: $run_root/resolved_config.json" >&2
  exit 3
fi
if [[ ! -f "$data_path" ]]; then
  echo "missing frozen training parquet: $data_path" >&2
  exit 3
fi
if [[ -f "$run_root/TRAINING_COMPLETE" ]]; then
  echo "already complete: $condition seed $seed"
  exit 0
fi

mkdir -p "$run_root/logs" "$run_root/checkpoints" "$run_root/exports" "$run_root/metrics" "$run_root/home" "$run_root/tmp" "$run_root/apptainer_cache" "$run_root/apptainer_tmp" "$run_root/hf_home" "$run_root/torch_home"
cd "$project_root"
source "$runtime08/venv/bin/activate"
export CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7
export RAY_TMPDIR="/mnt/data/ywj/fp1_${condition}_${seed}"
export VLLM_USE_V1=1
export VLLM_ENABLE_V1_MULTIPROCESSING=0
export VLLM_ALLOW_INSECURE_SERIALIZATION=1
export VLLM_USE_RAY_SPMD_WORKER=1
export VLLM_USE_RAY_COMPILED_DAG=0
export VLLM_RAY_PER_WORKER_GPUS=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PATH=/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin:$PATH
export PYTHONPATH="$project_root/src:$runtime08/tmp/skyrl-upstream/skyrl-train:$runtime08/tmp/endless-terminals-upstream"
export HOME="$run_root/home"
export TMPDIR="$run_root/tmp"
export APPTAINER_CACHEDIR="$run_root/apptainer_cache"
export APPTAINER_TMPDIR="$run_root/apptainer_tmp"
export HF_HOME="$run_root/hf_home"
export TORCH_HOME="$run_root/torch_home"
mkdir -p "$RAY_TMPDIR"

gpu_log="$run_root/logs/gpu_memory.csv"
log="$run_root/logs/training.log"
nvidia-smi --query-gpu=timestamp,index,memory.used,memory.total --format=csv,noheader,nounits --loop-ms=1000 >> "$gpu_log" 2>/dev/null &
monitor_pid=$!
trap 'kill "$monitor_pid" 2>/dev/null || true' EXIT

python "$endless_root/train/main_endless.py" \
  --config-dir "$skyrl_config_root" \
  --config-name ppo_base_config \
  data.train_data="[$data_path]" \
  data.val_data='[]' \
  trainer.policy.model.path="$model_path" \
  trainer.placement.policy_num_gpus_per_node=4 \
  trainer.placement.ref_num_gpus_per_node=4 \
  trainer.placement.critic_num_gpus_per_node=4 \
  trainer.placement.reward_num_gpus_per_node=4 \
  trainer.placement.colocate_all=false \
  trainer.placement.colocate_policy_ref=true \
  trainer.algorithm.advantage_estimator=grpo \
  trainer.algorithm.use_kl_loss=false \
  trainer.terminal_rlsd.enabled="$enabled" \
  trainer.terminal_rlsd.lambda=0.5 \
  trainer.terminal_rlsd.reweight_clip_range=0.2 \
  trainer.terminal_rlsd.oracle_required=true \
  +trainer.terminal_rlsd.evidence_dir="$evidence_dir" \
  trainer.resume_mode=none \
  trainer.ckpt_path="$run_root/checkpoints" \
  trainer.export_path="$run_root/exports" \
  trainer.max_ckpts_to_keep=1 \
  trainer.ckpt_interval=10 \
  trainer.hf_save_interval=20 \
  trainer.epochs=1 \
  trainer.update_epochs_per_batch=1 \
  trainer.train_batch_size=4 \
  trainer.policy_mini_batch_size=4 \
  trainer.critic_mini_batch_size=4 \
  trainer.micro_train_batch_size_per_gpu=1 \
  trainer.micro_forward_batch_size_per_gpu=1 \
  trainer.eval_before_train=false \
  trainer.eval_interval=-1 \
  trainer.max_prompt_length=2048 \
  trainer.policy.record_memory=true \
  trainer.policy.fsdp_config.cpu_offload=true \
  trainer.policy.use_torch_compile=false \
  trainer.gradient_checkpointing=false \
  trainer.seed="$seed" \
  trainer.project_name=formal_poc_v1 \
  trainer.run_name="formal_poc_v1_${condition}_seed_${seed}" \
  trainer.logger=console \
  trainer.dump_data_batch=true \
  trainer.dump_eval_results=false \
  generator.model_dtype=bfloat16 \
  generator.run_engines_locally=true \
  generator.num_inference_engines=1 \
  generator.inference_engine_tensor_parallel_size=4 \
  generator.n_samples_per_prompt=4 \
  generator.max_input_length=2048 \
  generator.max_turns=4 \
  generator.max_num_batched_tokens=1024 \
  generator.max_num_seqs=4 \
  generator.enforce_eager=true \
  generator.gpu_memory_utilization=0.40 \
  generator.enable_prefix_caching=false \
  generator.vllm_v1_disable_multiproc=true \
  generator.async_engine=true \
  generator.batched=false \
  generator.use_conversation_multi_turn=true \
  generator.zero_reward_on_non_stop=false \
  generator.sampling_params.max_generate_length=256 \
  generator.sampling_params.temperature=0.7 \
  generator.sampling_params.top_p=0.95 \
  generator.sampling_params.min_p=0.0 \
  generator.sampling_params.top_k=-1 \
  "+generator.sampling_params.stop=[\"</command>\"]" \
  +generator.sampling_params.include_stop_str_in_output=true \
  > "$log" 2>&1

echo "Training done for $condition seed $seed; parsing metrics."
python "$project_root/scripts/parse_formal_training_run.py" \
  --log "$log" \
  --dump-dir "$run_root/exports/dumped_data" \
  --condition "$condition" \
  --seed "$seed" \
  --gpu-log "$gpu_log" \
  --output "$run_root/metrics/training.json"
touch "$run_root/TRAINING_COMPLETE"
