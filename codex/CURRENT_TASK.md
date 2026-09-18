# CURRENT TASK — Formal v2.1 Local Docker Desktop Builder Gate (NO TRAINING)

> Canonical Supervisor instruction after commit `008dca15df607dc6008ef13ae0d916e7feffad67`. The scientific protocol is unchanged. The only blocker is that the user's Apple-silicon Mac currently has no Docker runtime. Do not consume new task identities and do not start training.

## Current state

Latest result: `BLOCKED_LOCAL_IMAGE_BUILD`.

Pinned identities remain exactly:
- TermiGen commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- DEV canary: `R_package_dependency_missing_medium`
- task tree SHA256: `897131244ce48a76210f534dc5ed54bcab838e7cfb9bc645c638628bc4a7c1c6`
- Dockerfile SHA256: `ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`
- target platform: `linux/amd64`

Frozen scripts:
- `tools/termigen/build_canary_relay_image.sh`
- `tools/termigen/verify_and_import_canary_relay.sh`

The user has already downloaded `Docker.dmg` locally and explicitly authorizes Codex to perform the remaining **command-line installation/setup/build steps**, subject to the interaction boundary below.

---

## Important platform rule

On macOS, Docker CLI alone is insufficient because it does not provide the Docker daemon/runtime. This task therefore uses **Docker Desktop for Apple silicon** as the local runtime.

After Docker Desktop is installed and running, all normal work should be CLI-driven; do not require the user to operate the Desktop GUI except where macOS/legal consent requires direct user confirmation.

---

## User-interaction boundary

Codex MAY:
- locate the already-downloaded `Docker.dmg` in the user's normal download locations;
- mount the DMG;
- install `Docker.app` into `/Applications` using Docker's documented CLI installer;
- launch Docker Desktop;
- use `docker desktop start/status` when available;
- run Docker/Buildx preflight;
- build/export the frozen canary image;
- perform all ordinary shell commands needed for this gate.

Codex MUST NOT:
- accept Docker's license/subscription agreement on the user's behalf unless the user separately gives explicit consent;
- type/store the user's administrator password;
- bypass macOS security/privacy prompts;
- disable security controls.

If macOS asks for:
- administrator password,
- license/subscription acceptance,
- privileged helper/network permission,
- any GUI/system security confirmation,

STOP at that exact point and tell the user what one action is required. After the user completes it, resume from the same phase.

Do not use `--accept-license` unless the user explicitly authorizes accepting that agreement.

---

## Phase A — Install/start Docker Desktop from the downloaded DMG

### A0. Locate installer

Find the downloaded DMG without broad filesystem crawling. Prefer:
- `~/Downloads/Docker.dmg`
- files matching `~/Downloads/Docker*.dmg`

If multiple candidates exist, choose the obvious latest Docker Desktop installer and record the path. If ambiguous, STOP and ask the user which file to use.

### A1. Install via official CLI path

Use the Docker-documented installation flow. A typical flow is:

```bash
hdiutil attach "/ABS/PATH/Docker.dmg"
sudo /Volumes/Docker/Docker.app/Contents/MacOS/install
hdiutil detach /Volumes/Docker
```

Do **not** pass `--accept-license` unless separately authorized.

If `sudo` requests the administrator password, STOP and ask the user to enter it directly in their terminal. Never request the password in chat or save it.

If the installer requires a GUI/license confirmation, STOP and ask the user to complete only that prompt, then resume.

### A2. Start Docker Desktop

After installation:

```bash
open -a Docker
```

Then wait boundedly for readiness.

If available, also use:

```bash
docker desktop status
```

Do not loop indefinitely. If first-launch consent is required, STOP for the user.

---

## Phase B — Builder preflight

Run:

```bash
uname -m
docker version
docker buildx version
docker buildx inspect --bootstrap
docker buildx ls
```

Gate requires:
- Docker engine reachable;
- Buildx available;
- a builder supporting `linux/amd64`.

The host may remain `arm64`; that is acceptable. The image itself must be built/exported as `linux/amd64`.

If Docker engine is unreachable after Desktop is installed:
- diagnose only with bounded local commands;
- do not reinstall repeatedly;
- return `BLOCKED_LOCAL_DOCKER_RUNTIME` with exact output.

If no builder supports `linux/amd64`:
- return `BLOCKED_LOCAL_AMD64_BUILDER`;
- do not silently build arm64.

---

## Phase C — Build the already-frozen canary

Once Phase B passes, use an exact local checkout of:

`ucsb-mlsec/terminal-bench-env@03bddac74ada2fa344df0e93b4a3ace2034294d1`

Then run exactly:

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

Before relay:
- independently recompute archive SHA256 and byte size;
- verify both match the manifest;
- record Docker Desktop version, Docker version, Buildx version, host arch, and final image arch.

If the real amd64 build fails, STOP `BLOCKED_LOCAL_IMAGE_BUILD_REAL`; preserve exact logs and do not patch task semantics.

---

## Phase D — Relay and server canary

Only after Phase C succeeds, relay the archive + manifest unchanged to:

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

Pristine `reward.txt=0` is expected/acceptable. No server network access is allowed during import/run.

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

If stopped for a user-only macOS prompt, return only:

```text
Overall: WAITING_USER_MACOS_CONFIRMATION
Required user action: <one exact action>
Docker installed: YES/NO
Docker engine ready: YES/NO
Scientific state changed: NO
Target-model reward rollouts: 0
Optimizer updates: 0
New identities consumed: 0
```

If a real build/run executes, create append-only:

`docs/56_FORMAL_V21_TERMIGEN_BUILDER_AND_REAL_CANARY.md`

Record:
- Docker Desktop/Docker/Buildx versions;
- local host architecture;
- supported builder platforms;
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
- `WAITING_USER_MACOS_CONFIRMATION`
- `BLOCKED_LOCAL_DOCKER_RUNTIME`
- `BLOCKED_LOCAL_AMD64_BUILDER`
- `BLOCKED_LOCAL_IMAGE_BUILD_REAL`
- `BLOCKED_ARCHIVE_INTEGRITY`
- `BLOCKED_OFFLINE_IMPORT`
- `BLOCKED_RUNTIME_PRIMITIVE`
- `RUNTIME_CANARY_PASS`

Even on `RUNTIME_CANARY_PASS`, STOP and wait for Supervisor review.
