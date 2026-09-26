#!/usr/bin/env bash
set -euo pipefail

METHOD="${1:?usage: launch_monday_rowalign_gate.sh METHOD VARIANT AUTHORITATIVE_MAIN ROW_ALIGNMENT_CODE_COMMIT}"
ATTEMPT_VARIANT="${2:-primary}"
AUTHORITATIVE_MAIN_COMMIT="${3:?missing authoritative main commit}"
ROW_ALIGNMENT_CODE_COMMIT="${4:?missing row-alignment code commit}"
[[ "$AUTHORITATIVE_MAIN_COMMIT" =~ ^[0-9a-f]{40}$ ]]
[[ "$ROW_ALIGNMENT_CODE_COMMIT" =~ ^[0-9a-f]{40}$ ]]
case "$METHOD" in
  grpo|pure_rlsd|hindsight|hindsight_rlsd) ;;
  *) echo "REFUSING: unknown method $METHOD" >&2; exit 64 ;;
esac
case "$ATTEMPT_VARIANT" in
  primary) VAR_SUFFIX="" ;;
  retry1) VAR_SUFFIX="_retry1" ;;
  actor_mask_retry1) VAR_SUFFIX="_actor_mask_retry1" ;;
  actor_mask_gate1) VAR_SUFFIX="_actor_mask_gate1" ;;
  actor_mask_startupfix1) VAR_SUFFIX="_actor_mask_startupfix1" ;;
  *) echo "REFUSING: unknown attempt variant $ATTEMPT_VARIANT" >&2; exit 64 ;;
esac

ROOT=/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d
REPO_ROOT=$ROOT/repo
RUNTIME_ROOT=/mnt/data/ywj/rlsd_terminal_runtime08
OVERLAY_ROOT=$ROOT/runtime_overlay_74c5b8e
ROW_ALIGNMENT_ROOT=$ROOT/row_alignment_recovery_143_v1
ROW_ALIGNMENT_SKYRL_ROOT=$ROW_ALIGNMENT_ROOT/skyrl-train
ROW_ALIGNMENT_VERIFIER=$ROW_ALIGNMENT_ROOT/verify_monday_row_alignment_overlay.py
CONFIG_DIR=$ROOT/configs/dev4_common_worker_identity_74c5b8e
CONFIG_PATH=$CONFIG_DIR/$METHOD$VAR_SUFFIX.json
ATTEMPT_MANIFEST=$CONFIG_DIR/$METHOD$VAR_SUFFIX.attempt_manifest.json
RUN_ROOT=$ROOT/runs/dev4_common_worker_gate_74c5b8e/gate/$METHOD$VAR_SUFFIX
LOG_PATH=$ROOT/logs/dev4_gate/$METHOD$VAR_SUFFIX.common-worker-74c5b8e.log
SCRATCH_ROOT=/mnt/data/ywj/m36_cwg_74c5b8e_${METHOD}${VAR_SUFFIX}
MODEL_PATH=/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B
DATA_PATH=$ROOT/prepared/dev4_seed17.parquet
SOURCE_PROVENANCE_BASE=$ROOT/prepared/dev4_seed17_common_worker_source_only.provenance.jsonl
BASE_HEAD=e8bac9460466da7747625ce764677ca15a062398
EXPECTED_WORKER_SHA=423d871c3c49ed17b288073595c6811d3e1b7beca5bd6d234c5cff45a4f645c6
WORKER_COMMIT=74c5b8efc7eeeece122fd2c18af1e890f4907112
EXPECTED_DATA_SHA=490cca4034453cbb8a6e024ef9e6c1ad7d7c7d40b64beaeaf739a34de0e4c5a6
EXPECTED_SOURCE_PROVENANCE_SHA=97943a4965400132b0ab5511de3f67e530c9da3a0867d5325bcfa7ab67919464
EXPECTED_SKYRL_HEAD=fc591709e31e215c0147db748cb03208bb1c9e8b
EXPECTED_ACTIVE_TRAINING_BATCH_SHA=46e9ed973b134f94885c16b52806b0daf001f8cf59e0aa892ce1bef7128a5c3d
EXPECTED_WORKER_UTILS_SHA=d517b7583439fb366ae5cd48d12e92af447663b1f2572a064926b5da2c0a87ce
EXPECTED_OVERLAY_TRAINING_BATCH_SHA=c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53
EXPECTED_OVERLAY_VERIFIER_SHA=646ba0e4d1c722175cdd49fd084aede7f0bf59a62d0c28da8f82ae83d7199372
EXPECTED_ROW_PATCH_SHA=d6c62cbf69b8356a982be6271fd8420eab94ad0d1b499eef26d5cb59e609b9d9
EXPECTED_PREFLIGHT_SHA=59b3545733228d56c33c0d431722ce62e7aeff9968324e9d36b15911eb21c08d
EXPECTED_PREFLIGHT_TEST_SHA=112be5132b353ebb2410617c8500c4de25e74bbb2b0b3b61327d799496ad19f2
HELPER_ROOT=/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64
PYTHON=$RUNTIME_ROOT/venv/bin/python
ACTIVE_SKYRL_ROOT=$RUNTIME_ROOT/tmp/skyrl-upstream/skyrl-train/skyrl_train
RAY_TMPDIR=/tmp/rg74c5

if [[ "$ATTEMPT_VARIANT" == "actor_mask_retry1" ]]; then
  OVERLAY_ROOT=$ROOT/runtime_overlay_actor_mask_4529511
  EXPECTED_WORKER_SHA=4abaae2631e0fc29256330fdb776c8662f740e454f8b9fd3491353e01b24b855
  WORKER_COMMIT=45295111b740630f04e4dbe093aa2774f6859fb0
  RAY_TMPDIR=/tmp/rg_actor_mask_pure_rlsd_4529511
  EXPECTED_ACTOR_MASK_REPORT_SHA=d210dec4baf2cf1f75d0830e238fda3e476b89da4ceece24e9e56cd77b9561cd
fi
if [[ "$ATTEMPT_VARIANT" == "actor_mask_gate1" ]]; then
  OVERLAY_ROOT=$ROOT/runtime_overlay_actor_mask_4529511
  EXPECTED_WORKER_SHA=4abaae2631e0fc29256330fdb776c8662f740e454f8b9fd3491353e01b24b855
  WORKER_COMMIT=45295111b740630f04e4dbe093aa2774f6859fb0
  RAY_TMPDIR=/tmp/rg_actor_mask_${METHOD}_gate1_4529511
  EXPECTED_ACTOR_MASK_REPORT_SHA=d210dec4baf2cf1f75d0830e238fda3e476b89da4ceece24e9e56cd77b9561cd
fi
if [[ "$ATTEMPT_VARIANT" == "actor_mask_startupfix1" ]]; then
  OVERLAY_ROOT=$ROOT/runtime_overlay_actor_mask_4529511
  EXPECTED_WORKER_SHA=4abaae2631e0fc29256330fdb776c8662f740e454f8b9fd3491353e01b24b855
  WORKER_COMMIT=45295111b740630f04e4dbe093aa2774f6859fb0
  RAY_TMPDIR=/tmp/mh1
  EXPECTED_ACTOR_MASK_REPORT_SHA=d210dec4baf2cf1f75d0830e238fda3e476b89da4ceece24e9e56cd77b9561cd
fi
if [[ "$ATTEMPT_VARIANT" == "actor_mask_gate1" && "$METHOD" == "hindsight_rlsd" ]]; then
  RAY_TMPDIR=/tmp/mhr1
fi

for path in "$RUN_ROOT" "$LOG_PATH" "$SCRATCH_ROOT"; do
  if [[ -e "$path" ]]; then
    echo "REFUSING: attempt output/scratch path already exists: $path" >&2
    exit 73
  fi
done
if [[ ( "$ATTEMPT_VARIANT" == "actor_mask_retry1" || "$ATTEMPT_VARIANT" == "actor_mask_gate1" || "$ATTEMPT_VARIANT" == "actor_mask_startupfix1" ) && -e "$RAY_TMPDIR" ]]; then
  echo "REFUSING: isolated Ray tmp root already exists: $RAY_TMPDIR" >&2
  exit 73
fi
if [[ "$ATTEMPT_VARIANT" == "actor_mask_startupfix1" || ( "$ATTEMPT_VARIANT" == "actor_mask_gate1" && "$METHOD" == "hindsight_rlsd" ) ]]; then
  SOCKET_PROBE="$RAY_TMPDIR/ray/session_2026-12-31_23-59-59_9999999_99999999/sockets/plasma_store"
  SOCKET_PROBE_BYTES=$(printf '%s' "$SOCKET_PROBE" | wc -c | tr -d ' ')
  TMP_PROBE="$RAY_TMPDIR/tmp"
  TMP_PROBE_BYTES=$(printf '%s' "$TMP_PROBE" | wc -c | tr -d ' ')
  if (( SOCKET_PROBE_BYTES >= 108 || TMP_PROBE_BYTES >= 108 )); then
    echo "REFUSING: Unix socket/temp path exceeds 107-byte limit (socket=$SOCKET_PROBE_BYTES tmp=$TMP_PROBE_BYTES)" >&2
    exit 76
  fi
fi
[[ -f "$CONFIG_PATH" && -f "$ATTEMPT_MANIFEST" ]]
[[ -d "$MODEL_PATH" && -d "$HELPER_ROOT" ]]
[[ "$(env -u LD_LIBRARY_PATH git -C "$REPO_ROOT" rev-parse HEAD)" == "$BASE_HEAD" ]]
[[ -z "$(env -u LD_LIBRARY_PATH git -C "$REPO_ROOT" status --porcelain)" ]]
[[ "$(env -u LD_LIBRARY_PATH git -C "$RUNTIME_ROOT/tmp/skyrl-upstream/skyrl-train" rev-parse HEAD)" == "$EXPECTED_SKYRL_HEAD" ]]
[[ "$(sha256sum "$OVERLAY_ROOT/scripts/turn_credit_pilot_train.py" | awk '{print $1}')" == "$EXPECTED_WORKER_SHA" ]]
[[ "$(sha256sum "$ACTIVE_SKYRL_ROOT/training_batch.py" | awk '{print $1}')" == "$EXPECTED_ACTIVE_TRAINING_BATCH_SHA" ]]
[[ "$(sha256sum "$ACTIVE_SKYRL_ROOT/workers/worker_utils.py" | awk '{print $1}')" == "$EXPECTED_WORKER_UTILS_SHA" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_SKYRL_ROOT/skyrl_train/training_batch.py" | awk '{print $1}')" == "$EXPECTED_OVERLAY_TRAINING_BATCH_SHA" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_VERIFIER" | awk '{print $1}')" == "$EXPECTED_OVERLAY_VERIFIER_SHA" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_ROOT/skyrl_fc591709_monday_row_alignment_only.patch" | awk '{print $1}')" == "$EXPECTED_ROW_PATCH_SHA" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_ROOT/test_monday_row_alignment_preflight.py" | awk '{print $1}')" == "$EXPECTED_PREFLIGHT_TEST_SHA" ]]
[[ "$(sha256sum "$ROW_ALIGNMENT_ROOT/row_alignment_preflight_v1.json" | awk '{print $1}')" == "$EXPECTED_PREFLIGHT_SHA" ]]
[[ "$(sha256sum "$DATA_PATH" | awk '{print $1}')" == "$EXPECTED_DATA_SHA" ]]
[[ "$(sha256sum "$SOURCE_PROVENANCE_BASE" | awk '{print $1}')" == "$EXPECTED_SOURCE_PROVENANCE_SHA" ]]
OVERLAY_VERIFY_JSON=$("$PYTHON" "$ROW_ALIGNMENT_VERIFIER" \
  --source-root "$ACTIVE_SKYRL_ROOT" \
  --overlay-root "$ROW_ALIGNMENT_SKYRL_ROOT/skyrl_train" \
  --expected-base-sha256 "$EXPECTED_ACTIVE_TRAINING_BATCH_SHA" \
  --expected-overlay-sha256 "$EXPECTED_OVERLAY_TRAINING_BATCH_SHA")
[[ -n "$OVERLAY_VERIFY_JSON" ]]

EXPECTED_CONFIG_SHA=$("$PYTHON" - "$ATTEMPT_MANIFEST" "$CONFIG_PATH" "$METHOD" "$AUTHORITATIVE_MAIN_COMMIT" "$ROW_ALIGNMENT_CODE_COMMIT" "$0" "$ATTEMPT_VARIANT" "$EXPECTED_WORKER_SHA" "${EXPECTED_ACTOR_MASK_REPORT_SHA:-}" <<'PY'
import hashlib
import json,sys
from pathlib import Path
m=json.load(open(sys.argv[1],encoding="utf-8"))
actual=hashlib.sha256(Path(sys.argv[2]).read_bytes()).hexdigest()
method=sys.argv[3]
authoritative_main=sys.argv[4]
row_alignment_commit=sys.argv[5]
launch_script_sha=hashlib.sha256(Path(sys.argv[6]).read_bytes()).hexdigest()
attempt_variant=sys.argv[7]
worker_sha=sys.argv[8]
actor_mask_report_sha=sys.argv[9]
assert m["status"] == "PRELAUNCH_VALIDATED_NOT_STARTED"
assert m["method"] == method
assert m["authorization"]["current_task_main_commit"] == authoritative_main
assert m["authorization"]["row_alignment_code_commit"] == row_alignment_commit
assert m["attempt_config"]["config_sha256"] == actual
assert m["attempt_config"]["config_sha256_expected"] == actual
assert m["attempt_paths"]["launch_script_sha256"] == launch_script_sha
if attempt_variant in ("actor_mask_retry1", "actor_mask_gate1", "actor_mask_startupfix1"):
    assert m["attempt_variant"] == attempt_variant
    assert m["attempt_id"] == f"{method}_{attempt_variant}_dev4_20260926"
    assert m["actor_mask_evidence"]["status"] == "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS"
    assert m["actor_mask_evidence"]["adapter_sha256"] == worker_sha
    assert m["actor_mask_evidence"]["preflight_report_sha256"] == actor_mask_report_sha
assert all(v == 0 for v in m["counters_before_launch"].values())
print(actual)
PY
)
[[ "$(sha256sum "$CONFIG_PATH" | awk '{print $1}')" == "$EXPECTED_CONFIG_SHA" ]]

avail_bytes=$(df --output=avail -B1 /mnt/data/ywj | tail -1 | tr -d ' ')
if (( avail_bytes <= 1100000000000 )); then
  echo "STOP: storage guard below 1.1 TB" >&2
  exit 74
fi
gpu_memory=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | awk '{sum += $1} END {print sum+0}')
if (( gpu_memory > 1024 )); then
  echo "STOP: unexpected GPU allocation before gate" >&2
  nvidia-smi
  exit 75
fi

"$PYTHON" - "$CONFIG_PATH" "$METHOD" "$MODEL_PATH" "$DATA_PATH" <<'PY'
import json,sys
c=json.load(open(sys.argv[1],encoding="utf-8"))
m=sys.argv[2]
assert c["trainer"]["turn_credit"]["condition"] == {"grpo":"grpo","pure_rlsd":"pure_rlsd","hindsight":"hindsight","hindsight_rlsd":"hierarchical"}[m]
assert c["trainer"]["policy"]["model"]["path"] == sys.argv[3]
assert c["data"]["train_data"] == [sys.argv[4]]
assert c["trainer"]["policy"]["sequence_parallel_size"] == 2
assert c["generator"]["inference_engine_tensor_parallel_size"] == 4
assert c["trainer"]["seed"] == 17
assert c["trainer"]["resume_mode"] == "none"
assert c["generator"]["max_turns"] == 8 and c["generator"]["n_samples_per_prompt"] == 4
assert c["trainer"]["epochs"] == 1
assert c["trainer"]["terminal_rlsd"]["enabled"] == (m in ("pure_rlsd","hindsight_rlsd"))
PY

if [[ "${PREFLIGHT_ONLY:-0}" == "1" ]]; then
  echo "prelaunch_validation=PASS method=$METHOD model_calls=0"
  exit 0
fi

mkdir -p "$SCRATCH_ROOT/r" "$SCRATCH_ROOT/t"
mkdir -p "$RUN_ROOT"/{logs,metrics,checkpoints,exports,home,tmp,cache}
mkdir -p "$RUN_ROOT/cache"/{apptainer,apptainer_tmp,hf,torch}
SOURCE_PROVENANCE_OUT=$RUN_ROOT/metrics/provenance.jsonl
[[ ! -e "$SOURCE_PROVENANCE_OUT" ]]
"$PYTHON" - "$SOURCE_PROVENANCE_BASE" "$SOURCE_PROVENANCE_OUT" <<'PY'
import os,sys
src,dst=sys.argv[1:]
payload=open(src,"rb").read()
fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
try:
    offset=0
    while offset<len(payload): offset+=os.write(fd,payload[offset:])
    os.fsync(fd)
finally:
    os.close(fd)
dirfd=os.open(os.path.dirname(dst),os.O_RDONLY)
try: os.fsync(dirfd)
finally: os.close(dirfd)
PY
[[ "$(sha256sum "$RUN_ROOT/metrics/provenance.jsonl" | awk '{print $1}')" == "$EXPECTED_SOURCE_PROVENANCE_SHA" ]]

export CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7
export RAY_TMPDIR=$RAY_TMPDIR
if [[ "$ATTEMPT_VARIANT" == "actor_mask_startupfix1" || ( "$ATTEMPT_VARIANT" == "actor_mask_gate1" && "$METHOD" == "hindsight_rlsd" ) ]]; then
  # Ray/vLLM derive Unix socket endpoints from temporary roots; keep them short.
  mkdir -p "$RAY_TMPDIR" "$RAY_TMPDIR/tmp"
  export TMPDIR=$RAY_TMPDIR/tmp
  export TMP=$TMPDIR
  export TEMP=$TMPDIR
else
  export TMPDIR=$SCRATCH_ROOT/t
fi
export VLLM_USE_V1=1
export VLLM_ENABLE_V1_MULTIPROCESSING=0
export VLLM_ALLOW_INSECURE_SERIALIZATION=1
export VLLM_USE_RAY_SPMD_WORKER=1
export VLLM_USE_RAY_COMPILED_DAG=0
export VLLM_RAY_PER_WORKER_GPUS=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PATH="$HELPER_ROOT/bin:$HELPER_ROOT/utils/bin:$HELPER_ROOT/utils/sbin:$PATH"
export LD_LIBRARY_PATH="$HELPER_ROOT/utils/lib:${LD_LIBRARY_PATH:-}"
export PYTHONPATH="$ROW_ALIGNMENT_SKYRL_ROOT:$REPO_ROOT/src:$REPO_ROOT/scripts:$RUNTIME_ROOT/project/src:$RUNTIME_ROOT/tmp/skyrl-upstream/skyrl-train:$RUNTIME_ROOT/tmp/endless-terminals-upstream:$OVERLAY_ROOT/scripts"
export APPTAINERENV_HOME=$RUN_ROOT/home
export APPTAINER_CACHEDIR=$RUN_ROOT/cache/apptainer
export APPTAINER_TMPDIR=$RUN_ROOT/cache/apptainer_tmp
export HF_HOME=$RUN_ROOT/cache/hf
export TORCH_HOME=$RUN_ROOT/cache/torch
export PYTHONUNBUFFERED=1

{
  echo "attempt_id=$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1]))["attempt_id"])' "$ATTEMPT_MANIFEST")"
  echo "started_utc=$(date -u -Is)"
  echo "server_base_head=$BASE_HEAD"
  echo "server_repo_status=clean"
  echo "github_authoritative_main=$AUTHORITATIVE_MAIN_COMMIT"
  echo "row_alignment_code_commit=$ROW_ALIGNMENT_CODE_COMMIT"
  echo "worker_commit=$WORKER_COMMIT"
  echo "worker_sha256=$EXPECTED_WORKER_SHA"
  echo "pinned_skyrl_head=$EXPECTED_SKYRL_HEAD"
  echo "active_training_batch_sha256=$EXPECTED_ACTIVE_TRAINING_BATCH_SHA"
  echo "overlay_training_batch_sha256=$EXPECTED_OVERLAY_TRAINING_BATCH_SHA"
  echo "worker_utils_sha256=$EXPECTED_WORKER_UTILS_SHA"
  echo "row_alignment_patch_sha256=$EXPECTED_ROW_PATCH_SHA"
  echo "row_alignment_preflight_sha256=$EXPECTED_PREFLIGHT_SHA"
  if [[ "$ATTEMPT_VARIANT" == "actor_mask_retry1" || "$ATTEMPT_VARIANT" == "actor_mask_gate1" || "$ATTEMPT_VARIANT" == "actor_mask_startupfix1" ]]; then
    echo "actor_mask_preflight_report_sha256=$EXPECTED_ACTOR_MASK_REPORT_SHA"
  fi
  echo "overlay_source_identity=$OVERLAY_VERIFY_JSON"
  echo "config_sha256=$EXPECTED_CONFIG_SHA"
  echo "dev4_dataset_sha256=$EXPECTED_DATA_SHA"
  echo "dev4_source_only_provenance_sha256=$EXPECTED_SOURCE_PROVENANCE_SHA"
  echo "model_path=$MODEL_PATH"
  echo "method=$METHOD seed=17 policy_sp=2 vllm_tp=4 H8=8 fresh_rollouts=16 updates_target=1"
  echo "run_root=$RUN_ROOT"
  echo "attempt_manifest=$ATTEMPT_MANIFEST"
  echo "ray_tmpdir=$RAY_TMPDIR tmpdir=$TMPDIR"
  echo "prelaunch_counters model_calls=0 target_rollouts=0 optimizer_updates=0 critic_calls=0 teacher_forwards=0 blind_eval=0 formal_eval=0"
  df -B1 /mnt/data/ywj
  nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv,noheader
} > "$LOG_PATH"
sync -f "$LOG_PATH"

cd "$RUNTIME_ROOT/project"
exec "$PYTHON" "$OVERLAY_ROOT/scripts/turn_credit_pilot_train.py" --resolved-config "$CONFIG_PATH" >> "$LOG_PATH" 2>&1
