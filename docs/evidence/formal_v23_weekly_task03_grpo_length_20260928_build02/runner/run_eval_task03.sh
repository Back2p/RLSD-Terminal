#!/usr/bin/env bash
set -euo pipefail
ROOT="/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build02"
PYTHON="/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
EVALUATOR="$ROOT/runtime/task03_eval.py"
AUTH="$ROOT/status/TASK03_MODEL_CALL_AUTHORIZED.json"
CONDITION="${1:-}"
case "$CONDITION" in
  TASK03_BASE_RUNTIME_MATCHED) RUN="$ROOT/runs/eval_base_reference" ;;
  TASK03_GRPO_UPDATE_5) RUN="$ROOT/runs/eval_step_05" ;;
  TASK03_GRPO_UPDATE_10) RUN="$ROOT/runs/eval_step_10" ;;
  TASK03_GRPO_UPDATE_20) RUN="$ROOT/runs/eval_step_20" ;;
  *) echo "condition is not in the frozen TASK03 eval allowlist" >&2; exit 92 ;;
esac
if [[ ! -f "$AUTH" ]]; then echo "TASK03 model-call authorization missing" >&2; exit 90; fi
"$PYTHON" - "$ROOT" "$AUTH" "$CONDITION" <<'PY'
import hashlib,json,subprocess,sys
from pathlib import Path
root=Path(sys.argv[1]); auth=json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); condition=sys.argv[3]
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert auth.get("status")=="TASK03_MODEL_CALL_AUTHORIZED"
assert auth.get("github_reverse_verified") is True
assert auth.get("task03_manifest_sha256")==sha(root/"manifests/task03_premodel_manifest.json")
assert auth.get("prelaunch_attestation_sha256")==sha(root/"status/TASK03_PREMODEL_ATTESTATION.json")
g=subprocess.run(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits"],check=True,capture_output=True,text=True)
mem=[int(line.strip()) for line in g.stdout.splitlines() if line.strip()]
assert len(mem)==8 and all(value==0 for value in mem), f"GPUs not all idle: {mem}"
assert __import__("shutil").disk_usage("/mnt/data").free >= 1100000000000, "disk guard failed"
completed_steps=()
run_paths={
  "TASK03_BASE_RUNTIME_MATCHED": root/"runs/eval_base_reference",
  "TASK03_GRPO_UPDATE_5": root/"runs/eval_step_05",
  "TASK03_GRPO_UPDATE_10": root/"runs/eval_step_10",
  "TASK03_GRPO_UPDATE_20": root/"runs/eval_step_20",
}
run=run_paths[condition]
if condition != "TASK03_BASE_RUNTIME_MATCHED":
    run=root/"runs/task03_grpo_seed17_fullft_20updates"
    assert (run/"status/exit_code").read_text().strip()=="0", "TASK03 training must exit successfully before checkpoint evaluation"
    events=[json.loads(line) for line in (run/"metrics/optimizer_steps.jsonl").read_text().splitlines() if line.strip()]
    successes=[int(e["global_step"]) for e in events if e.get("event")=="optimizer_step_success"]
    assert successes==list(range(1,21)), f"optimizer evidence sequence invalid: {successes}"
    expected=[5,10,20]
    account=[json.loads(line) for line in (run/"metrics/accounting.jsonl").read_text().splitlines() if line.strip()]
    saves=[int(e["protocol_update"]) for e in account if e.get("event")=="task03_checkpoint_export_pair_saved"]
    assert saves==expected, f"checkpoint/export schedule invalid: {saves}"
    completed_steps=tuple(saves)
    step=int(condition.rsplit("_",1)[-1])
    assert (run/f"exports/global_step_{step}/policy/config.json").is_file(), "planned HF export missing"
    assert (run/f"checkpoints/global_step_{step}/data.pt").is_file(), "planned resumable checkpoint missing"
slug=condition.lower()
preflight=root/"preflight"/f"{slug}_preflight.json"
assert preflight.is_file(), "condition-specific model-free evaluation preflight is missing"
assert not run_paths[condition].exists(), f"refusing existing eval output root: {run_paths[condition]}"
for name in (f"{slug}_attempted.json",f"{slug}_runner.log",f"{slug}_exit_code",f"{slug}_resource_preflight.json"):
    assert not (root/"status"/name).exists(), f"evaluation condition was already staged or attempted: {name}"
sys.path.insert(0,str(root/"runtime"))
from task03_optimizer_contract import DISK_GUARD_BYTES, projected_free_bytes
import os,shutil
free=shutil.disk_usage("/mnt/data").free
projected=projected_free_bytes(free,completed_steps)
assert projected>=DISK_GUARD_BYTES, f"TASK03 eval projected disk guard failed: free={free}, projected={projected}"
resource_path=root/"status"/f"{slug}_resource_preflight.json"
resource={"event":"task03_eval_resource_preflight_pass","condition":condition,"free_bytes":free,"projected_free_bytes":projected,"reserved_remaining_bytes":free-projected,"disk_guard_bytes":DISK_GUARD_BYTES,"completed_checkpoint_steps":list(completed_steps),"gpu_memory_used_mib":mem}
fd=os.open(resource_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(resource,f,sort_keys=True); f.write("\n"); f.flush(); os.fsync(f.fileno())
dfd=os.open(str(resource_path.parent),os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
SLUG=$(printf '%s' "$CONDITION" | tr '[:upper:]' '[:lower:]')
PREFLIGHT="$ROOT/preflight/${SLUG}_preflight.json"
if [[ ! -f "$PREFLIGHT" ]]; then echo "condition-specific model-free evaluation preflight is missing" >&2; exit 93; fi
if [[ -e "$RUN" ]]; then echo "refusing existing eval output root: $RUN" >&2; exit 94; fi
ATTEMPT="$ROOT/status/${SLUG}_attempted.json"
LOG="$ROOT/status/${SLUG}_runner.log"
EXIT="$ROOT/status/${SLUG}_exit_code"
if [[ -e "$ATTEMPT" || -e "$LOG" || -e "$EXIT" ]]; then echo "evaluation condition already attempted; no retry" >&2; exit 95; fi
"$PYTHON" - "$ATTEMPT" "$CONDITION" "$AUTH" <<'PY'
import hashlib,json,os,sys
from datetime import datetime,timezone
path,condition,auth_path=sys.argv[1:]
d={"event":"task03_eval_attempt_started","condition":condition,"utc":datetime.now(timezone.utc).isoformat(),"authorization_sha256":hashlib.sha256(open(auth_path,"rb").read()).hexdigest(),"model_calls_at_start":0,"optimizer_updates":0,"critic_calls":0,"teacher_forwards":0}
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(d,f,sort_keys=True); f.write("\n"); f.flush(); os.fsync(f.fileno())
dfd=os.open(os.path.dirname(path),os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
python3 - "$LOG" <<'PY'
import os,sys
fd=os.open(sys.argv[1],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644); os.fsync(fd); os.close(fd)
PY
export PYTHONPATH="$ROOT/runtime:$ROOT/runtime/terminal_overlay:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1
set +e
"$PYTHON" "$EVALUATOR" --run-eval --condition "$CONDITION" > "$LOG" 2>&1
RC=$?
set -e
printf '%s\n' "$RC" > "$EXIT.tmp"
mv "$EXIT.tmp" "$EXIT"
exit "$RC"
