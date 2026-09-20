#!/bin/sh
# Formal v2.2 runtime relay: satisfy the pinned Endless uv installer call
# without allowing the shared server to fetch astral.sh during qualification.
# The caller must use the project-owned uv/uvx binaries mounted beside this
# script. Any URL other than the exact frozen installer is rejected.
set -eu

url=""
for arg in "$@"; do
    case "$arg" in
        http://*|https://*) url="$arg" ;;
    esac
done

if [ "$url" != "https://astral.sh/uv/0.9.5/install.sh" ]; then
    echo "formal_v22_uv_relay_curl: unexpected URL: $url" >&2
    exit 2
fi

printf '%s\n' '#!/bin/sh' '# project-owned uv relay; binaries are already mounted' 'exit 0'
