#!/usr/bin/env bash
set -euo pipefail
ROOT="/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build03"
RUN="/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build03/runs/task03_grpo_seed17_fullft_20updates"
AUTH="$ROOT/status/TASK03_MODEL_CALL_AUTHORIZED.json"
PYTHON="/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
CONFIG="$ROOT/configs/task03_resolved.json"
TRAINER="$ROOT/runtime/turn_credit_pilot_train.py"
if [[ ! -f "$AUTH" ]]; then
  echo "TASK03_MODEL_CALL_AUTHORIZED status file missing; refusing model call" >&2
  exit 90
fi
"$PYTHON" - "$AUTH" <<'PY'
import hashlib,json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
root=__import__("pathlib").Path(sys.argv[1]).parent.parent
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert d.get("status") == "TASK03_MODEL_CALL_AUTHORIZED"
assert d.get("github_reverse_verified") is True
assert d.get("task03_manifest_sha256") == sha(root/"manifests/task03_premodel_manifest.json")
assert d.get("prelaunch_attestation_sha256") == sha(root/"status/TASK03_PREMODEL_ATTESTATION.json")
PY
BASE_SUM="$ROOT/runs/eval_base_reference/summary.json"
if [[ ! -f "$BASE_SUM" ]]; then echo "runtime-matched BASE endpoint must complete before TASK03 training" >&2; exit 96; fi
"$PYTHON" - "$BASE_SUM" <<'PY'
import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
assert d.get("status") == "TASK03_BASE_RUNTIME_MATCHED_EVAL_COMPLETE"
assert d.get("completed_trajectories") == 40 and d.get("target_trajectories") == 40
assert d.get("optimizer_updates") == 0 and d.get("critic_calls") == 0 and d.get("teacher_forwards") == 0
assert d.get("blind_evaluation_trajectories") == 0 and d.get("formal_evaluation_trajectories") == 0
PY
"$PYTHON" - "$ROOT" <<'PY'
import json,os,shutil,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
root=Path(sys.argv[1])
sys.path.insert(0,str(root/"runtime"))
from task03_optimizer_contract import DISK_GUARD_BYTES,projected_free_bytes
run=root/"runs/task03_grpo_seed17_fullft_20updates"
for path in (run/"status/start_time",run/"status/exit_code",run/"runner.log"):
    assert not path.exists(), f"refusing existing TASK03 run artifact: {path}"
resource_path=root/"status/TASK03_TRAIN_START_RESOURCE_PREFLIGHT.json"
assert not resource_path.exists(), "TASK03 training start resource preflight already exists"
free=shutil.disk_usage("/mnt/data").free
projected=projected_free_bytes(free,())
assert projected>=DISK_GUARD_BYTES, f"TASK03 training projected disk guard failed: free={free}, projected={projected}"
gpu=subprocess.run(["nvidia-smi","--query-gpu=index,name,memory.used","--format=csv,noheader,nounits"],check=True,capture_output=True,text=True)
gpu_rows=[]
for line in gpu.stdout.strip().splitlines():
    index,name,memory=[part.strip() for part in line.split(",")]
    gpu_rows.append({"index":int(index),"name":name,"memory_used_mib":int(memory)})
assert len(gpu_rows)==8 and all(row["name"]=="NVIDIA GeForce RTX 4090" and row["memory_used_mib"]==0 for row in gpu_rows), f"GPU start gate failed: {gpu_rows}"
record={"event":"task03_train_start_resource_preflight_pass","utc":datetime.now(timezone.utc).isoformat(),"host":__import__("socket").gethostname(),"free_bytes":free,"projected_free_bytes":projected,"reserved_remaining_bytes":free-projected,"disk_guard_bytes":DISK_GUARD_BYTES,"completed_checkpoint_steps":[],"gpus":gpu_rows,"model_calls":0,"optimizer_updates":0,"critic_calls":0,"teacher_forwards":0}
fd=os.open(resource_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(record,f,sort_keys=True); f.write("\n"); f.flush(); os.fsync(f.fileno())
dfd=os.open(str(resource_path.parent),os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
for path in "$RUN/status/start_time" "$RUN/status/exit_code" "$RUN/runner.log"; do
  if [[ -e "$path" ]]; then echo "refusing existing run artifact: $path" >&2; exit 91; fi
done
mkdir -p "$RUN/status" "$RUN/metrics" "$RUN/checkpoints" "$RUN/exports"
export PYTHONPATH="$ROOT/runtime:$ROOT/runtime/terminal_overlay:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1
cd "$ROOT"
date -u +%FT%TZ > "$RUN/status/start_time"
nvidia-smi --query-gpu=index,timestamp,memory.used,utilization.gpu,power.draw --format=csv,noheader,nounits -l 5 > "$RUN/gpu_telemetry.csv" 2> "$RUN/gpu_telemetry.stderr" &
GPU_SAMPLER_PID=$!
cleanup() { kill "$GPU_SAMPLER_PID" 2>/dev/null || true; wait "$GPU_SAMPLER_PID" 2>/dev/null || true; }
trap cleanup EXIT
set +e
"$PYTHON" "$TRAINER" --resolved-config "$CONFIG" > "$RUN/runner.log" 2>&1
RUN_RC=$?
set -e
printf '%s\n' "$RUN_RC" > "$RUN/status/exit_code.tmp"
mv "$RUN/status/exit_code.tmp" "$RUN/status/exit_code"
date -u +%FT%TZ > "$RUN/status/end_time"
exit "$RUN_RC"
