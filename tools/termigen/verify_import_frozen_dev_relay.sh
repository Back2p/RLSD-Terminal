#!/usr/bin/env bash
set -euo pipefail

# Import one locally built, frozen TermiGen DEV archive on the lab server.
# All paths are project-owned; this script never reaches the network.

ARCHIVE=${1:-}
RELAY_MANIFEST=${2:-}
BREADTH_MANIFEST=${3:-docs/evidence/formal_v21/termigen_runtime_breadth_manifest.json}
SOURCE_ROOT=${4:-${TERMIGEN_SOURCE_ROOT:-}}
PROJECT_ROOT=${TERMIGEN_PROJECT_ROOT:-/mnt/data/ywj/formal_v21_runtime}
APPTAINER=${APPTAINER_BIN:-/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer}
IMPORT_DIR=${TERMIGEN_BREADTH_IMPORT_DIR:-$PROJECT_ROOT/breadth_import}
LOG_DIR=${TERMIGEN_BREADTH_LOG_DIR:-$PROJECT_ROOT/breadth_logs}
RESULT_DIR=${TERMIGEN_BREADTH_RESULT_DIR:-$PROJECT_ROOT/breadth_results}
PLATFORM=linux/amd64

if [[ -z "$ARCHIVE" || -z "$RELAY_MANIFEST" || -z "$SOURCE_ROOT" ]]; then
  echo "usage: $0 archive.tar archive.manifest.json breadth-manifest.json source-root" >&2
  exit 2
fi
[[ -f "$ARCHIVE" && -f "$RELAY_MANIFEST" && -f "$BREADTH_MANIFEST" ]] || {
  echo "archive, relay manifest, or breadth manifest missing" >&2
  exit 2
}
[[ -x "$APPTAINER" ]] || { echo "project-owned Apptainer missing: $APPTAINER" >&2; exit 2; }
[[ -d "$SOURCE_ROOT/.git" ]] || { echo "source checkout missing: $SOURCE_ROOT" >&2; exit 2; }

sha256() { sha256sum "$1" | awk '{print $1}'; }
file_bytes() { stat -c '%s' "$1"; }

eval "$(python3 - "$RELAY_MANIFEST" "$BREADTH_MANIFEST" <<'PY'
import json
import shlex
import sys
from pathlib import Path

relay = json.loads(Path(sys.argv[1]).read_text())
breadth = json.loads(Path(sys.argv[2]).read_text())
task_id = relay.get("task_id")
rows = [row for row in breadth.get("tasks", []) if row.get("task_id") == task_id]
if len(rows) != 1:
    raise SystemExit(f"task is not uniquely allowlisted in breadth manifest: {task_id}")
row = rows[0]
expected = {
    "SOURCE_COMMIT": breadth["source_commit"],
    "TASK_TREE_SHA256": row["tree_sha256"],
    "EXPECTED_DOCKERFILE_SHA256": row["dockerfile_sha256"],
    "EXPECTED_INSTRUCTION_SHA256": row["instruction_sha256"],
    "EXPECTED_TEST_SH_SHA256": row["test_sh_sha256"],
    "EXPECTED_TASK_ID": task_id,
    "EXPECTED_DEPENDENCY_FAMILY": row["dependency_family"],
    "EXPECTED_ARCHIVE_NAME": relay.get("archive_name", ""),
    "EXPECTED_ARCHIVE_SHA256": relay.get("archive_sha256", ""),
    "EXPECTED_ARCHIVE_BYTES": str(relay.get("archive_bytes", "")),
    "EXPECTED_PLATFORM": relay.get("platform", ""),
}
if relay.get("schema_version") != "termigen_frozen_dev_relay_manifest_v1":
    raise SystemExit("unexpected relay manifest schema")
if relay.get("source_commit") != expected["SOURCE_COMMIT"]:
    raise SystemExit("relay source commit disagrees with breadth manifest")
if relay.get("task_id") != task_id or relay.get("dependency_family") != expected["EXPECTED_DEPENDENCY_FAMILY"]:
    raise SystemExit("relay task identity/dependency family mismatch")
if relay.get("task_tree_sha256") != expected["TASK_TREE_SHA256"]:
    raise SystemExit("relay tree hash disagrees with breadth manifest")
if relay.get("dockerfile_sha256") != expected["EXPECTED_DOCKERFILE_SHA256"]:
    raise SystemExit("relay Dockerfile hash disagrees with breadth manifest")
if relay.get("instruction_sha256") != expected["EXPECTED_INSTRUCTION_SHA256"]:
    raise SystemExit("relay instruction hash disagrees with breadth manifest")
if relay.get("test_sh_sha256") != expected["EXPECTED_TEST_SH_SHA256"]:
    raise SystemExit("relay test hash disagrees with breadth manifest")
if relay.get("platform") != "linux/amd64":
    raise SystemExit("relay platform is not linux/amd64")
for key, value in expected.items():
    print(f"{key}={shlex.quote(str(value))}")
PY
)"

[[ "$(basename "$ARCHIVE")" == "$EXPECTED_ARCHIVE_NAME" ]] || { echo "archive filename mismatch" >&2; exit 3; }
observed_archive_sha256=$(sha256 "$ARCHIVE")
observed_archive_bytes=$(file_bytes "$ARCHIVE")
[[ "$observed_archive_sha256" == "$EXPECTED_ARCHIVE_SHA256" ]] || {
  echo "archive SHA256 mismatch: $observed_archive_sha256" >&2
  exit 3
}
[[ "$observed_archive_bytes" == "$EXPECTED_ARCHIVE_BYTES" ]] || {
  echo "archive byte mismatch: $observed_archive_bytes" >&2
  exit 3
}
[[ "$(git -C "$SOURCE_ROOT" rev-parse HEAD)" == "$SOURCE_COMMIT" ]] || {
  echo "source commit mismatch" >&2
  exit 3
}

TASK_ROOT="$SOURCE_ROOT/environments_harbor/$EXPECTED_TASK_ID"
DOCKERFILE="$TASK_ROOT/environment/Dockerfile"
INSTRUCTION="$TASK_ROOT/instruction.md"
TEST_SH="$TASK_ROOT/tests/test.sh"
[[ -f "$DOCKERFILE" && -f "$INSTRUCTION" && -f "$TEST_SH" ]] || {
  echo "frozen task contract is incomplete: $TASK_ROOT" >&2
  exit 3
}
observed_tree=$(python3 - "$TASK_ROOT" <<'PY'
import hashlib
import sys
from pathlib import Path
root = Path(sys.argv[1])
digest = hashlib.sha256()
for path in sorted(p for p in root.rglob("*") if p.is_file()):
    relative = path.relative_to(root).as_posix().encode()
    digest.update(len(relative).to_bytes(8, "big"))
    digest.update(relative)
    digest.update(path.stat().st_size.to_bytes(8, "big"))
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
print(digest.hexdigest())
PY
)
[[ "$observed_tree" == "$TASK_TREE_SHA256" ]] || { echo "task tree hash mismatch" >&2; exit 3; }
[[ "$(sha256 "$DOCKERFILE")" == "$EXPECTED_DOCKERFILE_SHA256" ]] || { echo "Dockerfile hash mismatch" >&2; exit 3; }
[[ "$(sha256 "$INSTRUCTION")" == "$EXPECTED_INSTRUCTION_SHA256" ]] || { echo "instruction hash mismatch" >&2; exit 3; }
[[ "$(sha256 "$TEST_SH")" == "$EXPECTED_TEST_SH_SHA256" ]] || { echo "test.sh hash mismatch" >&2; exit 3; }

mkdir -p "$IMPORT_DIR" "$LOG_DIR" "$RESULT_DIR" "$PROJECT_ROOT/breadth_tmp" "$PROJECT_ROOT/breadth_cache"
SHORT_COMMIT=${SOURCE_COMMIT:0:7}
SIF="$IMPORT_DIR/termigen_${EXPECTED_TASK_ID}_${SHORT_COMMIT}_linux_amd64.sif"
IMPORT_LOG="$LOG_DIR/termigen_${EXPECTED_TASK_ID}_${SHORT_COMMIT}_sif_import.log"
RESULT="$RESULT_DIR/termigen_${EXPECTED_TASK_ID}_${SHORT_COMMIT}_import.json"
[[ ! -e "$SIF" && ! -e "$RESULT" ]] || { echo "refusing to overwrite existing import artifact" >&2; exit 5; }

free_before=$(df --output=avail -B1 /mnt/data | tail -n 1 | tr -d ' ')
set +e
APPTAINER_CACHEDIR="$PROJECT_ROOT/breadth_cache" \
APPTAINER_TMPDIR="$PROJECT_ROOT/breadth_tmp" \
  "$APPTAINER" build --ignore-subuid --fakeroot --disable-cache "$SIF" "docker-archive:$ARCHIVE" 2>&1 | tee "$IMPORT_LOG"
import_rc=${PIPESTATUS[0]}
set -e
free_after=$(df --output=avail -B1 /mnt/data | tail -n 1 | tr -d ' ')

status="OFFLINE_SIF_IMPORT_BLOCKED"
if [[ "$import_rc" -eq 0 && -f "$SIF" ]]; then
  status="OFFLINE_SIF_IMPORT_PASS"
fi
sif_bytes=0
sif_sha256=""
if [[ -f "$SIF" ]]; then
  sif_bytes=$(file_bytes "$SIF")
  sif_sha256=$(sha256 "$SIF")
fi
log_sha256=$(sha256 "$IMPORT_LOG")
python3 - "$RESULT" "$status" "$EXPECTED_TASK_ID" "$EXPECTED_DEPENDENCY_FAMILY" "$SOURCE_COMMIT" "$EXPECTED_ARCHIVE_NAME" "$observed_archive_bytes" "$observed_archive_sha256" "$SIF" "$sif_bytes" "$sif_sha256" "$IMPORT_LOG" "$log_sha256" "$free_before" "$free_after" "$import_rc" <<'PY'
import json
import sys
from pathlib import Path
(
    result, status, task_id, dependency_family, source_commit, archive_name,
    archive_bytes, archive_sha256, sif, sif_bytes, sif_sha256, import_log,
    import_log_sha256, free_before, free_after, import_rc,
) = sys.argv[1:]
Path(result).write_text(json.dumps({
    "schema_version": "termigen_frozen_dev_import_result_v1",
    "status": status,
    "task_id": task_id,
    "dependency_family": dependency_family,
    "source_commit": source_commit,
    "archive_name": archive_name,
    "archive_bytes": int(archive_bytes),
    "archive_sha256": archive_sha256,
    "sif_path": sif,
    "sif_bytes": int(sif_bytes),
    "sif_sha256": sif_sha256,
    "import_log": import_log,
    "import_log_sha256": import_log_sha256,
    "import_returncode": int(import_rc),
    "server_network_used": False,
    "free_before_bytes": int(free_before),
    "free_after_bytes": int(free_after),
}, indent=2, sort_keys=True) + "\n")
PY
cat "$RESULT"
[[ "$status" == "OFFLINE_SIF_IMPORT_PASS" ]]
