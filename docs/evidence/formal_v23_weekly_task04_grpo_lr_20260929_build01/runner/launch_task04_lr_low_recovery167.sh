#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 0 ]]; then
  echo "Protocol 167 launcher accepts no arm argument; LR-HIGH is not authorized" >&2
  exit 64
fi

ROOT="/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01"
BUNDLE="/mnt/data/ywj/formal_v23_task04_execution_bundle_recovery167_c0cca57"
EVIDENCE="$BUNDLE/docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
TASK03_ROOT="/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04"
PYTHON="/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
TRAINER="$TASK03_ROOT/runtime/turn_credit_pilot_train.py"
BOOTSTRAP="$EVIDENCE/runtime/task04_train_bootstrap.py"
PREFLIGHT="$EVIDENCE/runtime/task04_lr_low_recovery167_preflight.py"
CONTRACT="$EVIDENCE/runtime/task04_lr_low_recovery167_contract.py"
AUTH="$ROOT/status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json"
AUTH_SHA="${TASK04_AUTH_SHA256:-}"
CONFIG="$EVIDENCE/configs/lr_low_recovery167_resolved.json"
INVENTORY="$EVIDENCE/manifests/task04_execution_bundle_recovery167_sha256.json"
GATE_C="$EVIDENCE/status/task04_lr_low_recovery167_gate_c_audit.json"
GATE_D="$EVIDENCE/status/task04_lr_low_recovery167_launcher_preflight.json"
PREMODEL="$ROOT/manifests/task04_premodel_manifest.json"
RUN="$ROOT/runs/lr_low_recovery167"
ENDPOINT="$ROOT/runs/lr_low_recovery167_endpoint"
COMPAT="$ROOT/compat/lr_low_recovery167_update10"
RESOURCE="$ROOT/status/lr_low_recovery167_train_start_resource_preflight.json"
RUN_STARTED="$RUN/status/RUN_STARTED.json"

[[ -x "$PYTHON" && -f "$TRAINER" && -f "$BOOTSTRAP" && -f "$PREFLIGHT" && -f "$CONTRACT" && -f "$CONFIG" && -f "$INVENTORY" && -f "$GATE_C" && -f "$GATE_D" && -f "$PREMODEL" && -f "$AUTH" ]]
[[ -n "$AUTH_SHA" ]] || { echo "TASK04_AUTH_SHA256 is required" >&2; exit 90; }
[[ "$(hostname)" == "lh4090-node031" ]] || { echo "unexpected host" >&2; exit 91; }

# Validate the future V4 bytes and their bindings without importing a model.
"$PYTHON" - "$ROOT" "$BUNDLE" "$TASK03_ROOT" "$AUTH" "$AUTH_SHA" "$CONFIG" "$INVENTORY" "$GATE_C" "$GATE_D" "$PREMODEL" "$RUN" "$ENDPOINT" "$COMPAT" <<'PY'
import hashlib, json, sys
from pathlib import Path
root, bundle, task03, auth_path = map(Path, sys.argv[1:5])
expected_sha, config, inventory, gate_c, gate_d, premodel = sys.argv[5:11]
run, endpoint, compat = map(Path, sys.argv[11:14])
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if sha(auth_path) != expected_sha:
    raise SystemExit("V4 authorization SHA256 mismatch")
auth = json.loads(auth_path.read_text(encoding="utf-8"))
evidence = bundle / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
bindings = {
    "preflight_helper_sha256": sha(evidence / "runtime/task04_lr_low_recovery167_preflight.py"),
    "execution_bundle_inventory_sha256": sha(inventory),
    "recovery_resolved_config_sha256": sha(config),
    "task04_train_parquet_sha256": sha(root / "data/task04_train_seed17_first10.parquet"),
    "rollout_seed_map_sha256": sha(root / "manifests/task04_rollout_seed_map.json"),
    "endpoint_manifest_sha256": sha(task03 / "manifests/task03_eval_manifest.json"),
    "task03_trainer_sha256": sha(task03 / "runtime/turn_credit_pilot_train.py"),
    "gate_c_audit_sha256": sha(gate_c),
    "gate_d_preflight_sha256": sha(gate_d),
    "premodel_manifest_sha256": sha(premodel),
}
sys.path.insert(0, str(evidence / "runtime"))
from task04_lr_low_recovery167_contract import EXPECTED_OUTPUT_ROOTS, validate_v4_authorization
validate_v4_authorization(auth, expected_sha256=expected_sha, actual_bindings=bindings,
    actual_output_roots={"run_root": str(run), "endpoint_root": str(endpoint), "compatibility_root": str(compat)})
if auth.get("status") != "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4":
    raise SystemExit("only a distinct V4 LOW-only authorization is accepted")
if any(Path(p).exists() or Path(p).is_symlink() for p in EXPECTED_OUTPUT_ROOTS.values()):
    raise SystemExit("recovery167 output collision; no overwrite/resume")
PY

# Gate D and the future launcher execute this exact shared model-free path.
SOURCE_COMMIT="$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_git_commit"])' "$INVENTORY")"
"$PYTHON" "$PREFLIGHT" --bundle-root "$BUNDLE" --inventory "$INVENTORY" \
  --source-commit "$SOURCE_COMMIT" --attestation "$RESOURCE" --purpose launcher

# Only after a separately authorized future V4 passes the shared gate may the
# one-shot run root and RUN_STARTED marker be created.
mkdir "$RUN"
mkdir -p "$RUN/status" "$RUN/metrics" "$RUN/checkpoints" "$RUN/exports"
"$PYTHON" - "$RUN_STARTED" "$AUTH_SHA" <<'PY'
import json, os, socket, sys
from datetime import datetime, timezone
path, auth_sha = sys.argv[1:]
payload = {"status": "TASK04_LR_LOW_RECOVERY167_RUN_STARTED", "arm": "LR-LOW",
    "utc": datetime.now(timezone.utc).isoformat(), "host": socket.gethostname(),
    "authorization_sha256": auth_sha, "model_calls": 0, "optimizer_updates": 0,
    "critic_calls": 0, "teacher_forwards": 0}
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    json.dump(payload, stream, sort_keys=True); stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
dfd = os.open(os.path.dirname(path), os.O_RDONLY); os.fsync(dfd); os.close(dfd)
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
        stream.write(value); stream.flush(); os.fsync(stream.fileno())
dfd = os.open(str(root / "status"), os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
exit "$RUN_RC"
