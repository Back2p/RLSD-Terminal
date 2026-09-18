#!/usr/bin/env bash
set -euo pipefail

# Build one already-frozen DEV task on a networked local machine. The
# allowlist and all expected source identities come from the breadth manifest;
# this script never runs on the lab server.

SOURCE_ROOT=${1:-${TERMIGEN_SOURCE_ROOT:-}}
TASK_ID=${2:-${TERMIGEN_TASK_ID:-}}
OUTPUT_DIR=${3:-${TERMIGEN_RELAY_OUTPUT_DIR:-./breadth_relay}}
MANIFEST_PATH=${4:-${TERMIGEN_BREADTH_MANIFEST:-docs/evidence/formal_v21/termigen_runtime_breadth_manifest.json}}
PLATFORM=linux/amd64
BUILDER=${TERMIGEN_BUILDER:-desktop-linux}

if [[ -z "$SOURCE_ROOT" || -z "$TASK_ID" || ! -d "$SOURCE_ROOT/.git" ]]; then
  echo "usage: $0 /path/to/termigen-terminal-bench-env TASK_ID output-dir [breadth-manifest]" >&2
  exit 2
fi
[[ -f "$MANIFEST_PATH" ]] || { echo "breadth manifest missing: $MANIFEST_PATH" >&2; exit 2; }
command -v docker >/dev/null 2>&1 || { echo "docker is required on the local build machine" >&2; exit 2; }

eval "$(python3 - "$MANIFEST_PATH" "$TASK_ID" <<'PY'
import json
import shlex
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text())
task_id = sys.argv[2]
rows = [row for row in manifest.get("tasks", []) if row.get("task_id") == task_id]
if len(rows) != 1:
    raise SystemExit(f"task is not uniquely allowlisted in breadth manifest: {task_id}")
row = rows[0]
if not manifest.get("selected_without_target_model_or_runtime_outcome"):
    raise SystemExit("breadth manifest is not marked pre-outcome")
if not manifest.get("permanent_exclusion_from_future_confirmatory_pool"):
    raise SystemExit("breadth manifest is not marked permanently excluded")
values = {
    "SOURCE_COMMIT": manifest["source_commit"],
    "TASK_TREE_SHA256": row["tree_sha256"],
    "EXPECTED_DOCKERFILE_SHA256": row["dockerfile_sha256"],
    "EXPECTED_INSTRUCTION_SHA256": row["instruction_sha256"],
    "EXPECTED_TEST_SH_SHA256": row["test_sh_sha256"],
    "DEPENDENCY_FAMILY": row["dependency_family"],
}
for key, value in values.items():
    print(f"{key}={shlex.quote(str(value))}")
PY
)"

sha256() { shasum -a 256 "$1" | awk '{print $1}'; }

observed_commit=$(git -C "$SOURCE_ROOT" rev-parse HEAD)
[[ "$observed_commit" == "$SOURCE_COMMIT" ]] || {
  echo "source commit mismatch: $observed_commit" >&2
  exit 3
}

TASK_ROOT="$SOURCE_ROOT/environments_harbor/$TASK_ID"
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
[[ "$observed_tree" == "$TASK_TREE_SHA256" ]] || { echo "task tree hash mismatch: $observed_tree" >&2; exit 3; }
[[ "$(sha256 "$DOCKERFILE")" == "$EXPECTED_DOCKERFILE_SHA256" ]] || { echo "Dockerfile hash mismatch" >&2; exit 3; }
[[ "$(sha256 "$INSTRUCTION")" == "$EXPECTED_INSTRUCTION_SHA256" ]] || { echo "instruction hash mismatch" >&2; exit 3; }
[[ "$(sha256 "$TEST_SH")" == "$EXPECTED_TEST_SH_SHA256" ]] || { echo "test.sh hash mismatch" >&2; exit 3; }

builder_info=$(docker buildx inspect --builder "$BUILDER" --bootstrap 2>&1) || {
  echo "$builder_info" >&2
  echo "selected Docker builder inspection failed: $BUILDER" >&2
  exit 4
}
[[ "$builder_info" == *linux/amd64* ]] || {
  echo "selected Docker builder does not advertise linux/amd64" >&2
  exit 4
}

mkdir -p "$OUTPUT_DIR"
SHORT_COMMIT=${SOURCE_COMMIT:0:7}
TAG_TASK_ID=$(printf '%s' "$TASK_ID" | tr '[:upper:]' '[:lower:]')
TAG="termigen/${TAG_TASK_ID}:${SHORT_COMMIT}-linux-amd64"
ARCHIVE_NAME="termigen_${TASK_ID}_${SHORT_COMMIT}_linux_amd64.tar"
ARCHIVE="$OUTPUT_DIR/$ARCHIVE_NAME"
MANIFEST="$OUTPUT_DIR/${ARCHIVE_NAME%.tar}.manifest.json"
[[ ! -e "$ARCHIVE" && ! -e "$MANIFEST" ]] || { echo "refusing to overwrite existing relay artifact" >&2; exit 5; }

docker buildx build   --builder "$BUILDER"   --platform "$PLATFORM"   --load   --tag "$TAG"   --file "$DOCKERFILE"   "$TASK_ROOT/environment"

image_meta=$(docker image inspect "$TAG" --format '{{.Id}}|{{.Os}}|{{.Architecture}}|{{json .RepoDigests}}')
IFS='|' read -r image_id image_os image_arch repo_digests <<< "$image_meta"
[[ "$image_os" == "linux" && "$image_arch" == "amd64" ]] || {
  echo "image platform mismatch: $image_os/$image_arch" >&2
  exit 6
}

docker image save --output "$ARCHIVE" "$TAG"
archive_bytes=$(stat -f '%z' "$ARCHIVE" 2>/dev/null || stat -c '%s' "$ARCHIVE")
archive_sha256=$(sha256 "$ARCHIVE")

python3 - "$MANIFEST" "$SOURCE_COMMIT" "$TASK_ID" "$DEPENDENCY_FAMILY" "$TASK_TREE_SHA256" "$EXPECTED_DOCKERFILE_SHA256" "$EXPECTED_INSTRUCTION_SHA256" "$EXPECTED_TEST_SH_SHA256" "$PLATFORM" "$ARCHIVE_NAME" "$archive_bytes" "$archive_sha256" "$image_id" "$repo_digests" "$image_os" "$image_arch" <<'PY'
import json
import sys
from pathlib import Path

(
    manifest_path, source_commit, task_id, dependency_family, task_tree_sha256,
    dockerfile_sha256, instruction_sha256, test_sh_sha256, platform,
    archive_name, archive_bytes, archive_sha256, image_id, repo_digests,
    image_os, image_arch,
) = sys.argv[1:]
Path(manifest_path).write_text(json.dumps({
    "schema_version": "termigen_frozen_dev_relay_manifest_v1",
    "status": "LOCAL_ARCHIVE_BUILT",
    "source_commit": source_commit,
    "task_id": task_id,
    "dependency_family": dependency_family,
    "task_tree_sha256": task_tree_sha256,
    "dockerfile_sha256": dockerfile_sha256,
    "instruction_sha256": instruction_sha256,
    "test_sh_sha256": test_sh_sha256,
    "platform": platform,
    "archive_name": archive_name,
    "archive_bytes": int(archive_bytes),
    "archive_sha256": archive_sha256,
    "image_id": image_id,
    "repo_digests_raw": repo_digests,
    "image_os": image_os,
    "image_architecture": image_arch,
    "server_network_required_for_import": False,
}, indent=2, sort_keys=True) + "\n")
PY
manifest_sha256=$(sha256 "$MANIFEST")
echo "task=$TASK_ID"
echo "dependency_family=$DEPENDENCY_FAMILY"
echo "tag=$TAG"
echo "archive=$ARCHIVE"
echo "manifest=$MANIFEST"
echo "archive_bytes=$archive_bytes"
echo "archive_sha256=$archive_sha256"
echo "manifest_sha256=$manifest_sha256"
