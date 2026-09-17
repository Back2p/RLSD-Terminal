# CURRENT TASK — Formal v2.1 Local linux/amd64 Builder Gate (NO TRAINING)

> Canonical Supervisor instruction after commit `008dca15df607dc6008ef13ae0d916e7feffad67`. The scientific protocol is unchanged. The only blocker is that the networked Apple-silicon Mac currently has no Docker/BuildKit. Do not consume new task identities and do not start training.

## Current state

Latest result: `BLOCKED_LOCAL_IMAGE_BUILD`.

Established facts:
- local host: macOS arm64;
- `docker`: unavailable;
- Docker BuildKit/buildx: unavailable;
- no image/archive/manifest was created;
- server relay directory is empty;
- no server import/runtime was attempted;
- target-model reward rollouts = 0;
- optimizer updates = 0;
- new confirmatory identities consumed = 0.

Pinned identities remain exactly:
- TermiGen commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- DEV canary: `R_package_dependency_missing_medium`
- task tree SHA256: `897131244ce48a76210f534dc5ed54bcab838e7cfb9bc645c638628bc4a7c1c6`
- Dockerfile SHA256: `ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`
- target platform: `linux/amd64`

Frozen scripts remain:
- `tools/termigen/build_canary_relay_image.sh`
- `tools/termigen/verify_and_import_canary_relay.sh`

---

## Goal

Obtain **one working linux/amd64 Docker/BuildKit builder**, then immediately resume the already-frozen single-canary build -> relay -> offline import -> verifier path.

This is only an engineering prerequisite. Do not perform another broad source/method audit.

---

## Preferred route

Preferred on the user's Apple-silicon Mac: **Docker Desktop for Apple silicon**. The frozen build script already requests `--platform linux/amd64`, so no task/script semantic change is required.

Codex must **not silently install system software**.

If Docker Desktop is not already installed and running:
- STOP with `WAITING_USER_LOCAL_BUILDER_SETUP`;
- tell the user that Docker Desktop must be installed and started manually before continuing;
- do not substitute Colima/Podman/OrbStack/etc. without explicit user approval.

A separate networked Linux x86_64 machine with Docker + BuildKit is also acceptable if the user provides one; use the exact same frozen build script.

---

## Phase A — Builder preflight

Run only read-only checks first:

```bash
uname -a
docker version
docker buildx version
docker buildx inspect --bootstrap
```

Gate requires:
- Docker engine reachable;
- Buildx available;
- builder reports support for `linux/amd64`.

If Docker is missing/unreachable:
- `WAITING_USER_LOCAL_BUILDER_SETUP`.

If Docker/Buildx exists but `linux/amd64` is not supported:
- `BLOCKED_LOCAL_AMD64_BUILDER`;
- record exact platform output;
- do not silently build arm64.

---

## Phase B — Build the already-frozen canary

Once Phase A passes, use an exact local checkout of:

`ucsb-mlsec/terminal-bench-env@03bddac74ada2fa344df0e93b4a3ace2034294d1`

and the latest RLSD-Terminal main containing the hardened scripts.

Run exactly:

```bash
bash tools/termigen/build_canary_relay_image.sh \
  /ABS/PATH/TO/terminal-bench-env \
  /ABS/PATH/TO/termigen-relay-output
```

Do not modify:
- source commit;
- task ID;
- Dockerfile;
- dependency versions;
- target platform;
- build-script semantics.

Expected outputs:
- `termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`
- `termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.manifest.json`

Before relay, independently recompute archive SHA256 and byte size and verify they match the manifest.

If the real amd64 build fails:
- STOP `BLOCKED_LOCAL_IMAGE_BUILD_REAL`;
- preserve exact Docker/buildx logs;
- do not patch task semantics.

---

## Phase C — Relay and server canary

Only after Phase B succeeds, relay the archive + manifest unchanged to:

`/mnt/data/ywj/formal_v21_runtime/relay/`

Then on the lab server run exactly once:

```bash
bash tools/termigen/verify_and_import_canary_relay.sh \
  /mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar \
  /mnt/data/ywj/formal_v21_runtime/relay/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.manifest.json
```

Pass condition:
- archive identity/hash/bytes/platform pass;
- offline SIF import succeeds;
- shell smoke succeeds;
- verifier executes and writes numeric `reward.txt`;
- teardown succeeds.

Pristine `reward.txt=0` is expected/acceptable. `reward.txt=1` means pristine already-solved/leaky but does not by itself invalidate the runtime primitive.

No server network access is allowed during import/run.

---

## Hard prohibitions

- NO Qwen3-8B rollout/reward screening;
- NO optimizer update/training/final evaluation;
- NO Hindsight critic or RLSD teacher forward;
- NO new DEV task;
- NO confirmatory task selection;
- NO task/Dockerfile/test semantic repair;
- NO server-side GHCR/apt/pip download;
- NO deletion/modification of prior scientific assets;
- NO expansion to the other 11 DEV images after this canary.

---

## Evidence / completion

If stopped because Docker Desktop is not yet installed, do not create another long report. Return only:

```text
Overall: WAITING_USER_LOCAL_BUILDER_SETUP
Docker available: NO
Buildx available: NO
Scientific state changed: NO
Target-model reward rollouts: 0
Optimizer updates: 0
New identities consumed: 0
```

If a real build/run executes, create append-only:

`docs/56_FORMAL_V21_TERMIGEN_BUILDER_AND_REAL_CANARY.md`

Record:
- builder type/version;
- local host architecture;
- Buildx supported platforms;
- built image architecture;
- archive bytes/SHA256;
- relay SHA256 match;
- SIF bytes/SHA256;
- shell smoke;
- verifier rc + reward.txt;
- teardown;
- server free space before/after;
- target-model reward rollouts = 0;
- optimizer updates = 0;
- new identities consumed = 0.

Allowed final statuses:
- `WAITING_USER_LOCAL_BUILDER_SETUP`
- `BLOCKED_LOCAL_AMD64_BUILDER`
- `BLOCKED_LOCAL_IMAGE_BUILD_REAL`
- `BLOCKED_ARCHIVE_INTEGRITY`
- `BLOCKED_OFFLINE_IMPORT`
- `BLOCKED_RUNTIME_PRIMITIVE`
- `RUNTIME_CANARY_PASS`

Even on `RUNTIME_CANARY_PASS`, STOP and wait for Supervisor review.