#!/usr/bin/env bash
set -euo pipefail

# Run on the lab server after the user relays one archive and its manifest into
# /mnt/data/ywj/formal_v21_runtime/relay. Every cache, SIF, log, and temporary
# workspace is project-owned. No registry, apt, or pip access is used.

ARCHIVE=${1:-}
MANIFEST=${2:-}
SOURCE_ROOT=${3:-/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local}
ROOT=${TERMIGEN_RUNTIME_ROOT:-/mnt/data/ywj/formal_v21_runtime}
AP=${APPTAINER_BIN:-/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer}
TASK_ID=R_package_dependency_missing_medium
EXPECTED_COMMIT=03bddac74ada2fa344df0e93b4a3ace2034294d1
EXPECTED_DOCKERFILE_SHA256=ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b

if [[ -z "$ARCHIVE" || -z "$MANIFEST" ]]; then
  echo "usage: $0 /mnt/data/ywj/formal_v21_runtime/relay/archive.tar /mnt/data/ywj/formal_v21_runtime/relay/archive.manifest.json [source-root]" >&2
  exit 2
fi
[[ -f "$ARCHIVE" && -f "$MANIFEST" ]] || { echo "archive or manifest missing" >&2; exit 2; }
[[ -x "$AP" ]] || { echo "project-owned Apptainer not found: $AP" >&2; exit 2; }

mkdir -p "$ROOT"/{cache,tmp,import,logs}
export APPTAINER_CACHEDIR="$ROOT/cache"
export APPTAINER_TMPDIR="$ROOT/tmp"
export TMPDIR="$ROOT/tmp"
export APPTAINER_IGNORE_SUBUID=1

eval "$(python3 - "$MANIFEST" "$ARCHIVE" <<'PY'
import json
import shlex
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text())
archive = Path(sys.argv[2])
if manifest["source_commit"] != "03bddac74ada2fa344df0e93b4a3ace2034294d1":
    raise SystemExit("source commit mismatch")
if manifest["task_id"] != "R_package_dependency_missing_medium":
    raise SystemExit("task mismatch")
if manifest["platform"] != "linux/amd64":
    raise SystemExit("platform mismatch")
if manifest["dockerfile_sha256"] != "ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b":
    raise SystemExit("Dockerfile hash mismatch")
if archive.name != manifest["archive_name"]:
    raise SystemExit("archive filename mismatch")
print("EXPECTED_SHA256=" + shlex.quote(manifest["archive_sha256"]))
print("EXPECTED_BYTES=" + shlex.quote(str(manifest["archive_bytes"])))
PY
)"

actual_sha256=$(sha256sum "$ARCHIVE" | awk '{print $1}')
actual_bytes=$(stat -c '%s' "$ARCHIVE")
[[ "$actual_sha256" == "$EXPECTED_SHA256" ]] || { echo "archive SHA256 mismatch" >&2; exit 3; }
[[ "$actual_bytes" == "$EXPECTED_BYTES" ]] || { echo "archive byte-size mismatch" >&2; exit 3; }

TASK_ROOT="$SOURCE_ROOT/environments_harbor/$TASK_ID"
TEST_ROOT="$TASK_ROOT/tests"
[[ -d "$TEST_ROOT" ]] || { echo "frozen task tests missing" >&2; exit 3; }

SIF="$ROOT/import/termigen_${TASK_ID}_03bddac_linux_amd64.sif"
IMPORT_LOG="$ROOT/logs/${TASK_ID}.import.log"
RUN_LOG="$ROOT/logs/${TASK_ID}.run.log"
RESULT="$ROOT/termigen_canary_runtime_result.json"
if [[ -e "$SIF" ]]; then
  echo "refusing to overwrite existing SIF: $SIF" >&2
  exit 4
fi

# Local archive conversion: the input is a local docker-archive URI, so this
# command has no registry, apt, or pip dependency.
"$AP" build --fakeroot --disable-cache "$SIF" "docker-archive://$ARCHIVE" >"$IMPORT_LOG" 2>&1

WORK=$(mktemp -d "$ROOT/disposable_canary.XXXXXX")
cleanup() {
  rm -rf "$WORK"
}
trap cleanup EXIT
mkdir -p "$WORK/logs/verifier"

set +e
"$AP" exec --cleanenv --containall --writable-tmpfs \
  -B "$TEST_ROOT:/tests:ro" \
  -B "$WORK/logs:/logs:rw" \
  "$SIF" /bin/sh -lc 'test -x /bin/sh && test -d /tests && test -d /home/user' \
  >"$RUN_LOG" 2>&1
shell_rc=$?

"$AP" exec --cleanenv --containall --writable-tmpfs \
  -B "$TEST_ROOT:/tests:ro" \
  -B "$WORK/logs:/logs:rw" \
  "$SIF" /bin/sh -lc '/tests/test.sh' \
  >>"$RUN_LOG" 2>&1
verifier_rc=$?
set -e

verifier_runnable=false
if [[ -f "$WORK/logs/verifier/reward.txt" ]]; then
  verifier_runnable=true
fi
pristine_result=FAIL
[[ "$verifier_rc" -eq 0 ]] && pristine_result=PASS

image_sha256=$(sha256sum "$SIF" | awk '{print $1}')
python3 - "$RESULT" "$TASK_ID" "$EXPECTED_SHA256" "$actual_sha256" "$actual_bytes" "$SIF" "$image_sha256" "$shell_rc" "$verifier_rc" "$verifier_runnable" "$pristine_result" "$IMPORT_LOG" "$RUN_LOG" "$AP" <<'PY'
import json
import sys
from pathlib import Path

(
    result_path,
    task_id,
    expected_archive_sha256,
    actual_archive_sha256,
    archive_bytes,
    sif_path,
    sif_sha256,
    shell_rc,
    verifier_rc,
    verifier_runnable,
    pristine_result,
    import_log,
    run_log,
    apptainer,
) = sys.argv[1:]
Path(result_path).write_text(json.dumps({
    "schema_version": "termigen_canary_runtime_result",
    "status": "RUNTIME_CANARY_PASS" if verifier_runnable == "True" else "BLOCKED_RUNTIME_PRIMITIVE",
    "task_id": task_id,
    "archive_sha256_expected": expected_archive_sha256,
    "archive_sha256_observed": actual_archive_sha256,
    "archive_bytes": int(archive_bytes),
    "sif_path": sif_path,
    "sif_sha256": sif_sha256,
    "apptainer": apptainer,
    "network_used_during_import_or_run": False,
    "shell_smoke": {"status": "PASS" if shell_rc == "0" else "FAIL", "returncode": int(shell_rc)},
    "verifier": {
        "runnable": verifier_runnable == "True",
        "returncode": int(verifier_rc),
        "pristine_result": pristine_result,
        "expected_unsolved_failure_is_acceptable": True,
    },
    "evidence": {"import_log": import_log, "run_log": run_log},
    "teardown": "PASS",
    "target_model_reward_rollouts": 0,
    "optimizer_updates": 0,
}, indent=2, sort_keys=True) + "\n")
PY

echo "result=$RESULT"
echo "sif=$SIF"
echo "sif_sha256=$image_sha256"
echo "shell_rc=$shell_rc verifier_rc=$verifier_rc verifier_runnable=$verifier_runnable"
