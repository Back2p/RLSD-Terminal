# Formal v2.1 Index-32 Host-Network Integrity Blocker

Status: `BLOCKED_HOST_PYPI_INTEGRITY`

The revised completeness-first host gate passed: the exact official
`nvidia_nvjitlink-13.4.92` artifact completed three sequential downloads with
the official byte count `42,452,378` and the official SHA256
`e0391f24ed94ec879b84e3da4d4ec320c879aff681f2c7a638462f7199284323`.

The non-candidate Docker host-network probe also passed against official PyPI.
An unchanged index-32 Dockerfile build was then attempted with the generic
`--network=host` recovery mode. The first attempt ended without an image or
archive and without a structural outcome, so it was treated as an execution
interruption rather than a task failure. The final allowed attempt reached the
complete `42.5/42.5 MB` `nvidia_nvjitlink` transfer, after which pip reported:

```text
Expected sha256 fecffb58f51fd643d213acd68da21cc3fc19bea05a3bc64b4ee55128f47a4963
Got        b267f4b13c2cb0b804e538059302aab39259642fde8b48cf51ee070a0182e613
```

This is a fail-closed artifact-integrity event. No wheel was injected, no
Dockerfile or dependency request was changed, and no checksum was bypassed.
The machine-readable evidence is in
`docs/evidence/formal_v21/formal_v21_index32_host_pypi_integrity_blocker.json`.

Consequences:

- index 32 remains `UNRESOLVED_INFRA_INTERRUPTED`, not a structural task failure;
- ordered index 33 and later remain untouched;
- ranks 1–18 / ordered indices 14–31 remain valid;
- no non-DEV model call, reward screening, training, or evaluation occurred;
- no SIF, checkpoint, scientific asset, or prior experiment asset was deleted;
- the temporary host-network probe image and diagnostic host wheel copies were
  deleted;
- no further Docker build attempt is authorized under the current task.

The discrepancy is between the complete wheel observed inside the unchanged
Docker build and the official host-side artifact hash. Resolving it requires a
separate Supervisor decision; this task does not permit mirrors, wheelhouse
injection, Dockerfile edits, dependency changes, or checksum bypasses.
