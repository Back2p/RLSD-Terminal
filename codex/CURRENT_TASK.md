# CURRENT TASK — Formal v2.1 Freeze the 48-Task Training-Screen Window (MODEL-FREE)

> Canonical Supervisor instruction after corrected blind freeze commit
> `e752416a63a3d0ab6c791a895e6f8416109fdb3b`.
>
> Blind identities are now final:
> - BLIND_PRIMARY = ordered indices 0–11
> - BLIND_ALTERNATE = ordered indices 12–13
>
> Ordered index 14 was already fully structurally qualified before any model outcome and is now
> `NON_BLIND_POST_CORRECTION`.
>
> Under the frozen preregistration rule, the training-screen window is the **next 48 structurally-qualified candidates after the blind set in the same frozen order**.
>
> Therefore:
> - ordered index 14 MUST be training-screen rank 1;
> - continue from ordered index 15;
> - structurally qualify candidates sequentially until the window contains exactly 48 qualified identities;
> - commit/push the complete 48-task window;
> - STOP before any Qwen/model reward screening.

---

## 1. Frozen scientific inputs

Preregistration:
- `1a21cd6dd43c6941f709a9cc71aaad932713400b`

DEV integration gate:
- `1f4c03eeaa8a5dfa2b5617fb74598bc05a0d2cac`

Ordered-universe PRE-BUILD commit:
- `133c927fd0005a2266b73fd9e5e883ad5f0844ae`

Ordered-universe JSON SHA256:
- `3f87fcb0ce7453c61b24a1b00176f138cd600a0b214d91fe083369af3efe1baa`

Corrected blind manifest:
- `docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json`
- parent commit: `e752416a63a3d0ab6c791a895e6f8416109fdb3b`

Source:
- `ucsb-mlsec/terminal-bench-env@03bddac74ada2fa344df0e93b4a3ace2034294d1`

Validated runtime:
- verifier-isolated TermiGen adapter;
- project-owned Apptainer 1.5.3;
- import/run with `--ignore-subuid --fakeroot`;
- no server network;
- linux/amd64 images.

Current server free-space reference:
- `518687899648` bytes (measure fresh before work).

Emergency floor:
- `60000000000` bytes.

Formal-v2.1 pre-training minimum start gate:
- `383982454448` bytes after later screening cleanup/retention is finalized.

---

## 2. Hard prohibitions

This task is MODEL-FREE.

Absolutely NO:
- Qwen3-8B rollout on any non-DEV candidate;
- reward screening;
- Hindsight critic;
- privileged teacher;
- guideline generation;
- optimizer construction/update;
- backward pass;
- training;
- formal/blind evaluation;
- reward-based candidate selection;
- manual task substitution;
- adaptive threshold/window extension;
- task-specific Dockerfile/dependency/test repair;
- source/task/verifier semantic edits;
- changing ordering salt/order;
- touching the old dirty server checkout;
- sudo/global installation;
- server-side registry/GHCR/apt/pip network dependency;
- deleting prior scientific experiment assets.

---

## 3. Training-screen rank 1 is already fixed

Ordered index 14:

- task: `tcpdump_permission_denied_interface_hard`
- status: already `STRUCTURALLY_QUALIFIED`
- role after correction: `NON_BLIND_POST_CORRECTION`
- target-model rollouts: 0
- Qwen screening: 0

This candidate MUST become:

`TRAIN_SCREEN_WINDOW rank 1`

Reuse its already-sealed structural evidence and SIF.

Do not rebuild it solely because its role changed.

Do not run a model on it in this task.

---

## 4. Candidate traversal

Start new traversal at ordered index 15.

Process candidates strictly in the existing frozen order.

For every candidate, use the exact same Formal-v2.1 model-free structural qualification procedure already used for the blind pool.

A candidate counts toward the window only if its final status is:

`STRUCTURALLY_QUALIFIED`

Continue until:

```text
1 existing qualified candidate (index 14)
+
47 newly qualified candidates
=
48 training-screen candidates
```

Once rank 48 is obtained:
- STOP structural processing;
- do not touch the next ordered candidate.

---

## 5. Infrastructure failure vs structural failure — fail closed

The index-11 blind correction established an important rule.


### CURRENT RECOVERY STATE — resume exactly at ordered index 32

The previous execution stopped with `BLOCKED_SCREEN_WINDOW_INFRA` due LOCAL MAC DISK PRESSURE from Docker BuildKit cache, not due a candidate failure.

Authoritative resume state:
- training-screen ranks 1–18 are already complete and structurally qualified;
- these correspond to ordered indices 14–31;
- ordered index 32 was started but aborted before obtaining a structural outcome;
- ordered index 32 is therefore `UNRESOLVED_INFRA_INTERRUPTED`, NOT a failure;
- ordered index 33+ remain untouched;
- no Qwen/model rollout has occurred;
- no training-screen freeze manifest has been finalized yet.

After local cache recovery, resume **the same ordered index 32**. Do not skip it and do not rebuild ranks 1–18.

### Authorized local BuildKit-cache recovery

The user has explicitly approved clearing the active Docker Desktop builder's full BuildKit cache.

BuildKit cache is ephemeral build acceleration state and is NOT scientific evidence.

Codex is authorized to prune the full BuildKit cache for the active Docker Desktop builder, including cache entries shared by other local Docker projects, using:

```bash
docker buildx prune --builder desktop-linux --all --force
```

This approval applies only to BuildKit cache. It does NOT authorize deletion of:
- Docker volumes;
- unrelated Docker images;
- containers;
- Docker Desktop data reset;
- source repositories;
- user files;
- server SIFs/evidence;
- prior scientific experiment assets.

Before pruning, record:
- local root free bytes;
- `docker system df`;
- `docker buildx du --builder desktop-linux`;
- Docker/Buildx version;
- active builder name.

After pruning, record the same metrics and reclaimed bytes.


Before pruning, record:
- `df -h /` (or equivalent local filesystem free space);
- `docker system df`;
- `docker buildx du --builder desktop-linux`;
- Docker Desktop / Buildx version;
- current builder name.

Preferred recovery:

```bash
docker buildx prune --builder desktop-linux --force
```

This is allowed because it removes build cache only.

Hard prohibitions remain:
- DO NOT run `docker system prune -a`;
- DO NOT prune/remove Docker volumes;
- DO NOT delete unrelated Docker images or containers;
- DO NOT reset Docker Desktop data;
- DO NOT delete user files outside the exact Formal-v2.1 local artifacts already authorized;
- DO NOT delete server SIFs/evidence.

After pruning, record:
- `docker system df`;
- `docker buildx du --builder desktop-linux`;
- local free disk bytes;
- reclaimed bytes.

The user has now relocated Docker Desktop's disk image to the external SSD under:

`/Volumes/WD-1TBSSD - Data/Users/yaowenjia/读研项目`

This supersedes the previous "25 GiB internal free space" recovery gate, provided the relocation is actually verified.

### External-SSD relocation verification gate

Before resuming index 32:

1. Require the external volume to be mounted at exactly:
   `/Volumes/WD-1TBSSD - Data`
2. Verify Docker Desktop is running normally after the relocation:
   - `docker version`
   - `docker info`
   - `docker buildx inspect --builder desktop-linux --bootstrap`
3. Record free space on BOTH:
   - internal root filesystem;
   - the external SSD path.
4. Verify Docker build/cache activity is now backed by the relocated Docker Desktop disk image on the external SSD. Use Docker Desktop settings/state plus filesystem inspection sufficient to establish that the active Docker disk image is under the user-specified external path.
5. Require:
   - internal free space >= 15 GiB as a host-safety reserve;
   - external SSD free space >= 100 GiB before resuming the multi-candidate build stream.
6. Create/use a candidate scratch/export root on the external SSD, for example:
   `/Volumes/WD-1TBSSD - Data/Users/yaowenjia/读研项目/formal_v21_local_work`
   All large local Formal-v2.1 tar exports and candidate-specific temporary build outputs should go there where configurable.
7. Because the path contains spaces, all shell references MUST quote the full path.

External Docker disk-image relocation is no longer required for this recovery path.

After the approved full BuildKit-cache prune:
- require internal free space >= 25 GiB before resuming index 32;
- keep all large Formal-v2.1 tar exports and candidate-specific temporary outputs on the mounted external SSD at:
  `/Volumes/WD-1TBSSD - Data/Users/yaowenjia/读研项目/formal_v21_local_work`
  where configurable;
- continue per-candidate cleanup immediately after server archive/SIF/evidence verification;
- if internal free space later falls below 20 GiB before a new build, pause and prune BuildKit cache again with the same approved command;
- if full BuildKit prune cannot restore >=25 GiB, STOP `BLOCKED_LOCAL_STORAGE_CACHE` and do not broaden deletion scope.

Resume ordered index 32 exactly. Do not rebuild ranks 1–18.

Loss of BuildKit cache may make later builds slower, but it does not change scientific semantics or candidate identity.


### CURRENT NETWORK RECOVERY STATE — index 32 PyPI transport only

Previous bounded official-PyPI recovery has now exhausted 3 additional unchanged-build attempts.

Observed failures:
- 1 wheel SHA256 mismatch;
- 2 sustained official PyPI throughput/read failures.

Therefore:
- ranks 1–18 / ordered indices 14–31 remain valid;
- index 32 remains `UNRESOLVED_INFRA_INTERRUPTED`, NOT a task failure;
- index 33+ remain untouched;
- model/training/evaluation counters remain zero.

### IMPORTANT SCIENTIFIC DECISION — do NOT inject a wheelhouse yet

Do NOT create a task-specific vendored wheelhouse, local PyPI mirror, edited Dockerfile, altered package command, or manual wheel substitution for index 32.

Reason:
the frozen protocol requires the unchanged candidate Dockerfile/build semantics. Injecting pre-downloaded wheels into this single task would introduce a task-specific transport/build semantic deviation.

The next recovery must preserve:
- unchanged Dockerfile;
- unchanged package/version requests;
- unchanged official PyPI / files.pythonhosted.org origin;
- unchanged candidate identity;
- unchanged dependency resolver semantics.

### Phase N1 — revised host-integrity gate (completeness, not 180-second speed)

The prior host diagnosis at commit `5c4920e77f113d20031a2bfdb9326f4b477892d8` timed out all three downloads at an artificial 180-second wall-clock limit.

Observed bytes before timeout for the 42,452,378-byte official wheel:
- attempt 1: 36,421,583 bytes;
- attempt 2: 41,907,191 bytes;
- attempt 3: 41,418,174 bytes.

Therefore the prior SHA256 mismatches were hashes of INCOMPLETE files. They are NOT evidence that a complete official artifact had an incorrect hash.

Replace the old host gate with the following.

Use the same exact official artifact:

- file: `nvidia_nvjitlink-13.4.92-py3-none-manylinux2010_x86_64.manylinux_2_12_x86_64.whl`
- official bytes: `42452378`
- official SHA256: `e0391f24ed94ec879b84e3da4d4ec320c879aff681f2c7a638462f7199284323`
- source metadata: official PyPI JSON
- artifact URL: the exact `files.pythonhosted.org` URL already sealed in the diagnosis JSON.

On the macOS HOST, outside Docker:

1. Download the exact official file 3 times sequentially.
2. Do NOT use a 180-second total-transfer cap.
3. Allow up to 15 minutes per complete transfer.
4. A transfer may fail early only for a real connection/TLS error or sustained zero/near-zero progress; do not reject merely because throughput is ~200–250 KB/s.
5. For each attempt record:
   - start/end timestamp;
   - curl rc;
   - full byte count;
   - elapsed seconds;
   - average throughput;
   - SHA256;
   - exact match against official bytes;
   - exact match against official SHA256.
6. A host attempt counts PASS only if BOTH:
   - bytes == 42,452,378;
   - SHA256 == official SHA256.
7. Delete each diagnostic copy after its evidence is sealed.

Interpretation:
- 3/3 complete + official-hash-correct => HOST transport integrity PASS. Slow throughput is acceptable.
- any COMPLETE 42,452,378-byte file with wrong SHA256 => STOP `BLOCKED_HOST_PYPI_INTEGRITY` immediately.
- if attempts cannot complete within 15 minutes because the route genuinely stalls/disconnects => STOP `BLOCKED_HOST_PYPI_TRANSPORT`.

This correction does not alter candidate semantics; it only fixes an overly strict diagnostic timeout.

### Phase N2 — generic Docker host-network recovery

Only if Phase N1 shows stable official PyPI transport on the host:

Test whether Docker Desktop supports host networking for the builder/runtime.

Run a small, non-candidate connectivity probe first using official PyPI endpoints only.

If supported and stable, retry ordered index 32 with the exact unchanged Dockerfile and source, but use ONLY the generic build-network transport flag:

`--network=host`

This is an infrastructure-level transport change only.

Hard requirements:
- official PyPI/files.pythonhosted.org only;
- no mirror;
- no package/version changes;
- no Dockerfile/source changes;
- no TLS weakening;
- no checksum bypass;
- no pre-vendored wheel injection;
- no task-specific build args that affect dependency selection.

Allow at most 2 unchanged index-32 build attempts under host-network mode.

If an unchanged build succeeds:
- continue the normal structural qualification for index 32;
- record that index 32 used the approved generic host-network transport;
- from that point onward, use the SAME host-network transport mode for ALL remaining newly built training-screen candidates in this materialization phase, so the recovery is not task-specific;
- do not rebuild already-qualified ranks 1–18.

If host-network mode is unsupported or still fails only on official transport:
STOP `BLOCKED_SCREEN_WINDOW_NETWORK_ROUTE`.

### Phase N3 — no further semantic relaxation in this task

Do NOT automatically proceed to:
- third-party mirrors;
- local PyPI server;
- wheelhouse injection;
- edited Dockerfile;
- dependency pin changes;
- manually supplied package files;
- remote/cloud builder.

Those require a separate Supervisor protocol-amendment decision.


### SUPERVISOR AUDIT CORRECTION AFTER `ec47cf4844b6414b245e2279157b7b66ba4d9445`

The previous report `docs/67_FORMAL_V21_HOST_PYPI_INTEGRITY_BLOCKED.md` must NOT be treated as final artifact attribution.

Audit finding:

- host-side exact `nvidia_nvjitlink-13.4.92` downloads passed 3/3 with official bytes/hash;
- the Docker build log later reported:
  - expected SHA256 `fecffb58f51fd643d213acd68da21cc3fc19bea05a3bc64b4ee55128f47a4963`;
  - observed SHA256 `b267f4b13c2cb0b804e538059302aab39259642fde8b48cf51ee070a0182e613`;
- the expected `fecff...` hash maps to the official PyPI artifact
  `torch-2.14.0-cp312-cp312-manylinux_2_28_x86_64.whl`, not to the
  42,452,378-byte `nvidia_nvjitlink` wheel.

Therefore the prior report conflated an adjacent completed nvidia transfer with the artifact that triggered pip's hash check.

Superseding status for index 32:

`BLOCKED_DOCKER_ARTIFACT_IDENTITY_UNRESOLVED`

This remains an INFRASTRUCTURE blocker, not a candidate structural failure.

Do NOT run another candidate build until the following diagnostic is complete.

#### D1. Recover exact build-log attribution

From retained logs/shell history/process output where available, seal the exact pip/build context around the hash error.

Record at minimum:
- 100 lines before and 50 lines after the hash-error message, if available;
- exact package name;
- exact filename;
- exact download URL or PyPI href/hash fragment if printed;
- exact progress/size line belonging to that same file;
- pip version;
- Python version inside the build;
- unchanged Dockerfile pip command responsible for the resolver/install;
- base image;
- whether pip said `Using cached`, `Downloading`, or similar.

Do not infer file identity solely from a preceding progress line.

#### D2. Official metadata hash mapping

Using official PyPI metadata only, map and seal:

- `e0391f24ed94ec879b84e3da4d4ec320c879aff681f2c7a638462f7199284323`
- `fecffb58f51fd643d213acd68da21cc3fc19bea05a3bc64b4ee55128f47a4963`
- `b267f4b13c2cb0b804e538059302aab39259642fde8b48cf51ee070a0182e613` if present in official metadata.

For each matched official artifact record:
- project/version;
- filename;
- bytes;
- URL;
- SHA256.

If observed `b267...` is not an official artifact hash, record exactly that; do not guess what content produced it.

#### D3. Large-artifact host integrity diagnostic

If D1/D2 confirm that the pip expected hash belongs to the ~554.6 MB
`torch-2.14.0-cp312-cp312-manylinux_2_28_x86_64.whl`, test THAT exact official artifact on the macOS host.

This is diagnostic only; it MUST NOT be injected into Docker.

- download one complete copy from the exact official PyPI/files.pythonhosted.org URL;
- prefer external SSD scratch if mounted; otherwise /tmp is allowed if local free-space gate remains satisfied;
- allow up to 60 minutes;
- retries/resume against the SAME official URL are allowed for this diagnostic;
- record exact bytes, elapsed time, final SHA256, official SHA256 match;
- delete the diagnostic file after evidence is sealed.

Interpretation:
- complete + official hash match => host can transport the large artifact correctly; blocker is Docker/BuildKit route or Docker-side transfer behavior;
- complete but hash mismatch => `BLOCKED_HOST_PYPI_INTEGRITY`;
- cannot complete within 60 minutes / repeated transport failure => `BLOCKED_HOST_LARGE_ARTIFACT_TRANSPORT`.

#### D4. Compare host vs Docker proxy/network path — read-only

Record, with credentials/tokens redacted:
- host `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY/NO_PROXY` environment presence;
- macOS `scutil --proxy` effective proxy configuration;
- Docker Desktop / `docker info` proxy configuration where exposed.

Goal: determine whether successful host curl traffic and Docker build traffic are taking materially different proxy/network routes.

Do NOT change proxy settings in this diagnostic task.

#### Stop after diagnosis

Create:
- `docs/68_FORMAL_V21_INDEX32_ARTIFACT_ATTRIBUTION.md`
- `docs/evidence/formal_v21/formal_v21_index32_artifact_attribution.json`

Commit and push the correction/diagnosis.

Do NOT:
- rebuild index 32;
- touch index 33;
- inject host-downloaded wheels;
- change Dockerfile/dependency/index/TLS;
- start model/training/evaluation.

Allowed final diagnostic statuses:
- `DIAG_DOCKER_ARTIFACT_ATTRIBUTED_HOST_LARGE_ARTIFACT_PASS`
- `BLOCKED_HOST_LARGE_ARTIFACT_TRANSPORT`
- `BLOCKED_HOST_PYPI_INTEGRITY`
- `BLOCKED_ARTIFACT_ATTRIBUTION_EVIDENCE_MISSING`


### SUPERVISOR NEXT STEP AFTER `9ba2b487df0e9544b75dffe65d67f262ce4becec` — Docker proxy-path integrity recovery

The artifact-attribution diagnosis is accepted.

Authoritative facts now are:

- macOS host direct official-PyPI transport PASS;
- exact official torch wheel:
  - `torch-2.14.0-cp312-cp312-manylinux_2_28_x86_64.whl`
  - bytes `554620488`
  - SHA256 `fecffb58f51fd643d213acd68da21cc3fc19bea05a3bc64b4ee55128f47a4963`
  - completed on host in 59.167 s with exact official hash;
- host proxy env: none;
- macOS HTTP/HTTPS/SOCKS proxy: disabled;
- Docker reports HTTP/HTTPS proxy `http.docker.internal:3128`;
- prior Docker build observed non-official hash `b267f4b13c2cb0b804e538059302aab39259642fde8b48cf51ee070a0182e613`;
- report 67's direct nvidia attribution is superseded by report 68;
- index 32 remains infrastructure-unresolved, NOT a structural failure;
- index 33+ remain untouched.

Working engineering hypothesis:
Docker Desktop's proxy/cache/network path, not the candidate/task/PyPI artifact itself, is causing the bad Docker-side transfer.

This task may test and, only if proven, use a GENERIC per-build proxy-bypass transport. It must not change task semantics.

#### P0. Eliminate stale BuildKit cache as a confounder

The user has already explicitly authorized full BuildKit-cache pruning.

Before the probe, record current disk/cache metrics, then run:

```bash
docker buildx prune --builder desktop-linux --all --force
```

Do not remove unrelated images, volumes, containers, source files, or scientific assets.

Require internal free space >=25 GiB afterwards.

#### P1. Read-only proxy provenance

Record, with any credentials/tokens redacted:

- `docker info` HTTP Proxy / HTTPS Proxy / No Proxy;
- active builder info;
- relevant proxy section of `~/.docker/config.json`, if present;
- proxy-related environment visible inside a throwaway linux/amd64 container;
- proxy-related environment visible inside a throwaway BuildKit RUN step.

Do not alter Docker Desktop global proxy settings in P1.

#### P2. Generic exact-artifact Docker integrity probe

Use a throwaway, NON-CANDIDATE probe only.

Use the same architecture (`linux/amd64`) and preferably the same frozen base image:

`ghcr.io/laude-institute/t-bench/ubuntu-24-04:20250624`

Probe the exact official torch artifact from report 68.

Run two modes, sealing logs/hashes for each:

A. CURRENT Docker path:
- `--network=host`;
- no proxy overrides.

B. GENERIC per-build proxy-bypass path:
- `--network=host`;
- explicitly empty standard proxy build args/env for the build step:
  - `HTTP_PROXY`
  - `HTTPS_PROXY`
  - `ALL_PROXY`
  - lowercase equivalents;
- set `NO_PROXY` / `no_proxy` to include at least:
  - `pypi.org`
  - `files.pythonhosted.org`.

The probe MUST:
- fetch the exact official files.pythonhosted.org URL;
- finish the complete 554,620,488 bytes;
- compute SHA256 inside the Docker build/probe;
- compare to official `fecffb58...`;
- not use a third-party mirror;
- not use the host-downloaded file;
- not mount or inject a wheel;
- not weaken TLS.

Allow up to 20 minutes per probe mode.

Interpretation:

1. Mode B complete + official hash PASS:
   `DOCKER_PROXY_BYPASS_INTEGRITY_PASS`

2. Mode A fails/corrupt but Mode B passes:
   evidence specifically supports Docker proxy-path involvement.

3. Mode B still returns a complete wrong hash:
   STOP `BLOCKED_DOCKER_PROXY_BYPASS_INTEGRITY`.

4. Mode B cannot establish direct transport / cannot complete:
   STOP `BLOCKED_DOCKER_PROXY_BYPASS_TRANSPORT`.

Do not continue to candidate build unless Mode B passes exact bytes+hash.

#### P3. Index-32 recovery only after Mode-B PASS

If and only if Mode B passes:

Retry ordered index 32 once using:
- exact unchanged Dockerfile;
- exact unchanged source/task;
- `linux/amd64`;
- `--network=host`;
- the SAME generic empty-proxy / PyPI NO_PROXY transport settings proven in P2.

No:
- Dockerfile edits;
- package/version changes;
- PyPI mirror;
- wheelhouse;
- host wheel injection;
- TLS weakening;
- checksum bypass.

If the unchanged build succeeds:
- continue the full normal structural qualification for index 32;
- record the generic transport mode as `docker_proxy_bypass_v1`;
- from index 32 onward, use this exact same generic transport mode for ALL newly built training-screen candidates in this materialization phase;
- do not rebuild ranks 1–18.

If index 32 still fails on transport/integrity under the proven Mode-B path:
STOP and report the exact failure. Do not touch index 33.

If index 32 succeeds structurally:
- count it as the next training-screen rank;
- continue strict ordered traversal with the same generic transport mode until another blocker or the existing 48-window stop condition;
- all original model-free restrictions remain.

#### P4. Evidence

Create/update:
- `docs/69_FORMAL_V21_DOCKER_PROXY_PATH_RECOVERY.md`
- `docs/evidence/formal_v21/formal_v21_docker_proxy_path_recovery.json`

Seal:
- cache-prune metrics;
- P1 proxy provenance;
- Mode A and B exact bytes/hash/timing;
- whether Mode B passed;
- exact per-build proxy settings used;
- index32 result if authorized;
- whether index33+ were touched;
- scientific counters (must remain zero).

Allowed statuses for this recovery:
- `DOCKER_PROXY_BYPASS_INTEGRITY_PASS_INDEX32_STRUCTURAL_PASS`
- `BLOCKED_DOCKER_PROXY_BYPASS_INTEGRITY`
- `BLOCKED_DOCKER_PROXY_BYPASS_TRANSPORT`
- `BLOCKED_INDEX32_AFTER_PROXY_BYPASS_PASS`
- or the existing window-freeze statuses if the run proceeds beyond index32 under the proven generic transport.


### STORAGE RECOVERY AFTER `188048a3d133464c5f970f758bede62ad7fbe480`

Supervisor audit ACCEPTS:
- ordered index 32 = `STRUCTURALLY_QUALIFIED`, training-screen rank 19;
- ordered index 33 = `STRUCTURALLY_QUALIFIED`, training-screen rank 20;
- both retained server SIFs/hashes and full structural qualification evidence are accepted;
- ordered index 34+ remain untouched;
- all model/training/evaluation counters remain zero.

Current blocker:
- BuildKit cache was ~18.65 GB;
- approved full BuildKit prune reduced BuildKit cache to 0;
- macOS host free space nevertheless remained exactly `21,866,958,848` bytes;
- restart gate remains `26,843,545,600` bytes (25 GiB).

This pattern is consistent with Docker VM blocks having been freed internally but not yet punched/reclaimed from the host-side `Docker.raw` sparse image.

Docker's official Mac documentation provides a dedicated reclaim operation for this purpose:

```bash
docker run --privileged --pid=host docker/desktop-reclaim-space
```

This is authorized as an infrastructure-only reclaim step.

#### S1. Pre-reclaim evidence

Before running it:

- confirm no Formal-v2.1 candidate build/import is active;
- confirm no task-owned Docker container remains;
- record:
  - `df -B1 /` or macOS byte-equivalent;
  - `docker system df -v`;
  - `docker buildx du --builder desktop-linux`;
  - actual host allocation and apparent size of active `Docker.raw`, using e.g. `ls -klsh` and `du -k`;
  - active Docker.raw path.

Do NOT prune images, volumes, or containers.

#### S2. Official Docker Desktop host-space reclaim

Run exactly:

```bash
docker run --privileged --pid=host docker/desktop-reclaim-space
```

If the official helper image is not present locally, pulling this Docker-official helper image is allowed solely for the reclaim operation.

After completion:
- wait up to 2 minutes for sparse-image reclamation;
- re-record the same host/Docker.raw metrics;
- record reclaimed host bytes;
- remove ONLY the temporary `docker/desktop-reclaim-space` helper image if it was newly pulled for this task and is unused. Otherwise leave pre-existing Docker state untouched.

This operation must not delete:
- scientific SIFs/evidence;
- source files;
- Docker volumes;
- unrelated images;
- containers;
- prior experiment assets.

#### S3. Restart decision

If host free space >=25 GiB after reclaim:
- resume strict ordered traversal at ordered index 34;
- preserve ranks 1–20;
- use the already-proven generic transport `docker_proxy_bypass_v1`;
- continue the exact same model-free structural qualification contract;
- after every candidate, clean its local tar/image after server SIF/evidence verification;
- before every new candidate, require >=25 GiB host free space.

If host free space is <25 GiB:
- STOP `BLOCKED_LOCAL_STORAGE_AFTER_DOCKER_RECLAIM`;
- do not delete broader Docker/user data;
- do not lower the 25 GiB gate automatically;
- do not touch index 34.

#### S4. Recurring reclaim

During later traversal, if BuildKit cache is pruned but host free space does not return:
- this same official Docker Desktop reclaim command may be used again;
- record before/after metrics each time.

Do not use `docker system prune -a`.


### Generic infrastructure outage is NOT a candidate structural failure

Examples:
- Docker daemon unreachable;
- Buildx builder unhealthy before candidate build;
- generic relay/storage mount outage;
- generic Apptainer runtime unavailable;
- Git/code-sync integrity failure.

If such a generic outage occurs:
- PAUSE on the same ordered candidate;
- recover generic infrastructure only;
- retry that same candidate;
- do NOT skip it;
- if recovery cannot be established safely, STOP `BLOCKED_SCREEN_WINDOW_INFRA`.

### Candidate-specific structural failure

Only after generic infrastructure is healthy may a task be recorded as a real structural failure, e.g.:
- unchanged Dockerfile task build fails;
- task-specific offline import/content failure;
- pristine reward = 1;
- verifier task runtime fails;
- persistence/reset/teardown fails for that candidate.

Record and skip only genuine candidate-specific failures.

Do not repair them.

---

## 6. Exact structural qualification contract

For every newly attempted candidate:

### 6.1 Identity

Require exact ordered-universe match for:
- ordered index;
- task ID;
- order_key;
- task tree hash;
- instruction hash;
- task.toml hash;
- Dockerfile hash;
- tests tree hash;
- test.sh hash;
- source commit.

### 6.2 Local linux/amd64 build

On healthy Docker Desktop/Buildx:
- unchanged Dockerfile;
- target `linux/amd64`;
- lowercase internal Docker repository tag only;
- no task-specific build args/patches;
- export archive;
- record archive SHA256/bytes and image architecture.

Local network use is allowed only for unchanged Dockerfile base/dependency retrieval.

### 6.3 Relay/import

- relay archive + manifest unchanged;
- verify server SHA256/bytes;
- offline SIF import using validated project-owned Apptainer;
- `--ignore-subuid --fakeroot`;
- no server network;
- record SIF SHA256/bytes.

### 6.4 Student-phase verifier isolation

Fresh episode:

```bash
test ! -e /tests/test.sh
test ! -e /logs/verifier/reward.txt
```

Require rc=0.

### 6.5 Pristine verifier

Fresh episode, no task-solving action:
- call isolated `verify()` immediately;
- verifier runnable;
- numeric reward exactly 0.

Reward 1:
- `PRISTINE_ALREADY_SOLVED_OR_LEAKY`;
- candidate is not qualified.

### 6.6 Persistent episode

Fresh episode:
1. write neutral marker to `/tmp`;
2. separate step proves marker exists;
3. isolated verifier runs on same episode state;
4. post-verify `step()` fails closed;
5. teardown leaves zero owned instances.

### 6.7 Fresh reset

Fresh episode:
- previous marker absent;
- verifier files hidden;
- close cleanly.

Only full PASS becomes `STRUCTURALLY_QUALIFIED`.

---

## 7. Evidence ledger

Do not overwrite blind evidence.

Create a new append-only ledger:

`docs/evidence/formal_v21/formal_v21_training_screen_structural_ledger.jsonl`

For index 14, add a reuse entry referencing its already-sealed structural evidence and hashes.

For each new attempted candidate record:
- ordered index / order key / identity hashes;
- infrastructure preflight status;
- build result;
- archive hash/bytes;
- import result;
- SIF hash/bytes;
- isolation result;
- pristine verifier result;
- persistence/reset/teardown;
- final structural status;
- normalized genuine failure class if any;
- model_calls=0;
- optimizer_updates=0.

Infrastructure retries must be recorded separately and must not be counted as candidate failures.

---

## 8. Freeze the complete 48-task window BEFORE model screening

Once rank 48 is reached, create:

`docs/evidence/formal_v21/formal_v21_training_screen_window_frozen.json`

The manifest must include exactly 48 entries in training-screen rank order.

For each entry include:
- training-screen rank 1..48;
- frozen ordered index;
- task ID;
- order_key;
- all task hashes;
- structural evidence hash;
- SIF hash/bytes/path or deterministic regeneration provenance;
- pristine reward=0 assertion;
- verifier isolation assertion;
- target-model screening count=0.

Top-level include:
- ordered-universe commit/hash;
- corrected blind manifest commit/path/hash;
- first post-blind ordered index = 14;
- structurally attempted indices;
- genuine structural failure indices/classes;
- infrastructure retry indices/events;
- final rank-48 ordered index;
- count = 48;
- Qwen/model rollouts before freeze = 0;
- critic/teacher/guideline = 0;
- optimizer/backward = 0;
- evaluation = 0.

Commit and push this manifest **before any target-model screening**.

No model call may happen in the same execution before the freeze commit is successfully pushed.

---

## 9. Report

Create:

`docs/64_FORMAL_V21_TRAINING_SCREEN_WINDOW_FREEZE.md`

Report:

- index 14 reused as rank 1;
- traversal start index;
- number of newly attempted candidates;
- genuine structural failures;
- infrastructure interruptions/retries;
- 48 qualified ranks;
- final ordered index consumed;
- total retained SIF bytes for the 48-window;
- server free space before/after;
- projected headroom relative to the 383,982,454,448-byte pre-training gate;
- model/reward/optimizer counters all zero.

Do not claim training-task qualification yet.
These are only the frozen candidates that will later receive 8 Qwen screening rollouts each.

---

## 10. Storage policy

Current phase may temporarily require significant task-image storage.

### 10.1 Server-side safety

Before every new server import:
- measure `df -B1 /mnt/data`;
- maintain emergency floor of 60 GB.

Immediately after successful SIF import + sealed integrity evidence:
- relay archive may be deleted if exact archive hash/bytes and SIF hash/bytes are already sealed.

### 10.2 LOCAL MAC STORAGE IS EPHEMERAL — CLEAN AFTER EVERY CANDIDATE

The user's Mac must NOT accumulate the full 48-candidate image/archive set.

For each candidate, once ALL of the following are true:

1. local archive SHA256 + byte size were recorded;
2. server received the archive and server SHA256/bytes exactly match local;
3. server SIF import succeeded;
4. SIF SHA256/bytes were recorded;
5. structural qualification result/evidence for that candidate is sealed locally and queued/committed as required;

then immediately delete **only that candidate's local bulky artifacts**:

- exported local `.tar` archive;
- exact Docker image/tag created for that candidate;
- candidate-specific temporary build/output directory if no longer needed.

Retain locally only:
- source checkout;
- compact manifests/logs/hashes;
- Git working tree;
- any still-in-flight candidate artifact not yet verified on server.

Do NOT wait until all 48 candidates are finished before local cleanup.

Do NOT run broad destructive cleanup such as:
- `docker system prune -a`;
- deleting all Docker Desktop data;
- removing unrelated images/build caches;
- deleting other projects' files.

Exact candidate-image removal is allowed, e.g. `docker image rm <exact-formal-v21-tag>`.

Before and after every candidate cleanup, record:
- local free disk bytes;
- exact paths/tags deleted;
- assertion that server archive hash had matched and SIF/evidence was already sealed.

If Docker BuildKit cache itself grows enough to threaten local disk:
- run `docker system df` / equivalent read-only inspection;
- STOP and report `BLOCKED_LOCAL_STORAGE_CACHE` rather than globally pruning shared cache without explicit user approval.

A Quark/cloud backup is OPTIONAL and is not required for scientific validity. The canonical long-term evidence is:
- pinned source commit + task hashes in GitHub;
- archive/SIF SHA256 + sizes in GitHub evidence;
- retained server SIF for currently needed blind/screen tasks;
- deterministic regeneration provenance.

Do not upload every large candidate archive to Quark unless the user separately requests that redundancy.


Retain through screening:
- all 48 training-screen SIFs when feasible;
- all final blind SIFs;
- compact structural evidence.

If retaining the next candidate SIF would threaten safe completion:
- STOP `BLOCKED_SCREEN_WINDOW_STORAGE`;
- do not change the 48-window definition;
- do not start model screening;
- return for Supervisor storage-plan review.

Do not delete prior scientific experiment assets.

The 383,982,454,448-byte gate is a required pre-training gate, not necessarily a per-candidate materialization floor; however the report must estimate whether post-screen cleanup can restore enough space for training.

---

## 11. Allowed final statuses

### `TRAIN_SCREEN_WINDOW_FROZEN`

Only if:
- index 14 is rank 1;
- exactly 48 structurally-qualified candidates are frozen in order;
- window manifest committed/pushed;
- zero non-DEV target-model rollouts;
- zero screening outcomes observed.

### `BLOCKED_SCREEN_WINDOW_INFRA`

Generic infrastructure cannot be recovered without skipping an unresolved ordered candidate.

### `BLOCKED_SCREEN_WINDOW_STORAGE`

Safe materialization cannot continue under storage constraints.

### `BLOCKED_SCREEN_WINDOW_POOL`

Ordered universe is exhausted before 48 qualified candidates.

### `BLOCKED_HOST_PYPI_TRANSPORT`

Official PyPI retrieval on the macOS host cannot complete reliably even with the revised completeness-first gate; index 32 remains unresolved and index 33+ must remain untouched.

### `BLOCKED_HOST_PYPI_INTEGRITY`

A COMPLETE official-size artifact was obtained from the official PyPI URL but its SHA256 did not match official PyPI metadata. Fail closed immediately; do not use the artifact and do not touch index 33.

### `BLOCKED_SCREEN_WINDOW_NETWORK_ROUTE`

Host-side official PyPI is healthy, but the approved Docker host-network route is unsupported or remains unstable; index 32 remains unresolved and index 33+ must remain untouched.

### `BLOCKED_SCREEN_WINDOW_PYPI_TRANSPORT`

Historical status for the exhausted default Docker-network recovery attempts. Do not use it as a task failure.

### `BLOCKED_EXTERNAL_DOCKER_RELOCATION`

Docker Desktop relocation to the external SSD cannot be verified or is not stable enough to resume index 32.

### `BLOCKED_LOCAL_STORAGE_AFTER_DOCKER_RECLAIM`

Official Docker Desktop sparse-image reclaim completed but host free space remains below the 25 GiB restart gate. Do not broaden deletion scope or touch the next ordered candidate.

### `BLOCKED_ENGINEERING_GATE`

Unexpected source/hash/evidence integrity issue.

---

## 12. Supervisor stop

Even on `TRAIN_SCREEN_WINDOW_FROZEN`, STOP.

Do NOT:
- run Qwen screening;
- apply the 2/8..6/8 qualification threshold;
- select the six training tasks;
- generate formal privileged guidelines;
- instantiate optimizer;
- train;
- evaluate blind tasks.

The next Supervisor task will run the **frozen 48 × 8 Qwen screening** and then mechanically choose the first six candidates with success count 2..6 in frozen screen rank order.

---

## 13. Completion format

```text
Formal v2.1 training-screen window freeze complete.

Commit: <sha>
Overall: TRAIN_SCREEN_WINDOW_FROZEN / BLOCKED_SCREEN_WINDOW_INFRA / BLOCKED_SCREEN_WINDOW_STORAGE / BLOCKED_SCREEN_WINDOW_POOL / BLOCKED_ENGINEERING_GATE
Corrected blind manifest: e752416a63a3d0ab6c791a895e6f8416109fdb3b
Training-screen rank 1: ordered index 14 / tcpdump_permission_denied_interface_hard
Traversal resumed at ordered index: 15
New candidates structurally attempted: ...
Genuine structural failures: ...
Infrastructure retries: ...
Total structurally-qualified in window: 48
Rank-48 ordered index: ...
Non-DEV Qwen rollouts before window freeze: 0
Screening outcomes observed: 0
Optimizer updates: 0
Formal evaluation trajectories: 0
Retained 48-window SIF bytes: ...
Server free before: ...
Server free after: ...
Projected pre-training headroom after screening cleanup: ...
Report: docs/64_FORMAL_V21_TRAINING_SCREEN_WINDOW_FREEZE.md
Window manifest: docs/evidence/formal_v21/formal_v21_training_screen_window_frozen.json
```

---

## 14. Append-only engineering amendment — local host diagnostic scratch

The external SSD was not mounted when Phase N1 was resumed. For the bounded host-side
PyPI transport diagnostic only, diagnostic files may therefore be written sequentially
under:

`/tmp/formal_v21_local_work/network_diag/`

This is an infrastructure/storage-path substitution and does not change the scientific
protocol, candidate identity, Dockerfile, package versions, package index, TLS behavior,
or build semantics. The following constraints remain mandatory:

- download only the exact official PyPI artifact URL;
- retain at most one diagnostic wheel at a time;
- record bytes, elapsed time, throughput, SHA256, and comparison with official metadata;
- delete each diagnostic copy immediately after recording its result;
- require local free space >= 25 GiB before any retry or Docker build;
- do not create a wheelhouse, inject a wheel, or use the diagnostic file in a build;
- if local free space drops below 25 GiB, stop and report the storage blocker.

This amendment applies only while the external SSD is unavailable and only to Phase N1
diagnostics. Large build outputs remain subject to the existing storage policy.
