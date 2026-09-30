#!/usr/bin/env bash
set -euo pipefail

ROOT="/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01"
BUNDLE="/mnt/data/ywj/formal_v23_task04_execution_bundle"
EVIDENCE="$BUNDLE/docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
TASK03_ROOT="/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04"
PYTHON="/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
TRAINER="$TASK03_ROOT/runtime/turn_credit_pilot_train.py"
BOOTSTRAP="$EVIDENCE/runtime/task04_train_bootstrap.py"
AUTH="$ROOT/status/TASK04_MODEL_CALL_AUTHORIZED.json"

case "${1:-}" in
  LR-LOW)
    ARM="lr_low"
    CONFIG="$ROOT/configs/lr_low_resolved.json"
    FUTURE_ARM_PAIRS=1
    ;;
  LR-HIGH)
    ARM="lr_high"
    CONFIG="$ROOT/configs/lr_high_resolved.json"
    FUTURE_ARM_PAIRS=0
    ;;
  *)
    echo "usage: $0 LR-LOW|LR-HIGH" >&2
    exit 64
    ;;
esac

RUN="$ROOT/runs/$ARM"
ENDPOINT="$ROOT/runs/${ARM}_endpoint"
COMPAT="$ROOT/compat/${ARM}_update10"
RESOURCE="$ROOT/status/${ARM}_train_start_resource_preflight.json"
RUN_STARTED="$RUN/status/RUN_STARTED.json"

[[ -x "$PYTHON" && -f "$TRAINER" && -f "$BOOTSTRAP" && -f "$CONFIG" && -f "$AUTH" ]]
[[ -n "${TASK04_AUTH_SHA256:-}" ]] || { echo "TASK04_AUTH_SHA256 is required" >&2; exit 90; }

"$PYTHON" - "$ROOT" "$EVIDENCE" "$TASK03_ROOT" "$ARM" "$CONFIG" "$AUTH" "$TASK04_AUTH_SHA256" "$FUTURE_ARM_PAIRS" "$RUN" "$ENDPOINT" "$COMPAT" "$RESOURCE" "$RUN_STARTED" <<'PY'
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

root, bundle_evidence, task03_root = map(Path, sys.argv[1:4])
arm = sys.argv[4]
config_path, auth_path = map(Path, sys.argv[5:7])
expected_auth_sha = sys.argv[7]
future_pairs = int(sys.argv[8])
run, endpoint, compat, resource, run_started = map(Path, sys.argv[9:14])
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()

auth = json.loads(auth_path.read_text(encoding="utf-8"))
manifest_path = root / "manifests/task04_premodel_manifest.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
if auth.get("status") != "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2":
    raise SystemExit("missing TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2 status")
if arm != "lr_low":
    raise SystemExit("V2 authorization is LR-LOW-only; LR-HIGH is not authorized")
if sha(auth_path) != expected_auth_sha:
    raise SystemExit("authorization SHA256 differs from externally reverse-verified value")
if auth.get("binding_hashes", {}).get("task04_premodel_manifest_sha256") != sha(manifest_path):
    raise SystemExit("authorization does not bind the current TASK04 manifest")
expected_arm = {"lr_low": ("LR-LOW", 5e-7), "lr_high": ("LR-HIGH", 2e-6)}[arm]
if not any(item.get("name") == expected_arm[0] and float(item.get("learning_rate")) == expected_arm[1] for item in auth.get("arms", [])):
    raise SystemExit("requested arm is not explicitly authorized")
if auth.get("execution_order") != ["LR-LOW"] or auth.get("one_shot", {}).get("no_retry_or_resume") is not True:
    raise SystemExit("LR-LOW-only authorization sequencing/one-shot rule is missing")
if manifest.get("status") != "TASK04_MODEL_FREE_INPUTS_BUILT_NO_MODEL_AUTHORIZATION":
    raise SystemExit("unexpected frozen TASK04 input manifest status")
config = json.loads(Path(config_path).read_text(encoding="utf-8"))
if Path(config["trainer"]["ckpt_path"]).parent != run or Path(config["trainer"]["export_path"]).parent != run:
    raise SystemExit("resolved config output roots differ from the one-shot arm root")

if arm == "lr_high":
    low_seal = root / "status/TASK04_LR_LOW_SEALED.json"
    if not low_seal.is_file() or low_seal.is_symlink():
        raise SystemExit("LR-HIGH is gated on a reverse-verified LR-LOW seal")
    low = json.loads(low_seal.read_text(encoding="utf-8"))
    if low.get("status") != "TASK04_LR_LOW_SEALED_GITHUB_REVERSE_VERIFIED" or low.get("github_reverse_verified") is not True:
        raise SystemExit("LR-LOW seal has not passed GitHub reverse verification")

targets = (run, endpoint, compat)
if any(path.exists() or path.is_symlink() for path in targets):
    raise SystemExit("one-shot TASK04 arm output already exists; refusing retry/overwrite")
if Path(resource).exists() or Path(resource).is_symlink() or Path(run_started).exists() or Path(run_started).is_symlink():
    raise SystemExit("one-shot TASK04 start evidence already exists; refusing retry")

# Preserve all unrelated processes. A concurrent TASK03/TASK04 trainer is a hard stop.
ancestors = set()
pid = os.getpid()
while pid > 1:
    ancestors.add(pid)
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().split()
        pid = int(fields[3])
    except (FileNotFoundError, ProcessLookupError, ValueError, IndexError):
        break
active = []
for entry in Path("/proc").iterdir():
    if not entry.name.isdigit() or int(entry.name) in ancestors:
        continue
    try:
        cmdline = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        continue
    if "turn_credit_pilot_train.py" in cmdline or "formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/" in cmdline:
        active.append({"pid": int(entry.name), "cmdline": cmdline[:500]})
if active:
    raise SystemExit(f"active TASK03/TASK04 run detected: {active}")

gpu = subprocess.run(["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True)
gpus = []
for line in gpu.stdout.strip().splitlines():
    index, name, memory = [part.strip() for part in line.split(",")]
    gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
if len(gpus) != 8 or any(item["name"] != "NVIDIA GeForce RTX 4090" or item["memory_used_mib"] != 0 for item in gpus):
    raise SystemExit(f"TASK04 GPU resource gate failed: {gpus}")

sys.path.insert(0, str(bundle_evidence / "runtime"))
from task04_optimizer_contract import DISK_GUARD_BYTES, projected_free_bytes
free = shutil.disk_usage("/mnt/data").free
projected = projected_free_bytes(free, (), future_pairs)
if projected < DISK_GUARD_BYTES:
    raise SystemExit(f"TASK04 projected disk guard failed: free={free}, projected={projected}")

record = {
    "event": "task04_train_start_resource_preflight_pass",
    "utc": datetime.now(timezone.utc).isoformat(),
    "host": socket.gethostname(),
    "arm": expected_arm[0],
    "authorization_sha256": sha(auth_path),
    "task04_premodel_manifest_sha256": sha(manifest_path),
    "resolved_config_sha256": sha(config_path),
    "trainer_sha256": sha(Path(task03_root) / "runtime/turn_credit_pilot_train.py"),
    "free_bytes": free,
    "projected_free_bytes": projected,
    "reserved_bytes": free - projected,
    "disk_guard_bytes": DISK_GUARD_BYTES,
    "future_arm_pairs": future_pairs,
    "gpus": gpus,
    "matching_active_runs": active,
    "model_instantiated": False,
    "model_calls": 0,
    "generation_requests": 0,
    "optimizer_updates": 0,
    "critic_calls": 0,
    "teacher_forwards": 0,
    "evaluations": 0,
}
path = Path(resource)
path.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    json.dump(record, stream, sort_keys=True)
    stream.write("\n")
    stream.flush()
    os.fsync(stream.fileno())
dirfd = os.open(str(path.parent), os.O_RDONLY)
os.fsync(dirfd)
os.close(dirfd)
PY

mkdir -p "$ROOT/runs"
mkdir "$RUN"
mkdir -p "$RUN/status" "$RUN/metrics" "$RUN/checkpoints" "$RUN/exports"
export TASK03_TRAINER_SOURCE="$TRAINER"
export TASK04_ARM_CONTRACT_DIR="$EVIDENCE/runtime/$ARM"
export TASK04_LR_ARM="$1"
export PYTHONPATH="$EVIDENCE/runtime/$ARM:$EVIDENCE/runtime:$TASK03_ROOT/runtime:$TASK03_ROOT/runtime/terminal_overlay:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1

"$PYTHON" - "$RUN_STARTED" "$1" "$TASK04_AUTH_SHA256" <<'PY'
import json, os, sys
from datetime import datetime, timezone
path, arm, auth_sha = sys.argv[1:]
payload = {"status": "TASK04_ARM_RUN_STARTED", "arm": arm, "utc": datetime.now(timezone.utc).isoformat(), "authorization_sha256": auth_sha, "model_calls": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0}
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    json.dump(payload, stream, sort_keys=True); stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
dfd = os.open(os.path.dirname(path), os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY

cd "$ROOT"
nvidia-smi --query-gpu=index,timestamp,memory.used,utilization.gpu,power.draw --format=csv,noheader,nounits -l 5 > "$RUN/gpu_telemetry.csv" 2> "$RUN/gpu_telemetry.stderr" &
GPU_SAMPLER_PID=$!
cleanup() { kill "$GPU_SAMPLER_PID" 2>/dev/null || true; wait "$GPU_SAMPLER_PID" 2>/dev/null || true; }
trap cleanup EXIT
set +e
"$PYTHON" "$BOOTSTRAP" --resolved-config "$CONFIG" > "$RUN/runner.log" 2>&1
RUN_RC=$?
set -e
"$PYTHON" - "$RUN" "$RUN_RC" <<'PY'
import json, os, sys
from datetime import datetime, timezone
from pathlib import Path
root, rc = Path(sys.argv[1]), int(sys.argv[2])
for name, value in (("exit_code", f"{rc}\n"), ("end_time", datetime.now(timezone.utc).isoformat()+"\n")):
    path = root / "status" / name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(value); stream.flush(); os.fsync(stream.fileno())
dfd = os.open(str(root / "status"), os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
exit "$RUN_RC"
