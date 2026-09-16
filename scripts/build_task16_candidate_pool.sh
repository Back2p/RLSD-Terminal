#!/usr/bin/env bash
set -u

ROOT="${1:?candidate root required}"
BASE="${2:?ubuntu sif required}"
HELPER="${3:?apptainer helper root required}"
CACHE="${4:?cache dir required}"
TMP="${5:?tmp dir required}"
SELECTED="${6:-}"
PARALLEL="${TASK16_BUILD_PARALLEL:-1}"

mkdir -p "$CACHE" "$TMP"
build_one() {
    task_dir="$1"
    [ -d "$task_dir" ] || return 0
    if [ -n "$SELECTED" ] && ! printf '%s\n' " $SELECTED " | grep -Fq " $(basename "$task_dir") "; then
        return 0
    fi
    if python3 - "$task_dir/container.def" "$task_dir/container.def.fixed" <<'PY'
from pathlib import Path
import sys

source, target = map(Path, sys.argv[1:])
lines = source.read_text(encoding="utf-8").splitlines(keepends=True)
start = next((i for i, line in enumerate(lines) if line.startswith("Bootstrap:")), None)
if start is None:
    post = next((i for i, line in enumerate(lines) if line.strip() == "%post"), None)
    if post is None:
        raise SystemExit(2)
    lines = ["Bootstrap: localimage\n", "From: ./ubuntu_22.04.sif\n", "\n"] + lines[post:]
    start = 0

def looks_like_shell_command(text: str) -> bool:
    return text.startswith((
        "mkdir ", "touch ", "echo ", "cat ", "chmod ", "chown ", "find ",
        "tar ", "ln ", "cp ", "mv ", "ssh-keygen ", "openssl ", "python3 ", "python ",
        "getent ", "groupadd ", "useradd ", "export ", "printf ", "date ",
    ))

out = []
skip_test = False
skip_package_continuation = False
in_post = False
user_bootstrap_added = False
for line in lines[start:]:
    stripped = line.strip()
    if stripped == "%test":
        skip_test = True
        continue
    if skip_test and stripped.startswith("%"):
        skip_test = False
    if skip_test:
        continue

    if stripped == "%post":
        in_post = True
        out.append(line)
        out.extend([
            "getent group user >/dev/null 2>&1 || groupadd --system user\n",
            "getent passwd user >/dev/null 2>&1 || useradd --system --create-home --gid user user\n",
        ])
        user_bootstrap_added = True
        continue
    if stripped.startswith("%"):
        in_post = False

    if in_post:
        if stripped.startswith(("apt-get ", "apt ", "pip3 install", "python3 -m pip")):
            skip_package_continuation = line.rstrip().endswith("\\")
            continue
        if skip_package_continuation:
            if looks_like_shell_command(stripped):
                skip_package_continuation = False
            else:
                skip_package_continuation = line.rstrip().endswith("\\")
                continue
    out.append(line)

if not user_bootstrap_added:
    raise SystemExit(3)
target.write_text("".join(out), encoding="utf-8")
PY
    then
        mv "$task_dir/container.def.fixed" "$task_dir/container.def"
    else
        echo "BUILD_FAIL $(basename "$task_dir") invalid definition" >&2
        return 0
    fi
    cp "$BASE" "$task_dir/ubuntu_22.04.sif"
    task_tmp="$TMP/$(basename "$task_dir")"
    mkdir -p "$task_tmp"
    if (
        cd "$task_dir" || exit 1
        env PATH="$HELPER/bin:$HELPER/utils/bin:$HELPER/utils/sbin:$PATH" \
            LD_LIBRARY_PATH="$HELPER/utils/lib" \
            APPTAINER_CACHEDIR="$CACHE" \
            APPTAINER_TMPDIR="$task_tmp" \
            apptainer build --ignore-subuid --fakeroot --userns --notest --force container.sif container.def
    ) >"$task_dir/build.log" 2>&1; then
        echo "BUILD_PASS $(basename "$task_dir")"
    else
        echo "BUILD_FAIL $(basename "$task_dir")"
        tail -20 "$task_dir/build.log"
    fi
}

active=0
for task_dir in "$ROOT"/task_*; do
    build_one "$task_dir" &
    active=$((active + 1))
    if [ "$active" -ge "$PARALLEL" ]; then
        wait -n || true
        active=$((active - 1))
    fi
done
wait
