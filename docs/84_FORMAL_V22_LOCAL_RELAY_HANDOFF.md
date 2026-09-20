# Formal v2.2 Local Artifact Relay and Storage Handoff

**Status:** PROPOSED — supervisor review required  
**Date:** 2026-09-20  
**Scope:** infrastructure artifact transfer only; no model inference, training, evaluation, or task-pool change

## 0. Historical parent and relationship

This handoff supplements, but does not amend or overwrite, the historical readiness evidence sealed at commit [`ee1805d`](https://github.com/Back2p/RLSD-Terminal/commit/ee1805ddedeb794e38680d75206d54cc6ee6b8c4):

- `docs/84_FORMAL_V22_ENDLESS_ENVIRONMENT_READINESS_RESULT.md`;
- `docs/evidence/formal_v22/endless_environment_readiness_manifest.json`;
- `docs/evidence/formal_v22/endless_readiness_runtime_incident.md`.

That commit remains the authoritative record of `PARTIAL_READINESS`: the fresh canary passed its runtime checks, while the official `astral.sh/uv` download still timed out on the server. This document proposes a subsequent, append-only infrastructure recovery path; it does not relabel the historical timeout as a task failure or claim that the relay has already passed.

## 1. Decision under review

When the shared server cannot reliably download an official dependency or environment artifact, the project may use the Mac as a temporary relay:

```text
official source
    ↓
local Mac temporary staging
    ├── optional Quark Drive backup
    ↓
server YWJ project directory
    ↓
server-side SHA256/size/platform verification
    ↓
use or convert to the required server artifact
    ↓
delete only the local temporary copy after both remote gates pass
```

The Mac is a transit location, not the long-term source of truth. Large local files must not accumulate.

This proposal does **not** authorize an upload or deletion in this review step.

## 2. Why this is needed

The official `tests/test.sh` path currently encounters a server-side timeout while retrieving the `astral.sh/uv` dependency. This is an infrastructure transport problem until the exact artifact can be downloaded completely and verified.

The proposed relay is acceptable only when it preserves the exact upstream artifact. It must not become a way to silently change the task, dependency version, platform, verifier, or experiment protocol.

## 3. Non-negotiable invariants

The relay must preserve:

- exact upstream URL and release/version;
- exact Linux server platform, normally `linux/amd64` / `x86_64`;
- exact bytes and SHA256;
- original Dockerfile, `tests/test.sh`, task identity, verifier, and dependency declarations;
- TLS verification and official source provenance;
- all project writes under the user's `YWJ` directory tree;
- no sudo, system configuration changes, or impact on other users.

The Mac `uv` executable must not be copied to the Linux server merely because both machines use the same project. The relay must acquire the Linux artifact explicitly.

## 4. Two independent remote copies

The proposed workflow has two destinations with different purposes:

### Server copy — execution source

The artifact is uploaded to a project-owned path under `/mnt/data/ywj/`. The server must verify:

- received byte count equals the local manifest;
- SHA256 equals the local manifest;
- platform and file type are correct;
- the artifact can be used by the intended build/verifier path;
- any resulting SIF/image has its own recorded hash.

### Quark Drive copy — backup source

The same local artifact may be uploaded to a user-controlled Quark Drive folder as an additional backup. The backup upload must be complete and its remote size/name or available integrity evidence recorded.

Quark Drive is not a substitute for server-side verification and is not the scientific execution source. If the backup service exposes only size but not a content hash, the manifest must say `BACKUP_SIZE_VERIFIED_ONLY`; it must not claim end-to-end hash verification.

## 5. Local deletion gate

The local temporary artifact may be deleted only after all applicable conditions are true:

1. local source download completed, with URL, version, bytes, and SHA256 recorded;
2. server upload completed and server bytes/SHA256 match exactly;
3. server-side import/build/runtime smoke has passed, if the artifact is needed for that stage;
4. Quark Drive backup completed and its available remote evidence is recorded;
5. compact manifest/evidence has been committed to GitHub;
6. no local process is still reading the file or Docker image;
7. deletion targets are explicit files or candidate-specific images only.

If any gate fails, preserve the local source and report the failure. Do not use broad cleanup commands such as `docker system prune -a`.

## 6. Recommended transfer procedure

### Phase A — resolve and download locally

Before downloading, identify the exact artifact from the failing log or frozen task source. Do not infer a latest version.

Record:

```text
artifact_id
source_url
upstream_version_or_commit
target_platform
expected_bytes
expected_sha256
local_path
download_timestamp
```

Download to a temporary directory on the Mac or the external working disk. Keep only the currently processed candidate locally.

### Phase B — local integrity check

Complete the file before hashing it. A partial download must be recorded as incomplete, not hashed and treated as a mismatch.

The local manifest must include the actual byte count and SHA256. For an installer that downloads a platform-specific payload, record both the installer script and the final Linux payload when both are used.

### Phase C — backup and server relay

Upload the exact file to Quark Drive and to a project-owned server path. Transfers may use resumable mechanisms, but a resumed transfer must still be verified from the final complete file.

No file is deleted after a transfer command merely returns success.

### Phase D — server acceptance

On the server, re-check bytes and SHA256 before use. Keep the received artifact, manifest, and logs under the user's project tree. If a Docker archive is converted to SIF, record the source archive hash and resulting SIF hash separately.

### Phase E — cleanup

After the two remote gates and evidence commit pass, delete only:

- the explicit local temporary artifact;
- the candidate-specific local Docker image/tag;
- candidate-specific temporary build output.

Do not delete the GitHub evidence, server SIF, canonical task source, or unrelated Docker assets.

## 7. Applying the plan to `astral.sh/uv`

The first diagnostic must determine whether the timeout occurs during image build or verifier runtime:

- **Build-time timeout:** stage the exact Linux artifact into an explicitly supported build/cache path. Do not silently edit the Dockerfile or replace the dependency source.
- **Runtime timeout:** use a project-owned user-space installation/cache path if the test harness supports it. `uv` documents `UV_CACHE_DIR` for selecting a cache directory and `UV_INSTALL_DIR` for selecting the installation directory. See the official [uv cache documentation](https://docs.astral.sh/uv/concepts/cache/) and [installer configuration](https://docs.astral.sh/uv/configuration/installer/).
- **Hard-coded network fetch:** pre-staging a binary alone is insufficient. The runner must either expose an explicit offline/cache input already supported by the task, or record an append-only infrastructure amendment that redirects only the artifact retrieval mechanism while preserving the exact bytes and version.

In all cases, the project must not:

- use a third-party mirror without separate approval;
- change the dependency version;
- inject an unrelated wheel or binary;
- disable TLS or ignore a checksum;
- treat an incomplete download as a valid artifact;
- resample a model trajectory because infrastructure failed.

## 8. Evidence to commit before execution

The compact evidence should contain:

- relay policy version and approval status;
- source URL/version/commit;
- target platform;
- local bytes/SHA256;
- server bytes/SHA256;
- Quark backup status and available remote evidence;
- build/import/runtime result;
- exact paths used on the server;
- local cleanup status;
- any infrastructure amendment identifier.

The evidence must explicitly distinguish:

```text
LOCAL_STAGED
QUARK_BACKUP_COMPLETE
SERVER_HASH_PASS
SERVER_RUNTIME_PASS
LOCAL_DELETED
```

These are separate states, not one combined “upload succeeded” flag.

## 9. Current state and requested review

Current state:

- no artifact upload performed under this handoff;
- no local artifact deleted under this handoff;
- no server global environment changed;
- no new model inference, training, critic, teacher, or evaluation started;
- Formal v2.2 task/data protocol remains unchanged;
- the `astral.sh/uv` timeout remains an infrastructure issue pending exact-artifact diagnosis.

Requested supervisor decisions:

1. approve or reject the local-relay + Quark-backup workflow;
2. approve the deletion gate for local temporary files;
3. decide whether a hard-coded `tests/test.sh` download requires an append-only infrastructure amendment;
4. after approval, authorize one canary artifact relay before any broader materialization.

## 10. Proposed outcome labels

Use one of these labels in the next evidence record:

- `LOCAL_RELAY_POLICY_ACCEPTED`
- `LOCAL_RELAY_CANARY_PASS`
- `BLOCKED_LOCAL_SOURCE_TRANSPORT`
- `BLOCKED_SERVER_HASH_MISMATCH`
- `BLOCKED_BACKUP_INCOMPLETE`
- `BLOCKED_RUNTIME_PATH_UNSUPPORTED`

Do not label the task or method as failed solely because the server could not fetch an unmodified official artifact.
