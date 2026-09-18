# Formal v2.1 Index-32 Artifact Attribution Diagnosis

Status: `DIAG_DOCKER_ARTIFACT_ATTRIBUTED_HOST_LARGE_ARTIFACT_PASS`

This diagnosis supersedes the earlier `docs/67_FORMAL_V21_HOST_PYPI_INTEGRITY_BLOCKED.md`
artifact attribution. No candidate build was run during this task.

## Finding

The retained Docker build log has 194 lines. The hash error says `unknown package`
and reports:

```text
Expected sha256 fecffb58f51fd643d213acd68da21cc3fc19bea05a3bc64b4ee55128f47a4963
Got        b267f4b13c2cb0b804e538059302aab39259642fde8b48cf51ee070a0182e613
```

The last progress line before the error names the 42.45 MB `nvidia_nvjitlink`
wheel, but the error does not bind its hash to that filename. Official PyPI
metadata maps `fecff...` to the 554,620,488-byte
`torch-2.14.0-cp312-cp312-manylinux_2_28_x86_64.whl`. The official metadata
maps `e039...` to the 42,452,378-byte `nvidia_nvjitlink` wheel. The observed
`b267...` hash is not present in the checked metadata for either release.

Therefore the previous report's direct attribution of the mismatch to the
nvidia wheel was not justified. The evidence supports hash-level attribution to
the torch artifact, while the original pip log does not provide a filename-level
binding for the error.

## Host large-artifact check

The exact official torch wheel was downloaded once on the macOS host. It
completed with `554,620,488` bytes and SHA256
`fecffb58f51fd643d213acd68da21cc3fc19bea05a3bc64b4ee55128f47a4963` in 59.167
seconds. The diagnostic copy was deleted after hashing.

## Proxy comparison

- Host proxy environment variables: none present.
- macOS effective HTTP/HTTPS/SOCKS proxy: disabled.
- Docker Desktop reports HTTP and HTTPS proxy `http.docker.internal:3128`.
- No proxy settings were changed.

This leaves a Docker-side proxy/network/cache path difference as a plausible
engineering explanation, but this task does not test or modify that path.

## Scope and stop state

- index 32 remains unresolved infrastructure; it is not a structural task
  failure;
- index 33 and later were not touched;
- no Docker build, wheel injection, Dockerfile/dependency change, model call,
  training, or evaluation occurred in this diagnosis;
- all target-model, optimizer, and evaluation counters remain zero.

The machine-readable evidence is in
`docs/evidence/formal_v21/formal_v21_index32_artifact_attribution.json`.
