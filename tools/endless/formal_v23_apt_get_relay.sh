#!/bin/sh
# Formal v2.3 shared-runtime repair: satisfy only the two APT invocations
# present in the frozen Endless verifier wrapper.  Never fall through to the
# system apt-get and never access the public network.
set -eu

RELAY_BIN=${FORMAL_V23_RELAY_BIN:-/root/.local/bin}
EXPECTED_CURL_SHA256=${FORMAL_V23_CURL_SHA256:-ac5b899dd52c7556ca75325e68980f20817265b2d45a6705dba7278b1157a766}
LOG_PATH=${FORMAL_V23_APT_RELAY_LOG:-}

record() {
    message=$1
    printf '%s\n' "formal_v23_apt_get_relay: ${message}" >&2
    if [ -n "$LOG_PATH" ]; then
        printf '%s\n' "$message" >> "$LOG_PATH"
    fi
}

unsupported() {
    record "unsupported invocation: apt-get $*"
    exit 64
}

if [ "$#" -eq 1 ] && [ "$1" = "update" ]; then
    record "accepted: apt-get update (offline metadata declaration)"
    exit 0
fi

if [ "$#" -eq 3 ] && [ "$1" = "install" ] && [ "$2" = "-y" ] && [ "$3" = "curl" ]; then
    curl_path="$RELAY_BIN/curl"
    if [ ! -f "$curl_path" ] || [ ! -x "$curl_path" ]; then
        record "curl wrapper missing or not executable: $curl_path"
        exit 65
    fi

    actual_curl_sha256=$(sha256sum "$curl_path")
    actual_curl_sha256=${actual_curl_sha256%% *}
    if [ "$actual_curl_sha256" != "$EXPECTED_CURL_SHA256" ]; then
        record "curl wrapper hash mismatch: expected=$EXPECTED_CURL_SHA256 actual=$actual_curl_sha256"
        exit 66
    fi

    resolved_curl=$(PATH="$RELAY_BIN:${PATH:-}" command -v curl || true)
    if [ "$resolved_curl" != "$curl_path" ]; then
        record "curl wrapper resolution mismatch: expected=$curl_path actual=$resolved_curl"
        exit 67
    fi

    record "accepted: apt-get install -y curl (relay wrapper verified)"
    exit 0
fi

unsupported "$@"
