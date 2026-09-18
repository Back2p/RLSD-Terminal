# CURRENT TASK — Formal v2.1 Retry One Real TermiGen Canary After Tag-Normalization Fix (NO TRAINING)

> Canonical Supervisor instruction after `d744586b3d6549e271a986e252811656f8656c05`. The previous real build did **not** start because Docker rejected the mixed-case local image tag before any build layer executed. This has now been fixed as a pure engineering amendment in commit `6f92e09226a48f7287223b374775585b51566ac3`. Scientific identities and task semantics are unchanged.

## Current state

Latest result: `BLOCKED_LOCAL_IMAGE_BUILD_REAL`.

Verified working prerequisites:
- local host: Apple Silicon `arm64`;
- Docker Desktop: `4.91.0 (239619)`;
- Docker client/engine: `29.8.0`;
- Buildx: `v0.37.0`;
- builder: `desktop-linux`;
- BuildKit: `v0.33.0`;
- `linux/amd64` support: PASS.

The only observed build failure was:

```text
invalid tag "termigen/R_package_dependency_missing_medium:03bddac-linux-amd64":
repository name must be lowercase
```

The builder script now lowercases **only the local Docker repository tag component**. It does **not** change:
- TermiGen task ID;
- task path;
- source commit;
- task tree SHA;
- Dockerfile SHA;
- Dockerfile contents;
- dependency versions;
- output archive filename;
- manifest task identity;
- target platform.

Pinned identities remain exactly:
- TermiGen commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`;
- DEV canary: `R_package_dependency_missing_medium`;
- task tree SHA256: `897131244ce48a76210f534dc5ed54bcab838e7cfb9bc645c638628bc4a7c1c6`;
- Dockerfile SHA256: `ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`;
- target platform: `linux/amd64`;
- archive name: `termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`.

No archive, manifest, SIF, reward rollout, optimizer update, or new identity was created/consumed in the failed turn.

---

## Goal

Retry **exactly the same single DEV canary** with the corrected builder script, then—only if the real image build succeeds—continue through archive validation, relay, offline SIF import, shell smoke, pristine verifier, and teardown.

Do not repeat broad audits. Do not consume a new task.

---

## Phase 0 — Pull and verify the approved engineering amendment

On the local Mac:

1. `git pull origin main` in `Back2p/RLSD-Terminal`.
2. Verify commit:
   `6f92e09226a48f7287223b374775585b51566ac3`
   is present.
3. Inspect `tools/termigen/build_canary_relay_image.sh` and confirm the only relevant amendment is Docker tag normalization to lowercase.
4. Re-run bounded builder preflight:
   ```bash
   docker version
   docker buildx version
   docker buildx inspect --bootstrap
   ```
5. Require `linux/amd64` support before proceeding.

If Docker/Buildx readiness has regressed, STOP and report the exact local runtime blocker. Do not alter task semantics.

---

## Phase 1 — Recreate/reuse exact pinned TermiGen checkout

Use exactly:

`ucsb-mlsec/terminal-bench-env@03bddac74ada2fa344df0e93b4a3ace2034294d1`

If the temporary checkout from the previous turn is gone, recreate an exact checkout. That is allowed and does not consume a new task identity.

Before build, verify:

```bash
git -C /ABS/PATH/TO/terminal-bench-env rev-parse HEAD
```

must equal:

`03bddac74ada2fa344df0e93b4a3ace2034294d1`

and independently verify the canary Dockerfile SHA256 equals:

`ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`

Do not modify the source tree or Dockerfile.

---

## Phase 2 — Retry the one real amd64 build

Run exactly:

```bash
bash tools/termigen/build_canary_relay_image.sh \
  /ABS/PATH/TO/terminal-bench-env \
  /ABS/PATH/TO/termigen-relay-output
```

Expected semantic identity remains:
- manifest task ID = `R_package_dependency_missing_medium`;
- image platform = `linux/amd64`;
- archive filename = `termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`.

The internal Docker tag may be lowercase, e.g.
`termigen/r_package_dependency_missing_medium:03bddac-linux-amd64`.
That is only a local Docker naming constraint and is **not** a task/source change.

If the real build fails for any new reason:
- STOP `BLOCKED_LOCAL_IMAGE_BUILD_REAL`;
- preserve the exact build log;
- do not patch Dockerfile/package versions/task semantics automatically.

If build succeeds:
1. confirm archive + manifest exist;
2. independently recompute archive SHA256 and byte size;
3. compare exactly with manifest;
4. inspect loaded image and confirm `linux/amd64`;
5. record actual archive size before relay.

---

## Phase 3 — Relay unchanged archive + manifest

Only after Phase 2 passes, relay exactly these two artifacts unchanged to:

`/mnt/data/ywj/formal_v21_runtime/relay/`

Do not:
- upload the archive to GitHub;
- recompress/retag/re-save it after hashing;
- relay any other task image.

After relay, recompute server-side archive SHA256/bytes and require an exact match to the local manifest before any import.

Mismatch => STOP `BLOCKED_ARCHIVE_INTEGRITY`.

---

## Phase 4 — Server offline import and runtime canary

On the lab server:

1. pull latest `Back2p/RLSD-Terminal`;
2. use the existing pinned TermiGen source at:
   `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local/`;
3. verify its HEAD and Dockerfile hash again;
4. record `df -B1 /mnt/data`;
5. confirm no unexpected stale canonical SIF exists.

Then run exactly once:

```bash
bash tools/termigen/verify_and_import_canary_relay.sh \
  /mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar \
  /mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.manifest.json
```

Requirements:
- no server registry/GHCR/apt/pip access;
- local `docker-archive://` -> project-owned SIF succeeds;
- shell smoke succeeds;
- verifier runs through `/bin/bash /tests/test.sh`;
- numeric `reward.txt` exists and is 0 or 1;
- teardown succeeds.

Interpretation:
- pristine `reward.txt=0`: expected/acceptable;
- pristine `reward.txt=1`: classify `PRISTINE_ALREADY_SOLVED_OR_LEAKY`, but runtime primitive may still technically pass;
- missing/invalid reward file: runtime/verifier contract not established.

---

## Phase 5 — Evidence and STOP

Create a **new append-only** report:

`docs/57_FORMAL_V21_TERMIGEN_REAL_CANARY_RETRY.md`

Do not overwrite `docs/56_...`, which is the valid record of the pre-build tag failure.

Create/update compact v3 evidence under:
- `docs/evidence/formal_v21/termigen_real_offline_canary_result_v3.json`;
- `docs/evidence/formal_v21/termigen_real_offline_canary_artifacts_v3.json`.

Record at minimum:
- engineering-fix commit `6f92e09226a48f7287223b374775585b51566ac3`;
- Docker Desktop/Docker/Buildx/BuildKit versions;
- builder-supported platforms;
- exact source commit + Dockerfile hash;
- actual lowercased local Docker tag;
- final image OS/arch;
- archive bytes/SHA256;
- manifest SHA256;
- relay server SHA256/bytes match;
- SIF bytes/SHA256;
- import-log SHA256;
- runtime-log SHA256;
- shell return code;
- verifier return code;
- `reward.txt`;
- pristine result;
- teardown;
- free space before/after;
- target-model reward rollouts = 0;
- optimizer updates = 0;
- new identities consumed = 0.

Allowed overall statuses:
- `BLOCKED_LOCAL_DOCKER_RUNTIME`
- `BLOCKED_LOCAL_AMD64_BUILDER`
- `BLOCKED_LOCAL_IMAGE_BUILD_REAL`
- `BLOCKED_ARCHIVE_INTEGRITY`
- `BLOCKED_OFFLINE_IMPORT`
- `BLOCKED_RUNTIME_PRIMITIVE`
- `RUNTIME_CANARY_PASS`

## Hard prohibitions

- NO Qwen3-8B rollout/reward screening;
- NO optimizer update/training/final evaluation;
- NO Hindsight critic or RLSD teacher forward;
- NO new DEV identity;
- NO confirmatory identity selection;
- NO Dockerfile/test/task semantic repair;
- NO dependency-version changes;
- NO server-side network build;
- NO deletion/modification of prior scientific assets;
- NO automatic expansion to the other 11 DEV images.

Even on `RUNTIME_CANARY_PASS`, STOP and wait for Supervisor review.

## Completion format

```text
Formal v2.1 real offline TermiGen canary retry complete.

Commit: <sha>
Overall: ...
Engineering fix commit: 6f92e09226a48f7287223b374775585b51566ac3
DEV task: R_package_dependency_missing_medium
Local Docker tag: ...
Local image build: PASS/FAIL
Built image platform: ...
Archive bytes: ...
Archive SHA256 local/server match: PASS/FAIL/NOT_RUN
Offline SIF import: PASS/FAIL/NOT_RUN
SIF bytes/SHA256: ...
Shell smoke: PASS/FAIL/NOT_RUN
Pristine verifier runnable: PASS/FAIL/NOT_RUN
Pristine verifier return code: ...
Pristine reward.txt: 0/1/NOT_RUN
Pristine task result: PASS/FAIL/NOT_RUN
Teardown: PASS/FAIL/NOT_RUN
Network used on server import/run: NO
Target-model reward rollouts: 0
Optimizer updates: 0
New identities consumed: 0
Files deleted from prior experiments: NONE
Free before: ...
Free after: ...
Report: docs/57_FORMAL_V21_TERMIGEN_REAL_CANARY_RETRY.md
```
