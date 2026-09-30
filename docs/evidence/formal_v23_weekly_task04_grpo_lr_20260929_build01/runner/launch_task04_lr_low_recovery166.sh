#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 0 ]]; then
  echo "Protocol 166 recovery launcher accepts no arm argument; LR-HIGH is not authorized" >&2
  exit 64
fi

ROOT="/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01"
BUNDLE="/mnt/data/ywj/formal_v23_task04_execution_bundle_recovery166_c06f91a"
EVIDENCE="$BUNDLE/docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
TASK03_ROOT="/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04"
PYTHON="/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
TRAINER="$TASK03_ROOT/runtime/turn_credit_pilot_train.py"
BOOTSTRAP="$EVIDENCE/runtime/task04_train_bootstrap.py"
CONTRACT="$EVIDENCE/runtime/task04_lr_low_optimizer_contract.py"
AUTH="$ROOT/status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3.json"
AUTH_SHA="${TASK04_AUTH_SHA256:-}"
CONFIG="$EVIDENCE/configs/lr_low_recovery166_resolved.json"
INVENTORY="$EVIDENCE/manifests/task04_execution_bundle_recovery166_final_sha256.json"
AUDIT="$ROOT/status/lr_low_recovery166_live_prelaunch_audit.json"
RUN="$ROOT/runs/lr_low_recovery166"
ENDPOINT="$ROOT/runs/lr_low_recovery166_endpoint"
COMPAT="$ROOT/compat/lr_low_recovery166_update10"
RESOURCE="$ROOT/status/lr_low_recovery166_train_start_resource_preflight.json"
RUN_STARTED="$RUN/status/RUN_STARTED.json"

[[ -x "$PYTHON" && -f "$TRAINER" && -f "$BOOTSTRAP" && -f "$CONTRACT" && -f "$CONFIG" && -f "$INVENTORY" && -f "$AUDIT" && -f "$AUTH" ]]
[[ -n "$AUTH_SHA" ]] || { echo "TASK04_AUTH_SHA256 is required" >&2; exit 90; }

"$PYTHON" - "$ROOT" "$BUNDLE" "$EVIDENCE" "$TASK03_ROOT" "$AUTH" "$AUTH_SHA" "$CONFIG" "$INVENTORY" "$AUDIT" "$RUN" "$ENDPOINT" "$COMPAT" "$RESOURCE" "$RUN_STARTED" <<'PY'
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

root, bundle, evidence, task03_root = map(Path, sys.argv[1:5])
auth_path = Path(sys.argv[5])
expected_auth_sha = sys.argv[6]
config_path, inventory_path, audit_path = map(Path, sys.argv[7:10])
run, endpoint, compat, resource, run_started = map(Path, sys.argv[10:15])
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()

if socket.gethostname() != "lh4090-node031":
    raise SystemExit(f"unexpected host: {socket.gethostname()}")
if sha(auth_path) != expected_auth_sha:
    raise SystemExit("runtime V3 authorization SHA256 mismatch")
auth = json.loads(auth_path.read_text(encoding="utf-8"))
sys.path.insert(0, str(evidence / "runtime"))
from task04_lr_low_recovery166_contract import (
    EXPECTED_OUTPUT_ROOTS,
    sha256_file,
    validate_v3_authorization,
)

binding_paths = {
    "protocol166_bootstrap_sha256": evidence / "runtime/task04_train_bootstrap.py",
    "unique_lr_low_contract_sha256": evidence / "runtime/task04_lr_low_optimizer_contract.py",
    "execution_bundle_inventory_sha256": inventory_path,
    "recovery_resolved_config_sha256": config_path,
    "task04_train_parquet_sha256": root / "data/task04_train_seed17_first10.parquet",
    "rollout_seed_map_sha256": root / "manifests/task04_rollout_seed_map.json",
    "endpoint_manifest_sha256": task03_root / "manifests/task03_eval_manifest.json",
    "task03_trainer_sha256": Path(sys.argv[4]) / "runtime/turn_credit_pilot_train.py",
    "live_audit_sha256": audit_path,
    "disk_reservation_evidence_sha256": audit_path,
    "premodel_manifest_sha256": root / "manifests/task04_premodel_manifest.json",
}
actual_bindings = {key: sha256_file(path) for key, path in binding_paths.items()}
audit = json.loads(audit_path.read_text(encoding="utf-8"))
if audit.get("status") != "TASK04_RECOVERY166_LIVE_MODEL_FREE_AUDIT_PASS":
    raise SystemExit("Protocol 166 Gate C live audit is not PASS")
if audit.get("host") != "lh4090-node031" or audit.get("model_calls") != 0:
    raise SystemExit("Gate C audit host/counter contract mismatch")
validate_v3_authorization(
    auth,
    expected_sha256=expected_auth_sha,
    actual_bindings=actual_bindings,
    actual_output_roots={
        "run_root": str(run),
        "endpoint_root": str(endpoint),
        "compatibility_root": str(compat),
    },
)

config = json.loads(config_path.read_text(encoding="utf-8"))
if config["trainer"]["ckpt_path"] != str(run / "checkpoints") or config["trainer"]["export_path"] != str(run / "exports"):
    raise SystemExit("recovery config output paths differ from V3 namespace")
if config["trainer"]["policy"]["model"]["path"] != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B":
    raise SystemExit("recovery config model path differs from the frozen Qwen3-8B")
if config["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7 or config["trainer"]["seed"] != 17:
    raise SystemExit("recovery config LR/seed differs from V3 scope")
if config["trainer"]["resume_mode"] != "none" or config["trainer"]["resume_path"] is not None:
    raise SystemExit("fresh replacement config must not resume")

# Re-check the one-shot roots and live resources at launch time; do not clean up.
if any(path.exists() or path.is_symlink() for path in (run, endpoint, compat, resource, run_started)):
    raise SystemExit("Protocol 166 output collision; refusing replay/overwrite")
ancestors = set()
pid = os.getpid()
while pid > 1:
    ancestors.add(pid)
    try:
        pid = int(Path(f"/proc/{pid}/stat").read_text().split()[3])
    except (FileNotFoundError, ProcessLookupError, ValueError, IndexError):
        break
active = []
for entry in Path("/proc").iterdir():
    if not entry.name.isdigit() or int(entry.name) in ancestors:
        continue
    try:
        cmd = (entry / "cmdline").read_bytes().replace(bytes([0]), b" ").decode(errors="replace")
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        continue
    if "turn_credit_pilot_train.py" in cmd or "formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/" in cmd:
        active.append({"pid": int(entry.name), "cmdline": cmd[:400]})
if active:
    raise SystemExit(f"active TASK03/TASK04 training detected: {active}")
gpu_result = subprocess.run(
    ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
    check=True, capture_output=True, text=True,
)
gpus = []
for line in gpu_result.stdout.strip().splitlines():
    index, name, memory = [part.strip() for part in line.split(",")]
    gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
if len(gpus) != 8 or any(g["name"] != "NVIDIA GeForce RTX 4090" or g["memory_used_mib"] != 0 for g in gpus):
    raise SystemExit(f"fresh V3 8x4090 idle gate failed: {gpus}")
sys.path.insert(0, str(evidence / "runtime"))
from task04_lr_low_optimizer_contract import FUTURE_ARM_PAIRS, projected_free_bytes
from task04_optimizer_contract import DISK_GUARD_BYTES
free = shutil.disk_usage("/mnt/data").free
projected = projected_free_bytes(free, (), FUTURE_ARM_PAIRS)
if projected < DISK_GUARD_BYTES:
    raise SystemExit(f"V3 full LOW+future reservation violates disk guard: {projected}")

# Preserve the consumed V2 attempt as immutable engineering evidence.
v2_record = json.loads((root / "manifests/task04_lr_low_v2_one_shot_hard_stop_20260930.json").read_text())
for item in v2_record["remote_artifacts"]:
    path = root / item["path"]
    if path.stat().st_size != item["bytes"] or sha(path) != item["sha256"]:
        raise SystemExit(f"preserved V2 evidence changed: {item['path']}")

resource_record = {
    "status": "TASK04_LR_LOW_RECOVERY166_TRAIN_START_RESOURCE_PREFLIGHT_PASS",
    "utc": datetime.now(timezone.utc).isoformat(),
    "host": socket.gethostname(),
    "authorization_sha256": expected_auth_sha,
    "gate_c_audit_sha256": actual_bindings["live_audit_sha256"],
    "recovery_config_sha256": actual_bindings["recovery_resolved_config_sha256"],
    "disk_free_bytes": free,
    "disk_projected_free_bytes": projected,
    "disk_guard_bytes": DISK_GUARD_BYTES,
    "future_arm_pairs_reserved": FUTURE_ARM_PAIRS,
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
resource.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(resource, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    json.dump(resource_record, stream, sort_keys=True, indent=2)
    stream.write("\n")
    stream.flush()
    os.fsync(stream.fileno())
dfd = os.open(resource.parent, os.O_RDONLY)
os.fsync(dfd)
os.close(dfd)
PY

mkdir "$RUN"
mkdir -p "$RUN/status" "$RUN/metrics" "$RUN/checkpoints" "$RUN/exports"
"$PYTHON" - "$RUN_STARTED" "$AUTH_SHA" <<'PY'
import json, os, socket, sys
from datetime import datetime, timezone
path, auth_sha = sys.argv[1:]
payload = {
    "status": "TASK04_LR_LOW_RECOVERY166_RUN_STARTED",
    "arm": "LR-LOW",
    "utc": datetime.now(timezone.utc).isoformat(),
    "host": socket.gethostname(),
    "authorization_sha256": auth_sha,
    "model_calls": 0,
    "optimizer_updates": 0,
    "critic_calls": 0,
    "teacher_forwards": 0,
}
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    json.dump(payload, stream, sort_keys=True)
    stream.write("\n")
    stream.flush()
    os.fsync(stream.fileno())
dfd = os.open(os.path.dirname(path), os.O_RDONLY)
os.fsync(dfd)
os.close(dfd)
PY

export TASK03_TRAINER_SOURCE="$TRAINER"
export TASK04_LR_ARM="LR-LOW"
export PYTHONPATH="$EVIDENCE/runtime:$TASK03_ROOT/runtime:$TASK03_ROOT/runtime/terminal_overlay:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts:/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1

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
import os, sys
from datetime import datetime, timezone
from pathlib import Path
root, rc = Path(sys.argv[1]), int(sys.argv[2])
for name, value in (("exit_code", f"{rc}\n"), ("end_time", datetime.now(timezone.utc).isoformat()+"\n")):
    path = root / "status" / name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
dfd = os.open(str(root / "status"), os.O_RDONLY)
os.fsync(dfd)
os.close(dfd)
PY
exit "$RUN_RC"
