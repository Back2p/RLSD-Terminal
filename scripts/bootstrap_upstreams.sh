#!/usr/bin/env bash
set -euo pipefail

# This script is intentionally server-oriented. It prepares exact source
# checkouts and applies only the small project patch; it does not install CUDA,
# vLLM, Ray, or model weights on a workstation.

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UPSTREAM_ROOT="${UPSTREAM_ROOT:-${PROJECT_ROOT}/../tmp}"
ENDLESS_ROOT="${UPSTREAM_ROOT}/endless-terminals-upstream"
SKYRL_ROOT="${UPSTREAM_ROOT}/skyrl-upstream"
RLSD_ROOT="${UPSTREAM_ROOT}/rlsd-upstream"

ENDLESS_REPO="https://github.com/kanishkg/endless-terminals.git"
ENDLESS_COMMIT="99f4c74b75faacf21e53d3dc01df170902e924cb"
SKYRL_REPO="https://github.com/NovaSky-AI/SkyRL.git"
SKYRL_COMMIT="fc591709e31e215c0147db748cb03208bb1c9e8b"
RLSD_REPO="https://github.com/iie-ycx/RLSD.git"
RLSD_COMMIT="aca313b978de4fb3a509ddf1831bf61fe597a2eb"

checkout_exact() {
  local repo="$1" dest="$2" commit="$3"
  mkdir -p "$(dirname "$dest")"
  if [[ ! -d "$dest/.git" ]]; then
    git clone "$repo" "$dest"
  fi
  if [[ -n "$(git -C "$dest" status --porcelain)" ]]; then
    echo "Refusing to change dirty checkout: $dest" >&2
    exit 2
  fi
  git -C "$dest" fetch --tags origin
  git -C "$dest" checkout --detach "$commit"
  test "$(git -C "$dest" rev-parse HEAD)" = "$commit"
}

checkout_exact "$ENDLESS_REPO" "$ENDLESS_ROOT" "$ENDLESS_COMMIT"
checkout_exact "$SKYRL_REPO" "$SKYRL_ROOT" "$SKYRL_COMMIT"
checkout_exact "$RLSD_REPO" "$RLSD_ROOT" "$RLSD_COMMIT"

patch_file="$PROJECT_ROOT/patches/skyrl_fc591709_terminal_rlsd.patch"
if git -C "$SKYRL_ROOT" apply --unidiff-zero --check "$patch_file"; then
  git -C "$SKYRL_ROOT" apply --unidiff-zero "$patch_file"
elif git -C "$SKYRL_ROOT" apply --unidiff-zero --reverse --check "$patch_file"; then
  echo "SkyRL Terminal-RLSD patch already applied"
else
  echo "SkyRL patch does not apply cleanly to $SKYRL_COMMIT" >&2
  exit 3
fi

echo "Pinned Endless: $(git -C "$ENDLESS_ROOT" rev-parse HEAD)"
echo "Pinned SkyRL: $(git -C "$SKYRL_ROOT" rev-parse HEAD)"
echo "Pinned RLSD reference: $(git -C "$RLSD_ROOT" rev-parse HEAD)"
echo "SkyRL patch applied; export PYTHONPATH=$PROJECT_ROOT/src:$SKYRL_ROOT/skyrl-train:$SKYRL_ROOT/skyrl-gym:$ENDLESS_ROOT before launching."
