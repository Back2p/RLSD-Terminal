#!/usr/bin/env bash
set -euo pipefail

ROOT=/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d
REPO_ROOT=$ROOT/repo
RUNTIME_ROOT=/mnt/data/ywj/rlsd_terminal_runtime08
OVERLAY_ROOT=$ROOT/runtime_overlay_protocol147_a09ec52_retry1
ROW_ALIGNMENT_ROOT=$ROOT/row_alignment_recovery_143_v1
ROW_ALIGNMENT_SKYRL_ROOT=$ROW_ALIGNMENT_ROOT/skyrl-train
ROW_ALIGNMENT_VERIFIER=$ROW_ALIGNMENT_ROOT/verify_monday_row_alignment_overlay.py
CONFIG_DIR=$ROOT/configs/protocol147_hindsight_critic1024_retry1
CONFIG_PATH=$CONFIG_DIR/hindsight.json
ATTEMPT_MANIFEST=$CONFIG_DIR/attempt_manifest.json
PREPARATION_REPORT=$CONFIG_DIR/preparation_preflight.json
PREFLIGHT_REPORT=$ROOT/protocol147_hindsight_critic_budget_20260927/HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT.json
RUN_ROOT=$ROOT/runs/dev4_protocol147_hindsight/gate/hindsight_critic1024_retry1
LOG_PATH=$ROOT/logs/dev4_gate/hindsight_protocol147_critic1024_retry1.log
SCRATCH_ROOT=/mnt/data/ywj/m147_hindsight_critic1024_retry1
MODEL_PATH=/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B
MODEL_CONFIG=$MODEL_PATH/config.json
DATA_PATH=$ROOT/prepared/dev4_seed17.parquet
SOURCE_PROVENANCE_BASE=$ROOT/prepared/dev4_seed17_common_worker_source_only.provenance.jsonl
SOURCE_PROVENANCE_OUT=$RUN_ROOT/metrics/provenance.jsonl
BASE_HEAD=e8bac9460466da7747625ce764677ca15a062398
EXPECTED_SKYRL_HEAD=fc591709e31e215c0147db748cb03208bb1c9e8b
EXPECTED_DATA_SHA=490cca4034453cbb8a6e024ef9e6c1ad7d7c7d40b64beaeaf739a34de0e4c5a6
EXPECTED_SOURCE_PROVENANCE_SHA=97943a4965400132b0ab5511de3f67e530c9da3a0867d5325bcfa7ab67919464
EXPECTED_CONFIG_MANIFEST_SHA=51753bc72b4f1a1be039bf6337f847ca297a66ee2b8c4f6880133b8bbfd61275
EXPECTED_SOURCE_CONFIG_SHA=3d1d1e38791da713202c7e8cc94d3c56eafad755885ecd3fc871a9f36701f9b7
EXPECTED_MODEL_CONFIG_SHA=f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30
EXPECTED_CREDIT_SOURCE_SHA=4d24ee1d8f0bca134bfdfed77edf99825f9924a9d1dd0bd670755521bcce78e1
EXPECTED_PURE_PASS_SHA=4e91a3f99ee5218ecc61c8264b31e349042729034212e9edb40a09b5af6df004
HELPER_ROOT=/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64
PYTHON=$RUNTIME_ROOT/venv/bin/python
ACTIVE_SKYRL_ROOT=$RUNTIME_ROOT/tmp/skyrl-upstream/skyrl-train/skyrl_train
RAY_TMPDIR=/tmp/m147h_retry1
AUTHORITATIVE_MAIN=d7cf4cffe3a3d68916b6de00f025e03eb4bce7fd

for path in "$RUN_ROOT" "$LOG_PATH" "$SCRATCH_ROOT" "$RAY_TMPDIR"; do
  if [[ -e "$path" ]]; then
    echo "REFUSING: Protocol 147 output/temp path already exists: $path" >&2
    exit 73
  fi
done
[[ -f "$CONFIG_PATH" && -f "$ATTEMPT_MANIFEST" && -f "$PREPARATION_REPORT" && -f "$PREFLIGHT_REPORT" ]]
[[ -d "$MODEL_PATH" && -f "$MODEL_CONFIG" && -d "$HELPER_ROOT" ]]
[[ "$(env -u LD_LIBRARY_PATH git -C "$REPO_ROOT" rev-parse HEAD)" == "$BASE_HEAD" ]]
[[ -z "$(env -u LD_LIBRARY_PATH git -C "$REPO_ROOT" status --porcelain)" ]]
[[ "$(env -u LD_LIBRARY_PATH git -C "$RUNTIME_ROOT/tmp/skyrl-upstream/skyrl-train" rev-parse HEAD)" == "$EXPECTED_SKYRL_HEAD" ]]
[[ "$(sha256sum "$REPO_ROOT/src/terminal_rlsd/hindsight_credit.py" | awk '{print $1}')" == "$EXPECTED_CREDIT_SOURCE_SHA" ]]
[[ "$(sha256sum "$DATA_PATH" | awk '{print $1}')" == "$EXPECTED_DATA_SHA" ]]
[[ "$(sha256sum "$SOURCE_PROVENANCE_BASE" | awk '{print $1}')" == "$EXPECTED_SOURCE_PROVENANCE_SHA" ]]
[[ "$(sha256sum "$ROOT/configs/dev4_common_worker_identity_74c5b8e/config_manifest.json" | awk '{print $1}')" == "$EXPECTED_CONFIG_MANIFEST_SHA" ]]
[[ "$(sha256sum "$CONFIG_DIR/../dev4_common_worker_identity_74c5b8e/hindsight.json" | awk '{print $1}')" == "$EXPECTED_SOURCE_CONFIG_SHA" ]]
[[ "$(sha256sum "$MODEL_CONFIG" | awk '{print $1}')" == "$EXPECTED_MODEL_CONFIG_SHA" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_SKYRL_ROOT/skyrl_train/training_batch.py" | awk '{print $1}')" == "c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_VERIFIER" | awk '{print $1}')" == "646ba0e4d1c722175cdd49fd084aede7f0bf59a62d0c28da8f82ae83d7199372" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_ROOT/row_alignment_preflight_v1.json" | awk '{print $1}')" == "59b3545733228d56c33c0d431722ce62e7aeff9968324e9d36b15911eb21c08d" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_ROOT/test_monday_row_alignment_preflight.py" | awk '{print $1}')" == "112be5132b353ebb2410617c8500c4de25e74bbb2b0b3b61327d799496ad19f2" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_ROOT/skyrl_fc591709_monday_row_alignment_only.patch" | awk '{print $1}')" == "d6c62cbf69b8356a982be6271fd8420eab94ad0d1b499eef26d5cb59e609b9d9" ]]
ATTEMPT_CONFIG_SHA=$("$PYTHON" - "$ATTEMPT_MANIFEST" "$CONFIG_PATH" "$PREPARATION_REPORT" "$PREFLIGHT_REPORT" "$OVERLAY_ROOT" "$AUTHORITATIVE_MAIN" "$0" <<'PY'
import hashlib,json,sys
from pathlib import Path
manifest_path,config_path,preparation_path,preflight_path,overlay_root,authoritative_main,launcher_path=sys.argv[1:]
m=json.loads(Path(manifest_path).read_text())
p=json.loads(Path(preparation_path).read_text())
pre=json.loads(Path(preflight_path).read_text())
sha=lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
actual=sha(config_path)
assert m["status"]=="PRELAUNCH_VALIDATED_NOT_STARTED"
assert m["attempt_id"]=="hindsight_protocol147_critic1024_retry1_dev4_seed17_20260927"
assert m["authorization"]["authoritative_main_commit"]==authoritative_main
assert m["preflight"]["marker"]=="HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT_PASS"
assert m["preflight"]["report_sha256"]==sha(preflight_path)
assert m["runtime_overlay"]["worker_sha256"]==sha(Path(overlay_root)/"scripts/turn_credit_pilot_train.py")
assert m["runtime_overlay"]["preflight_script_sha256"]==sha(Path(overlay_root)/"scripts/preflight_monday_hindsight_critic_budget.py")
assert m["runtime_overlay"]["evidence_summarizer_sha256"]==sha(Path(overlay_root)/"scripts/summarize_monday_hindsight_critic_evidence.py")
assert m["attempt_paths"]["launcher_sha256"]==sha(launcher_path)
assert m["attempt_paths"]["prepare_script_sha256"]==sha(m["attempt_paths"]["prepare_script_path"])
assert p["attempt_manifest_sha256"]==sha(manifest_path)
assert p["new_config_sha256"]==actual==m["attempt_config"]["sha256"]
assert all(v==0 for v in m["counters_before_launch"].values())
assert pre["model_config_sha256"]==m["frozen_profile"]["model_config_sha256"]
assert pre["supported_context_tokens"]>=9216
assert m["frozen_profile"]["critic_max_generate_tokens"]==1024
assert m["frozen_profile"]["critic_request_max_tokens_all_turn_counts"]==1024
assert m["frozen_profile"]["prompt_parser_schema_transform_changed"] is False
print(actual)
PY
)
[[ "$(sha256sum "$CONFIG_PATH" | awk '{print $1}')" == "$ATTEMPT_CONFIG_SHA" ]]

available_bytes=$(df --output=avail -B1 /mnt/data/ywj | tail -1 | tr -d ' ')
if (( available_bytes <= 1100000000000 )); then
  echo "STOP: storage guard below 1.1 TB" >&2
  exit 74
fi
gpu_memory=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | awk '{sum += $1} END {print sum+0}')
if (( gpu_memory > 1024 )); then
  echo "REFUSING: unexpected GPU allocation before HINDSIGHT gate" >&2
  nvidia-smi
  exit 75
fi
if pgrep -af '[t]urn_credit_pilot_train.py' >/dev/null; then
  echo "REFUSING: another Monday pilot trainer is active" >&2
  pgrep -af '[t]urn_credit_pilot_train.py'
  exit 76
fi

"$PYTHON" - "$CONFIG_PATH" "$MODEL_PATH" "$DATA_PATH" <<'PY'
import json,sys
c=json.loads(open(sys.argv[1],encoding="utf-8").read())
assert c["trainer"]["turn_credit"]["condition"]=="hindsight"
assert c["trainer"]["terminal_rlsd"]["enabled"] is False
assert c["trainer"]["policy"]["model"]["path"]==sys.argv[2]
assert c["data"]["train_data"]==[sys.argv[3]]
assert c["trainer"]["policy"]["sequence_parallel_size"]==2
assert c["generator"]["inference_engine_tensor_parallel_size"]==4
assert c["trainer"]["seed"]==17 and c["trainer"]["resume_mode"]=="none"
assert c["generator"]["max_turns"]==8 and c["generator"]["n_samples_per_prompt"]==4
assert c["trainer"]["epochs"]==1 and c["trainer"]["train_batch_size"]==4
assert c["trainer"]["update_epochs_per_batch"]==1
assert c["trainer"]["policy_mini_batch_size"]==4
assert c["trainer"]["micro_train_batch_size_per_gpu"]==1
PY

mkdir -p "$SCRATCH_ROOT/r" "$SCRATCH_ROOT/t"
mkdir -p "$RUN_ROOT"/{logs,metrics,checkpoints,exports,home,tmp,cache}
mkdir -p "$RUN_ROOT/cache"/{apptainer,apptainer_tmp,hf,torch}
"$PYTHON" - "$SOURCE_PROVENANCE_BASE" "$SOURCE_PROVENANCE_OUT" "$EXPECTED_SOURCE_PROVENANCE_SHA" <<'PY'
import hashlib,os,sys
src,dst,want=sys.argv[1:]
payload=open(src,"rb").read()
assert hashlib.sha256(payload).hexdigest()==want
fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
try:
    off=0
    while off<len(payload): off+=os.write(fd,payload[off:])
    os.fsync(fd)
finally:
    os.close(fd)
d=os.open(os.path.dirname(dst),os.O_RDONLY)
try: os.fsync(d)
finally: os.close(d)
PY
[[ "$(sha256sum "$SOURCE_PROVENANCE_OUT" | awk '{print $1}')" == "$EXPECTED_SOURCE_PROVENANCE_SHA" ]]

export CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7
export RAY_TMPDIR=$RAY_TMPDIR
mkdir -p "$RAY_TMPDIR" "$RAY_TMPDIR/tmp"
export TMPDIR=$RAY_TMPDIR/tmp
export TMP=$TMPDIR
export TEMP=$TMPDIR
export VLLM_USE_V1=1
export VLLM_ENABLE_V1_MULTIPROCESSING=0
export VLLM_ALLOW_INSECURE_SERIALIZATION=1
export VLLM_USE_RAY_SPMD_WORKER=1
export VLLM_USE_RAY_COMPILED_DAG=0
export VLLM_RAY_PER_WORKER_GPUS=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PATH="$HELPER_ROOT/bin:$HELPER_ROOT/utils/bin:$HELPER_ROOT/utils/sbin:$PATH"
export LD_LIBRARY_PATH="$HELPER_ROOT/utils/lib:$(printenv LD_LIBRARY_PATH || true)"
export PYTHONPATH="$ROW_ALIGNMENT_SKYRL_ROOT:$REPO_ROOT/src:$REPO_ROOT/scripts:$RUNTIME_ROOT/project/src:$RUNTIME_ROOT/tmp/skyrl-upstream/skyrl-train:$RUNTIME_ROOT/tmp/endless-terminals-upstream:$OVERLAY_ROOT/scripts"
export APPTAINERENV_HOME=$RUN_ROOT/home
export APPTAINER_CACHEDIR=$RUN_ROOT/cache/apptainer
export APPTAINER_TMPDIR=$RUN_ROOT/cache/apptainer_tmp
export HF_HOME=$RUN_ROOT/cache/hf
export TORCH_HOME=$RUN_ROOT/cache/torch
export PYTHONUNBUFFERED=1

{
  echo "attempt_id=hindsight_protocol147_critic1024_retry1_dev4_seed17_20260927"
  echo "started_utc=$(date -u -Is)"
  echo "server_base_head=$BASE_HEAD"
  echo "server_repo_status=clean"
  echo "github_authoritative_main=$AUTHORITATIVE_MAIN"
  echo "protocol=147"
  echo "protocol147_worker_sha256=$(sha256sum "$OVERLAY_ROOT/scripts/turn_credit_pilot_train.py" | awk '{print $1}')"
  echo "critic_budget=8192_input_1024_output_all_turn_counts"
  echo "critic_prompt_parser_schema_transform=unchanged"
  echo "pinned_skyrl_head=$EXPECTED_SKYRL_HEAD"
  echo "config_sha256=$ATTEMPT_CONFIG_SHA"
  echo "dev4_dataset_sha256=$EXPECTED_DATA_SHA"
  echo "source_only_provenance_sha256=$EXPECTED_SOURCE_PROVENANCE_SHA"
  echo "model_path=$MODEL_PATH"
  echo "method=hindsight seed=17 policy_sp=2 vllm_tp=4 H8=8 fresh_rollouts=16 updates_target=1"
  echo "run_root=$RUN_ROOT"
  echo "attempt_manifest=$ATTEMPT_MANIFEST"
  echo "ray_tmpdir=$RAY_TMPDIR tmpdir=$TMPDIR"
  echo "critic_prelaunch_counters model_calls=0 target_rollouts=0 optimizer_updates=0 critic_calls=0 teacher_forwards=0 blind_eval=0 formal_eval=0"
  df -B1 /mnt/data/ywj
  nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv,noheader
} > "$LOG_PATH"
sync -f "$LOG_PATH"

cd "$RUNTIME_ROOT/project"
exec "$PYTHON" "$OVERLAY_ROOT/scripts/turn_credit_pilot_train.py" --resolved-config "$CONFIG_PATH" >> "$LOG_PATH" 2>&1
