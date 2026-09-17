# CURRENT TASK — Formal v2.1 TermiGen Offline Runtime Unblock Canary (NO TRAINING)

> Canonical Supervisor instruction for Codex. Run `git pull origin main`, read this file, and execute exactly as written. Do not broaden scope. **No target-model reward screening or training is authorized.**

## Context

Latest audit commit:
`5ad861b78ab0161aea15642ac79553eed2669bad`

Latest result:
`BLOCKED_TERMIGEN_RUNTIME`

Pinned TermiGen source:
- commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- server path: `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local/`
- source integrity: PASS
- actual Harbor task dirs: 3,566 (+ auxiliary `data/`)
- metadata-complete: 3,566
- shipped executable witnesses: 0
- untouched metadata-complete after prior DEV exclusion: 3,554

The scientific integration is interface-feasible and does **not** require changing Hindsight/RLSD credit formulas. The only current blocker is the lab-server user-space container/runtime path.

The first DEV canary failed for a uniform infrastructure reason:
- TermiGen Dockerfile base image pull from GHCR unavailable;
- local Ubuntu SIF fallback reached `apt-get` but package retrieval stalled;
- Docker daemon was detected but intentionally not used because its storage/state is system-global;
- `newuidmap` is unavailable;
- project-owned Apptainer 1.5.3 and root-mapped user namespace are available.

For the first DEV task, the pinned Dockerfile uses:
`FROM ghcr.io/laude-institute/t-bench/ubuntu-24-04:20250624`
and then performs apt/pip installs. Therefore relaying only the source repository is insufficient; a viable runtime must eliminate or bypass server-side registry/package-network dependence.

The previously frozen 12 DEV identities remain permanently DEV-only. Do not consume new confirmatory identities in this task.

---

## Goal

Find and validate **one uniform, project-owned, network-independent container path** for exactly one already-consumed DEV canary, without using target-model outcomes.

Preferred end state:

```text
prebuilt linux/amd64 OCI/Docker image archive
-> local relay to /mnt/data/ywj
-> SHA256 verification
-> Apptainer SIF conversion/import without registry/package downloads
-> writable disposable task instance
-> shell command works
-> TermiGen verifier command runs
-> teardown succeeds
```

This task is a runtime-engineering gate only. It does not decide the Formal-v2.1 protocol.

---

## Hard prohibitions

- NO Qwen3-8B rollout or reward screening;
- NO optimizer update/training/evaluation;
- NO new confirmatory task selection;
- NO Hindsight critic or RLSD teacher forward;
- NO task-specific semantic repair;
- NO use of system-global Docker daemon for builds/pulls/images;
- NO sudo/global package installation;
- NO touching other users' files/processes;
- NO deletion/modification of prior scientific assets;
- NO retry loops against GHCR/HF/GitHub that can stall shared resources.

Bounded lightweight connectivity probes are allowed only to determine whether a uniform package mirror route exists.

---

## Phase 0 — Preflight

1. Verify latest audit commit `5ad861b78ab0161aea15642ac79553eed2669bad`.
2. Read:
   - `docs/53_FORMAL_V21_TERMIGEN_SOURCE_AND_RUNTIME_AUDIT.md`
   - `docs/evidence/formal_v21/termigen_dev_runtime_results_v2.json`
   - `docs/evidence/formal_v21/termigen_dev_freeze.json`
3. Reuse only the already-consumed DEV canary:
   `R_package_dependency_missing_medium`.
4. Record `df -B1 /mnt/data` and current project-owned Apptainer identity.
5. Do not freeze or touch any new task identity.

---

## Phase 1 — Static runtime dependency decomposition

For the DEV canary, record the exact Dockerfile dependency chain:

- base image identity/tag;
- apt packages;
- pip packages;
- copied environment files;
- working directory/env vars;
- expected Harbor test bind/mount contract.

Classify every dependency as one of:
- `SOURCE_LOCAL`
- `BASE_IMAGE_REMOTE`
- `APT_REMOTE`
- `PIP_REMOTE`
- `RUNTIME_MOUNT`
- `NO_NETWORK_RUNTIME`

Create:
`docs/evidence/formal_v21/termigen_canary_dependency_manifest.json`

The purpose is to prove whether a fully prebuilt image archive can make server execution network-independent.

---

## Phase 2 — Bounded server-local options audit

Before requesting any new relay artifact, check only safe/project-owned options:

1. existing project-owned OCI/Docker archives, SIFs, or Apptainer cache entries that exactly or compatibly contain the required base/runtime;
2. existing project-owned package caches relevant to this canary;
3. whether Apptainer can import a local `docker-archive://` or `oci-archive://` image without network under the current root-mapped user namespace.

Do not recursively hash all `/mnt/data/ywj`; use bounded filename/metadata inspection in known project-owned cache/runtime locations.

Also perform at most one short, bounded connectivity probe per candidate mirror class if useful:
- Debian/Ubuntu package mirror;
- Python package mirror.

No long apt/pip install attempt is allowed in this phase.

Return one of:

### `SERVER_LOCAL_RUNTIME_PATH_AVAILABLE`
A completely project-owned path exists and can be tested immediately.

### `LOCAL_RELAY_REQUIRED`
Server cannot build independently; a prebuilt linux/amd64 image archive must be produced off-server and relayed.

### `BLOCKED_RUNTIME_PRIMITIVE`
Even importing/running a local image archive is not viable with current Apptainer/user namespace.

---

## Phase 3A — If server-local path exists

Use only the already-consumed DEV canary.

Build/import the environment without registry/package downloads, then validate:

1. image import/build succeeds;
2. fresh disposable instance starts;
3. writable task workspace is available using project-owned overlay/tmpfs/binds;
4. `sh`/`bash` command execution works;
5. frozen TermiGen `tests/test.sh` can be mounted/invoked;
6. pristine verifier executes to a real PASS/FAIL result;
7. teardown succeeds;
8. no server-global state was modified.

A pristine verifier FAIL is acceptable/expected for an unsolved task.

If this succeeds, status:
`RUNTIME_CANARY_PASS`.

Do not proceed to the remaining 11 DEV tasks in this task.

---

## Phase 3B — If local relay is required

Do **not** pretend server-side network will recover. Prepare an exact, reproducible relay specification for one fully built image.

Create:

- `tools/termigen/build_canary_relay_image.sh`
- `tools/termigen/verify_and_import_canary_relay.sh`
- `docs/evidence/formal_v21/termigen_canary_relay_spec.json`

The build script must be suitable for a local machine with Docker/BuildKit and working network access and must:

1. use the pinned TermiGen source commit/task Dockerfile;
2. build for `linux/amd64` explicitly;
3. build the complete canary image including all apt/pip dependencies;
4. export a single immutable Docker or OCI archive;
5. compute SHA256 + byte size;
6. emit a small manifest containing source commit, task ID, Dockerfile SHA256, platform, image/archive SHA256.

Do not use floating task source or edit task semantics.

Preferred archive naming:
`termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`

Expected relay destination:
`/mnt/data/ywj/formal_v21_runtime/relay/`

The server import script must:

1. verify exact SHA256 from the relay manifest;
2. import/convert the archive to project-owned SIF/rootfs without network;
3. never contact GHCR/apt/pip during import;
4. start a disposable writable instance;
5. mount the frozen tests as required;
6. execute a shell smoke and the pristine verifier;
7. teardown cleanly;
8. record logs and final image hash.

If the archive is not yet present on server, **do not fail the science gate**. Return:
`READY_FOR_LOCAL_IMAGE_RELAY`.

The task then waits for the user/local relay before server canary execution.

---

## Phase 4 — Runtime portability assessment

Regardless of Phase 3A/3B, inspect all 12 previously frozen DEV Dockerfiles statically and answer:

- how many share the same base-image family;
- how many require apt/pip/npm/R/etc. during build;
- whether the prebuilt-image relay approach is generic across these 12;
- expected archive/SIF storage order of magnitude;
- whether scaling to 12 DEV images is operationally reasonable under current ~538 GB free space.

Do not build the 11 remaining images yet.

This is engineering planning only.

---

## Phase 5 — Report

Create:
`docs/54_FORMAL_V21_TERMIGEN_RUNTIME_UNBLOCK_CANARY.md`

Also create/update:
- `docs/evidence/formal_v21/termigen_runtime_unblock_summary.json`
- dependency/relay artifacts from phases above.

Return exactly one:

### `RUNTIME_CANARY_PASS`
One already-consumed DEV task starts and its verifier runs through a fully project-owned, network-independent path.

### `READY_FOR_LOCAL_IMAGE_RELAY`
The safe path is a locally prebuilt linux/amd64 image archive; scripts/spec are frozen and server is waiting for the archive.

### `BLOCKED_RUNTIME_PRIMITIVE`
Even a local immutable image archive cannot be imported/executed safely with current user-space runtime.

### `BLOCKED_ENGINEERING_GATE`
Unexpected identity/storage/integrity issue.

No training or reward screening is authorized under any status.

---

## Storage/process safety

- Current free space is roughly 538 GB; measure fresh values.
- Emergency floor remains 60 GB.
- All new artifacts under `/mnt/data/ywj/formal_v21_runtime/`.
- No system-global Docker image/cache usage.
- No parallel environment builds.
- Stop on abnormal shared-storage degradation.
- Release all task-owned processes on completion.

---

## Git output

Commit/push only scripts, manifests, and reports. Do not commit OCI/Docker archives or SIFs.

Suggested commit:
`formal-v21: define offline TermiGen runtime relay canary`

Completion format:

```text
Formal v2.1 TermiGen runtime unblock canary complete.

Commit: <sha>
Overall: RUNTIME_CANARY_PASS / READY_FOR_LOCAL_IMAGE_RELAY / BLOCKED_RUNTIME_PRIMITIVE / BLOCKED_ENGINEERING_GATE
DEV task: R_package_dependency_missing_medium
Server-local runtime path: YES/NO
Local image relay required: YES/NO
Local archive import primitive validated: YES/NO
Canary environment start: PASS/FAIL/NOT_RUN
Shell smoke: PASS/FAIL/NOT_RUN
Pristine verifier runnable: PASS/FAIL/NOT_RUN
Pristine verifier result: PASS/FAIL/NOT_RUN
Credit/method code changed: NO
Target-model reward rollouts: 0
Optimizer updates: 0
New confirmatory identities consumed: 0
Files deleted from prior experiments: NONE
Free before: ...
Free after: ...
Report: docs/54_FORMAL_V21_TERMIGEN_RUNTIME_UNBLOCK_CANARY.md
```

## Supervisor note

Do not start the other 11 DEV tasks, build the SkyRL adapter, select Formal-v2.1 confirmatory identities, run Qwen3-8B screening, or start training. Wait for the next Supervisor review.
