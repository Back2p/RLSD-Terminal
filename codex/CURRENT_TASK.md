# CURRENT TASK — Formal v2.1 TermiGen Real Offline Image Relay Canary (NO TRAINING)

> Canonical Supervisor instruction for Codex / local operator. Pull `origin/main`, read this file, and execute only the stage that is applicable to the machine you are on. Do not broaden scope. **No target-model reward screening or training is authorized.**

## Context

Latest relay-spec result:
`eacf554ce1a9c4e42bd2f92818e804d49c161063`

Latest status:
`READY_FOR_LOCAL_IMAGE_RELAY`

Supervisor review found and fixed two validation-script bugs **before any real archive was relayed**:

1. TermiGen Harbor `tests/test.sh` is stored as a regular non-executable file, so the server validator must invoke it through `/bin/bash /tests/test.sh` rather than executing `/tests/test.sh` directly.
2. The old result writer compared the shell string `true/false` against Python string `"True"`, which could falsely mark a runnable verifier as blocked.

The hardened server validator is committed in:
`41143ddf08249260bf2a653168c697e5930aec41`

It also re-verifies the server-side pinned source commit and Dockerfile SHA256 before importing the archive.

Pinned scientific/engineering identities remain unchanged:

- TermiGen source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- DEV canary only: `R_package_dependency_missing_medium`
- task tree SHA256: `897131244ce48a76210f534dc5ed54bcab838e7cfb9bc645c638628bc4a7c1c6`
- Dockerfile SHA256: `ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`
- platform: `linux/amd64`
- expected archive name: `termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`
- server relay destination: `/mnt/data/ywj/formal_v21_runtime/relay/`

This task validates **one real offline image path only**:

```text
pinned TermiGen Dockerfile
-> local networked Docker build for linux/amd64
-> immutable Docker archive + manifest
-> local-to-server relay
-> SHA256/bytes validation
-> docker-archive:// -> project-owned Apptainer SIF
-> disposable shell smoke
-> pristine Harbor verifier
-> teardown
```

No new task identity may be consumed.

---

## Hard prohibitions

Throughout this task:

- NO Qwen3-8B rollout or target-model reward screening;
- NO optimizer update / RL training / final evaluation;
- NO Hindsight critic or RLSD teacher forward;
- NO new confirmatory identity selection;
- NO new DEV identity selection;
- NO task-specific semantic repair;
- NO editing the TermiGen Dockerfile/tests to make the task pass;
- NO server-side GHCR/apt/pip download attempt;
- NO system-global Docker usage on the lab server;
- NO sudo/global package installation;
- NO deletion/modification of prior scientific assets;
- NO other-user process/file interaction;
- NO automatic continuation to the remaining 11 DEV tasks after the canary.

The networked **local machine** may use Docker/BuildKit and the network solely to build the exact frozen image.

---

# STAGE A — Local machine: build the immutable archive

Run this stage only on a networked local machine with Docker/BuildKit.

## A0. Source identity

Use an exact checkout of:

`ucsb-mlsec/terminal-bench-env@03bddac74ada2fa344df0e93b4a3ace2034294d1`

A sparse checkout is acceptable if it contains at least:

`environments_harbor/R_package_dependency_missing_medium/environment/`

Before building, ensure:

```bash
git rev-parse HEAD
```

returns exactly:

`03bddac74ada2fa344df0e93b4a3ace2034294d1`

Do not build from floating `main`.

## A1. Pull the project task scripts

Use the latest `Back2p/RLSD-Terminal` main containing commit:

`41143ddf08249260bf2a653168c697e5930aec41`

The local builder is:

`tools/termigen/build_canary_relay_image.sh`

## A2. Build exactly one canary

Run, substituting only local filesystem paths:

```bash
bash tools/termigen/build_canary_relay_image.sh \
  /ABS/PATH/TO/terminal-bench-env \
  /ABS/PATH/TO/termigen-relay-output
```

Requirements:

- build exactly one task: `R_package_dependency_missing_medium`;
- platform must resolve to `linux/amd64`;
- use the frozen Dockerfile unchanged;
- do not add workaround layers or modify package versions;
- do not build the other 11 DEV tasks.

Expected outputs:

```text
termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar
termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.manifest.json
```

The manifest must report:

- source commit = exact pinned commit;
- task ID = exact canary;
- Dockerfile SHA256 = frozen SHA;
- platform = `linux/amd64`;
- archive byte size;
- archive SHA256;
- Docker image ID / architecture metadata.

If the local image fails to build, STOP and report `BLOCKED_LOCAL_IMAGE_BUILD` with the exact failure. Do not modify task semantics to force success.

## A3. Local validation before transfer

Before relay:

1. confirm both archive and manifest exist;
2. independently recompute archive SHA256 and byte size;
3. confirm they match the manifest;
4. retain the archive unchanged after hashing.

Record the local Docker version/buildx version and whether the host is arm64 or amd64. The exported image itself must remain linux/amd64.

## A4. Relay only these two artifacts

Transfer only:

- the `.tar` archive;
- its `.manifest.json`;

to:

`/mnt/data/ywj/formal_v21_runtime/relay/`

on the lab server using the already established project-owned local relay method.

Do not upload the multi-GB archive to GitHub.
Do not use Hugging Face.
Do not alter archive bytes during relay.

After successful transfer, proceed to Stage B on the server.

---

# STAGE B — Lab server: verify, import, and run one canary

Run this stage only after the real archive + manifest are present at the frozen relay directory.

## B0. Preflight

1. `git pull origin main` in `RLSD-Terminal`.
2. Verify commit `41143ddf08249260bf2a653168c697e5930aec41` is present.
3. Use the existing pinned TermiGen source only:

`/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local/`

4. Verify its HEAD is exactly:

`03bddac74ada2fa344df0e93b4a3ace2034294d1`

5. Record:

```bash
df -B1 /mnt/data
```

6. Confirm the expected archive and manifest exist under:

`/mnt/data/ywj/formal_v21_runtime/relay/`

7. Confirm no stale canary SIF already exists at the canonical output path. If a stale/partial SIF exists from some unexpected prior real import, STOP and document it; do not silently overwrite it.

## B1. Run the hardened validator exactly once

Canonical archive:

`/mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`

Canonical manifest:

`/mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.manifest.json`

Run:

```bash
bash tools/termigen/verify_and_import_canary_relay.sh \
  /mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar \
  /mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.manifest.json
```

Do not change the command based on verifier outcome.

The script must independently verify:

- server source commit;
- frozen Dockerfile hash;
- manifest source/task/tree/Dockerfile/platform identities;
- archive filename;
- archive byte size;
- archive SHA256;
- successful local `docker-archive://` Apptainer conversion;
- shell smoke;
- Harbor verifier execution;
- numeric `reward.txt` existence (`0` or `1`);
- disposable-workspace teardown.

No network should be needed during import or runtime.

## B2. Interpretation of pristine verifier

This is **not target-model reward screening**. The task is already DEV-only.

For pristine state:

- verifier return code nonzero + `reward.txt=0` is acceptable and likely expected;
- verifier return code zero + `reward.txt=1` indicates `PRISTINE_ALREADY_SOLVED_OR_LEAKY`, but runtime can still be considered technically runnable;
- missing/invalid reward file means verifier contract is not established.

The runtime canary gate passes only if:

- archive/SIF import succeeded;
- shell smoke succeeded;
- verifier actually ran and produced valid `reward.txt`;
- teardown succeeded.

## B3. Preserve evidence

Record at minimum:

- archive SHA256/bytes;
- manifest SHA256;
- SIF SHA256/bytes;
- import log SHA256;
- runtime log SHA256;
- shell return code;
- verifier return code;
- reward file value;
- pristine PASS/FAIL classification;
- measured free space before/after;
- assertion: target-model rollouts = 0;
- assertion: optimizer updates = 0;
- assertion: new task identities consumed = 0.

Do not delete the relay archive or SIF during this gate. We need measured storage evidence before deciding scaling policy.

---

# STAGE C — Append-only result + STOP

Create:

`docs/55_FORMAL_V21_TERMIGEN_REAL_OFFLINE_CANARY_RESULT.md`

Create/update compact evidence:

- `docs/evidence/formal_v21/termigen_real_offline_canary_result.json`
- `docs/evidence/formal_v21/termigen_real_offline_canary_artifacts.json`

Return exactly one overall status:

### `RUNTIME_CANARY_PASS`
Use only if real archive import + shell smoke + verifier runnable + teardown all pass.

### `BLOCKED_LOCAL_IMAGE_BUILD`
Local frozen Docker image could not be built without changing task semantics.

### `BLOCKED_ARCHIVE_INTEGRITY`
Relay archive/manifest identities, hashes, bytes, or platform do not match.

### `BLOCKED_OFFLINE_IMPORT`
Real Docker archive cannot be converted to a usable SIF under the project-owned Apptainer runtime.

### `BLOCKED_RUNTIME_PRIMITIVE`
SIF imports but shell/verifier/disposable runtime does not work.

### `BLOCKED_ENGINEERING_GATE`
Unexpected storage/source/process integrity failure.

Commit/push **small evidence only**. Never commit the archive or SIF.

Suggested commit:

`formal-v21: validate real offline TermiGen canary relay`

Completion format:

```text
Formal v2.1 real offline TermiGen canary complete.

Commit: <sha>
Overall: RUNTIME_CANARY_PASS / BLOCKED_LOCAL_IMAGE_BUILD / BLOCKED_ARCHIVE_INTEGRITY / BLOCKED_OFFLINE_IMPORT / BLOCKED_RUNTIME_PRIMITIVE / BLOCKED_ENGINEERING_GATE
DEV task: R_package_dependency_missing_medium
Local image build: PASS/FAIL
Local image platform: ...
Archive bytes: ...
Archive SHA256 match after relay: PASS/FAIL
Offline SIF import: PASS/FAIL
SIF bytes: ...
SIF SHA256: ...
Shell smoke: PASS/FAIL/NOT_RUN
Pristine verifier runnable: PASS/FAIL/NOT_RUN
Pristine verifier return code: ...
Pristine reward.txt: 0/1/NOT_RUN
Pristine task result: PASS/FAIL/NOT_RUN
Teardown: PASS/FAIL/NOT_RUN
Network used on server import/run: NO
Credit/method code changed: NO
Target-model reward rollouts: 0
Optimizer updates: 0
New confirmatory identities consumed: 0
Files deleted from prior experiments: NONE
Free before: ...
Free after: ...
Report: docs/55_FORMAL_V21_TERMIGEN_REAL_OFFLINE_CANARY_RESULT.md
```

## Supervisor stop condition

Even if this returns `RUNTIME_CANARY_PASS`, STOP.

Do **not**:

- build/relay the remaining 11 DEV images;
- implement the full TermiGen->SkyRL adapter;
- select Formal-v2.1 confirmatory tasks;
- run Qwen3-8B reward screening;
- start training.

The Supervisor must first review the measured image/SIF size and real runtime behavior and decide whether to scale DEV validation or change the environment strategy.
