#!/usr/bin/env bash
set -euo pipefail

# Build exactly one already-consumed TermiGen DEV canary on a networked local
# machine. This script never runs on the lab server and never changes task
# semantics. The resulting Docker archive is the only artifact to relay.

SOURCE_ROOT=${1:-${TERMIGEN_SOURCE_ROOT:-}}
OUTPUT_DIR=${2:-${TERMIGEN_RELAY_OUTPUT_DIR:-./relay}}
TASK_ID=R_package_dependency_missing_medium
SOURCE_COMMIT=03bddac74ada2fa344df0e93b4a3ace2034294d1
TASK_TREE_SHA256=897131244ce48a76210f534dc5ed54bcab838e7cfb9bc645c638628bc4a7c1c6
EXPECTED_DOCKERFILE_SHA256=ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b
PLATFORM=linux/amd64
ARCHIVE_NAME="termigen_${TASK_ID}_03bddac_linux_amd64.tar"

if [[ -z "$SOURCE_ROOT" || ! -d "$SOURCE_ROOT/.git" ]]; then
  echo "usage: $0 /path/to/termigen-terminal-bench-env [output-dir]" >&2
  exit 2
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required on the local build machine" >&2
  exit 2
fi

observed_commit=$(git -C "$SOURCE_ROOT" rev-parse HEAD)
[[ "$observed_commit" == "$SOURCE_COMMIT" ]] || {
  echo "source commit mismatch: $observed_commit" >&2
  exit 3
}

TASK_ROOT="$SOURCE_ROOT/environments_harbor/$TASK_ID"
DOCKERFILE="$TASK_ROOT/environment/Dockerfile"
[[ -f "$DOCKERFILE" ]] || { echo "missing canary Dockerfile" >&2; exit 3; }
observed_dockerfile=$(shasum -a 256 "$DOCKERFILE" | awk '{print $1}')
[[ "$observed_dockerfile" == "$EXPECTED_DOCKERFILE_SHA256" ]] || {
  echo "Dockerfile hash mismatch: $observed_dockerfile" >&2
  exit 3
}

mkdir -p "$OUTPUT_DIR"
TAG_TASK_ID=$(printf '%s' "$TASK_ID" | tr '[:upper:]' '[:lower:]')
TAG="termigen/${TAG_TASK_ID}:03bddac-linux-amd64"
ARCHIVE="$OUTPUT_DIR/$ARCHIVE_NAME"
MANIFEST="$OUTPUT_DIR/${ARCHIVE_NAME%.tar}.manifest.json"

docker buildx build \
  --platform "$PLATFORM" \
  --load \
  --tag "$TAG" \
  --file "$DOCKERFILE" \
  "$TASK_ROOT/environment"

image_meta=$(docker image inspect "$TAG" --format '{{.Id}}|{{.Os}}|{{.Architecture}}|{{json .RepoDigests}}')
IFS='|' read -r image_id image_os image_arch repo_digests <<< "$image_meta"
[[ "$image_os" == "linux" && "$image_arch" == "amd64" ]] || {
  echo "image platform mismatch: $image_os/$image_arch" >&2
  exit 4
}

docker image save --output "$ARCHIVE" "$TAG"
archive_bytes=$(stat -f '%z' "$ARCHIVE" 2>/dev/null || stat -c '%s' "$ARCHIVE")
archive_sha256=$(shasum -a 256 "$ARCHIVE" | awk '{print $1}')

python3 - "$MANIFEST" "$SOURCE_COMMIT" "$TASK_ID" "$TASK_TREE_SHA256" "$EXPECTED_DOCKERFILE_SHA256" "$PLATFORM" "$ARCHIVE_NAME" "$archive_bytes" "$archive_sha256" "$image_id" "$repo_digests" "$image_os" "$image_arch" <<'PY'
import json
import sys
from pathlib import Path

(
    manifest_path,
    source_commit,
    task_id,
    task_tree_sha256,
    dockerfile_sha256,
    platform,
    archive_name,
    archive_bytes,
    archive_sha256,
    image_id,
    repo_digests,
    image_os,
    image_arch,
) = sys.argv[1:]
Path(manifest_path).write_text(json.dumps({
    "schema_version": "termigen_canary_relay_manifest",
    "status": "LOCAL_ARCHIVE_BUILT",
    "source_commit": source_commit,
    "task_id": task_id,
    "task_tree_sha256": task_tree_sha256,
    "dockerfile_sha256": dockerfile_sha256,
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

echo "archive=$ARCHIVE"
echo "manifest=$MANIFEST"
echo "archive_bytes=$archive_bytes"
echo "archive_sha256=$archive_sha256"
