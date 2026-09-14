#!/usr/bin/env bash
set -euo pipefail

condition=${1:?usage: run_task09_poc_training.sh baseline|rlsd}
case "$condition" in
  baseline) enabled=false ;;
  rlsd) enabled=true ;;
  *) echo "unknown condition: $condition" >&2; exit 2 ;;
esac

runtime_root=/mnt/data/ywj/rlsd_terminal_runtime09
runtime08=/mnt/data/ywj/rlsd_terminal_runtime08
project_root="$runtime_root/project"
data_path=${TASK09_DATA_PATH:-$runtime_root/data/selected_train.parquet}
max_input_length=${TASK09_MAX_INPUT_LENGTH:-4096}
max_turns=${TASK09_MAX_TURNS:-8}
max_generate_length=${TASK09_MAX_GENERATE_LENGTH:-512}
epochs=${TASK09_EPOCHS:-1}
run_tag=${TASK09_RUN_TAG:-}
if [[ -n "$run_tag" ]]; then
  log_suffix="_${run_tag}"
else
  log_suffix=""
fi
mkdir -p "$runtime_root/logs" "$runtime_root/checkpoints/$condition" "$runtime_root/exports/$condition"

cd "$project_root"
source "$runtime08/venv/bin/activate"
export CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7
export RAY_TMPDIR="/mnt/data/ywj/r09${condition:0:1}"
export VLLM_USE_V1=1
export VLLM_ENABLE_V1_MULTIPROCESSING=0
export VLLM_ALLOW_INSECURE_SERIALIZATION=1
export VLLM_USE_RAY_SPMD_WORKER=1
export VLLM_USE_RAY_COMPILED_DAG=0
export VLLM_RAY_PER_WORKER_GPUS=1
export PATH=/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin:$PATH
export PYTHONPATH="$project_root/src:$runtime08/tmp/skyrl-upstream/skyrl-train:$runtime08/tmp/endless-terminals-upstream"
export HOME="$runtime_root/home"
export TMPDIR="$runtime_root/tmp"
export APPTAINER_CACHEDIR="$runtime_root/apptainer_cache"
export APPTAINER_TMPDIR="$runtime_root/apptainer_tmp"
export HF_HOME="$runtime_root/hf_home"
export TORCH_HOME="$runtime_root/torch_home"
mkdir -p "$HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$HF_HOME" "$TORCH_HOME"

gpu_log="$runtime_root/logs/gpu_poc_${condition}_8gpu_separate${log_suffix}.csv"
log="$runtime_root/logs/poc_${condition}_8gpu_separate${log_suffix}.log"
nvidia-smi --query-gpu=timestamp,index,memory.used,memory.total --format=csv,noheader,nounits --loop-ms=1000 >> "$gpu_log" 2>/dev/null &
monitor_pid=$!
trap 'kill "$monitor_pid" 2>/dev/null || true' EXIT

python "$runtime08/tmp/endless-terminals-upstream/train/main_endless.py" \
  --config-dir "$runtime08/tmp/skyrl-upstream/skyrl-train/skyrl_train/config" \
  --config-name ppo_base_config \
  data.train_data="[$data_path]" \
  data.val_data='[]' \
  trainer.policy.model.path=/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B \
  trainer.placement.policy_num_gpus_per_node=4 \
  trainer.placement.ref_num_gpus_per_node=4 \
  trainer.placement.critic_num_gpus_per_node=4 \
  trainer.placement.reward_num_gpus_per_node=4 \
  trainer.placement.colocate_all=false \
  trainer.placement.colocate_policy_ref=true \
  trainer.algorithm.advantage_estimator=grpo \
  trainer.algorithm.use_kl_loss=false \
  trainer.terminal_rlsd.enabled="$enabled" \
  +trainer.terminal_rlsd.evidence_dir="$runtime_root/evidence/$condition" \
  trainer.resume_mode=none \
  trainer.ckpt_path="$runtime_root/checkpoints/$condition" \
  trainer.export_path="$runtime_root/exports/$condition" \
  trainer.max_ckpts_to_keep=1 \
  trainer.ckpt_interval=-1 \
  trainer.hf_save_interval=-1 \
  trainer.epochs="$epochs" \
  trainer.update_epochs_per_batch=1 \
  trainer.train_batch_size=4 \
  trainer.policy_mini_batch_size=4 \
  trainer.critic_mini_batch_size=4 \
  trainer.micro_train_batch_size_per_gpu=1 \
  trainer.micro_forward_batch_size_per_gpu=1 \
  trainer.eval_before_train=false \
  trainer.eval_interval=-1 \
  trainer.max_prompt_length=1024 \
  trainer.policy.record_memory=true \
  trainer.policy.fsdp_config.cpu_offload=true \
  trainer.policy.use_torch_compile=false \
  trainer.gradient_checkpointing=false \
  trainer.project_name=task09 \
  trainer.run_name="poc_${condition}" \
  trainer.logger=console \
  trainer.dump_data_batch=true \
  trainer.dump_eval_results=false \
  generator.model_dtype=bfloat16 \
  generator.run_engines_locally=true \
  generator.num_inference_engines=1 \
  generator.inference_engine_tensor_parallel_size=4 \
  generator.n_samples_per_prompt=4 \
  generator.max_input_length="$max_input_length" \
  generator.max_turns="$max_turns" \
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
  generator.sampling_params.max_generate_length="$max_generate_length" \
  generator.sampling_params.temperature=0.7 \
  generator.sampling_params.top_p=0.95 \
  generator.sampling_params.min_p=0.0 \
  generator.sampling_params.top_k=-1 \
  "+generator.sampling_params.stop=[\"</command>\"]" \
  +generator.sampling_params.include_stop_str_in_output=true \
  > "$log" 2>&1
