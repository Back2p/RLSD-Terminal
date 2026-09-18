# Formal v2.1 Host PyPI Transport Diagnosis

Status: `BLOCKED_HOST_PYPI_TRANSPORT`

The external SSD was unavailable, so the append-only engineering amendment in the
current task allowed the bounded diagnostic files to use
`/tmp/formal_v21_local_work/network_diag/`. The diagnostic wheel was retained one at a
time and deleted after every attempt. No diagnostic file was injected into Docker.

The exact official `nvidia_nvjitlink-13.4.92` wheel URL used by the failed index-32
build was downloaded three times directly from the macOS host. All three attempts
timed out before receiving the official 42,452,378 bytes, and none produced the
official SHA256. The complete machine-readable record is in
`docs/evidence/formal_v21/formal_v21_index32_host_pypi_transport_diagnosis.json`.

Consequences:

- host-side official PyPI transport did not pass the required 3/3 gate;
- Docker `--network=host` was not tested;
- index 32 remains `UNRESOLVED_INFRA_INTERRUPTED`, not a structural task failure;
- ordered index 33 and later remain untouched;
- ranks 1–18 / ordered indices 14–31 remain valid;
- no non-DEV model call, reward screening, training, or evaluation occurred;
- no Dockerfile, dependency, TLS, checksum, or source change was made;
- no checkpoint, SIF, image, or scientific asset was deleted.

This is a transport blocker, not evidence about the candidate's task validity.
