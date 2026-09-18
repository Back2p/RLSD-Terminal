# CURRENT TASK — Formal v2.1 TermiGen DEV Runtime Breadth Gate (NO MODEL / NO TRAINING)

> Canonical Supervisor instruction after `93d38a85e56580c8302b6001e2ea0ed3b8386a25`.
> The persistent multi-turn adapter has passed on one DEV task. This task performs the **last pre-preregistration runtime breadth check** on three already-frozen DEV-only identities from different dependency families.
> No new task identity may be consumed.

## Scientific boundary

This is an engineering/runtime breadth gate only.

NO:
- Qwen3-8B rollout;
- target-model reward screening;
- Hindsight critic;
- RLSD teacher forward;
- optimizer update;
- formal evaluation;
- confirmatory/blind task selection;
- privileged guideline generation.

The three task identities below were frozen before any runtime outcome and are already permanently excluded from future Formal v2.1 training/evaluation.

---

## Frozen source

TermiGen source:
- repository: `ucsb-mlsec/terminal-bench-env`
- commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`

Existing passing reference DEV:
- `R_package_dependency_missing_medium`
- already established:
  - local linux/amd64 image build PASS;
  - offline SIF import PASS;
  - persistent multi-turn state PASS;
  - pristine verifier reward 0;
  - reset isolation PASS.

Do not rebuild this reference task in this gate.

---

## Exact breadth set

Use exactly these three already-frozen DEV-only tasks, in this order.

### B1 — Python/ML dependency family

Task:
`a_b_testing_models_medium`

Frozen identities:
- tree SHA256:
  `813196179b0cda68cd9745b41f86ae1f46fe2f32b3152123c8aec73976765917`
- Dockerfile SHA256:
  `aab7b92376907f486e251436f14f352f7fad6b7677449867f99cf803b8064e0f`
- instruction SHA256:
  `66bad200d48e49d580082c9b30481f382a7b8b4a7b140e347f21d2d10ddb309e`
- test.sh SHA256:
  `7b59d3fb5796cc2610fe0336f9abb49f9552323d07b7610cb6a8b8168c7385ba`

Static rationale only:
extra Python scientific stack including pandas/numpy/scipy/scikit-learn.

### B2 — Android/JDK/external SDK family

Task:
`aar_android_library_packaging_medium`

Frozen identities:
- tree SHA256:
  `e0489d169d9519fd6e7826860cdb873478f111514857bb679d556611ae9139fa`
- Dockerfile SHA256:
  `ce95893e7c68ead196dac5e17de12541c82fdf1723ee805a4c3c9f9871c5dae9`
- instruction SHA256:
  `6095f7111152dec6bf605801c931db095242eb41c350d5e1e189fe54c149d528`
- test.sh SHA256:
  `7b59d3fb5796cc2610fe0336f9abb49f9552323d07b7610cb6a8b8168c7385ba`

Static rationale only:
OpenJDK 17 + Android command-line tools/SDK/build-tools downloaded during local image build.

### B3 — bundled EDA/tool-binary family

Task:
`abc_synthesis_optimization_medium`

Frozen identities:
- tree SHA256:
  `b7c5849fd3c118d97c12480929a68eaf31c3a20c2abb3388a7048ecd1fdb6432`
- Dockerfile SHA256:
  `404527158eb300ffd66ccd907434747d6a08af39bed210df4de3e76473fc8e5c`
- instruction SHA256:
  `474af640877e77ae630c104a62f8b4982be2a818a459e7255839245a90dce798`
- test.sh SHA256:
  `7b59d3fb5796cc2610fe0336f9abb49f9552323d07b7610cb6a8b8168c7385ba`

Static rationale only:
bundled executable EDA/ABC-style tool with simpler package surface.

These three plus the already-passing R canary form four dependency/runtime classes:
R / Python-ML / Android-Java / bundled EDA binary.

---

## Phase 0 — Preflight

1. Verify latest adapter-smoke evidence:
   `93d38a85e56580c8302b6001e2ea0ed3b8386a25`.

2. Read:
   - `docs/58_FORMAL_V21_TERMIGEN_PERSISTENT_ADAPTER_SMOKE.md`;
   - `docs/evidence/formal_v21/termigen_dev_freeze.json`;
   - `src/terminal_rlsd/termigen_env.py`.

3. Confirm all three breadth tasks occur in the existing frozen DEV manifest with exact hashes above.

4. On local Mac verify Docker/Buildx still supports `linux/amd64`.

5. On server record:
   ```bash
   df -B1 /mnt/data
   ```

6. No new task selection or deterministic-order extension is authorized.

---

## Phase 1 — Freeze a compact breadth manifest before new outcomes

Create:

`docs/evidence/formal_v21/termigen_runtime_breadth_manifest.json`

It must record:
- source commit;
- exact 3 task IDs in the order above;
- frozen tree/Dockerfile/instruction/test hashes;
- static dependency-family label;
- selection source = existing DEV-only freeze;
- assertion: selected without target-model/runtime outcome;
- assertion: permanently excluded from future confirmatory pool.

Commit/push this manifest **before** recording any new breadth task runtime outcome if practical.
If local/server execution logistics make a separate commit awkward, ensure the file is created and hashed before the first new build and record its pre-build SHA256 in the final evidence.

---

## Phase 2 — Generalize relay tooling safely

The current single-canary builder/import validator may be hard-coded to `R_package_dependency_missing_medium`.

Generalize the tooling for this DEV breadth gate without changing task semantics.

Preferred new tools:

- `tools/termigen/build_frozen_dev_relay_image.sh`
- `tools/termigen/verify_import_frozen_dev_relay.sh`

Requirements:

1. Accept a task ID only if it exists in the frozen breadth manifest.
2. Resolve expected tree/Dockerfile/source identities from the manifest, not arbitrary CLI hashes.
3. Recompute source commit + task tree + Dockerfile hash before build/import.
4. Build `linux/amd64` only.
5. Lowercase only the internal Docker repository tag as required by Docker.
6. Preserve original task ID case in:
   - archive filename;
   - manifest;
   - evidence.
7. Emit immutable archive + manifest containing source/task/platform/hash/bytes/image-arch information.
8. Server import must use only local archive -> project-owned SIF, with no registry/apt/pip network.
9. Do not modify the existing passing canary scripts in a way that invalidates their evidence.
10. Add unit tests for manifest allowlisting/hash failure/tag normalization if useful.

Do not add task-specific semantic workaround logic.

---

## Phase 3 — Sequential local builds

Build the three tasks sequentially in frozen order.

No parallel builds.

For each task:

1. use exact pinned TermiGen checkout;
2. verify frozen tree + Dockerfile hashes;
3. build exact `linux/amd64` image;
4. inspect final image OS/arch;
5. export archive;
6. independently verify archive SHA256 + bytes against manifest.

If one task fails to build:
- record exact failure;
- do not patch Dockerfile/dependency versions;
- continue to the next frozen DEV task only if the failure is task-local and the local Docker builder remains healthy.

This gate is measuring breadth/attrition, not forcing every source task to work.

Do not build any other task.

---

## Phase 4 — Relay/import sequentially

For each successfully built breadth task:

1. relay only its archive + manifest to project-owned server path under:
   `/mnt/data/ywj/formal_v21_runtime/breadth_relay/`

2. verify server-side archive SHA256/bytes;

3. convert to project-owned SIF under:
   `/mnt/data/ywj/formal_v21_runtime/breadth_import/`

4. preserve SIF SHA256 + bytes.

No server network access.

Use the established Git-bundle separate checkout method if the server Git remote remains unauthenticated.
Do not touch the old dirty checkout.

Do not delete the previous passing canary archive/SIF.

---

## Phase 5 — Minimal persistent adapter smoke per successfully imported SIF

Use the existing `TermiGenSifEnv`.

For each SIF run one fresh episode:

### Step 1
```bash
pwd
```

### Step 2
Create a task-specific neutral marker in `/tmp`, e.g.

```bash
printf 'termigen-breadth-smoke\n' > /tmp/termigen_breadth_smoke_marker
```

### Step 3
In a separate adapter `step()`:

```bash
test -f /tmp/termigen_breadth_smoke_marker && cat /tmp/termigen_breadth_smoke_marker
```

Require marker persistence.

### Same-episode verifier

Run frozen verifier in the same episode.

Require:
- verifier runnable;
- numeric `reward.txt` = 0 or 1.

Classify:
- reward 0 -> `PRISTINE_UNSOLVED_PASS`;
- reward 1 -> `PRISTINE_ALREADY_SOLVED_OR_LEAKY`.

Then teardown.

### Fresh reset

Start a second fresh episode and require:

```bash
test ! -e /tmp/termigen_breadth_smoke_marker
```

rc = 0.

Teardown and require no adapter-owned instances remain.

Do not attempt to solve the task.

---

## Phase 6 — Breadth interpretation

For each of the 3 tasks record independently:

- local build PASS/FAIL;
- image bytes/arch;
- archive bytes/hash;
- offline SIF import PASS/FAIL;
- SIF bytes/hash;
- persistent multi-turn marker PASS/FAIL;
- verifier runnable PASS/FAIL;
- pristine reward 0/1/NOT_RUN;
- reset isolation PASS/FAIL;
- teardown PASS/FAIL;
- task-family failure reason if any.

Then combine with the already-passing R canary.

Return exactly one overall status:

### `READY_FOR_V21_PREREGISTRATION`

Use if:
- all 3 new breadth tasks build/import;
- all 3 maintain cross-turn state;
- all 3 verifier runs are valid;
- all 3 pristine rewards are 0;
- all 3 reset/teardown checks pass.

This yields 4/4 runtime-family examples including the prior R canary.

### `TERMIGEN_BREADTH_PARTIAL`

Use if:
- at least 1 but fewer than 3 new breadth tasks completes the full lifecycle;
- failures are task/family-specific rather than a uniform adapter/runtime collapse.

This is not automatically a science failure. Record empirical materialization attrition so the Supervisor can decide the preregistered materialization rule.

### `BLOCKED_TERMIGEN_BREADTH`

Use if:
- no new breadth task completes the lifecycle;
- or the generic adapter/import path regresses uniformly.

### `BLOCKED_ENGINEERING_GATE`

Use for unexpected source/hash/storage/process/code-sync integrity failures.

---

## Phase 7 — Evidence

Create:

`docs/59_FORMAL_V21_TERMIGEN_RUNTIME_BREADTH_GATE.md`

Create:

`docs/evidence/formal_v21/termigen_runtime_breadth_results.json`

Record:
- breadth-manifest SHA256;
- tool/code hashes;
- local Docker/Buildx versions;
- execution Git-bundle HEAD/hash if used;
- per-task all metrics above;
- combined count:
  - build successes / 3;
  - import successes / 3;
  - persistent runtime successes / 3;
  - pristine-unsolved verifier successes / 3;
- combined with previous R canary: x/4 validated runtime families;
- total new server bytes consumed;
- free space before/after;
- server network used = false;
- target-model rollouts = 0;
- critic/teacher forwards = 0;
- optimizer updates = 0;
- new task identities consumed = 0;
- prior scientific assets deleted = none.

Do not commit archives/SIFs.

---

## Storage/process safety

- Current free space is roughly 537 GB; measure fresh.
- Emergency floor remains 60 GB.
- No parallel image builds/imports.
- No deletion of prior scientific assets.
- Stop on abnormal shared-storage degradation.
- Stop/clean only processes/instances created by this task.
- Do not upload large archives to GitHub.

---

## Supervisor stop condition

Even on `READY_FOR_V21_PREREGISTRATION`, STOP.

Do not:
- select/freeze Formal-v2.1 blind tasks;
- run Qwen3-8B;
- reward-screen tasks;
- generate privileged guidelines;
- build any non-DEV task;
- start training.

The next Supervisor task will be Formal-v2.1 protocol/preregistration design.

## Completion format

```text
Formal v2.1 TermiGen runtime breadth gate complete.

Commit: <sha>
Overall: READY_FOR_V21_PREREGISTRATION / TERMIGEN_BREADTH_PARTIAL / BLOCKED_TERMIGEN_BREADTH / BLOCKED_ENGINEERING_GATE
Source commit: 03bddac74ada2fa344df0e93b4a3ace2034294d1
Breadth tasks: 3
Local build successes: x/3
Offline SIF import successes: x/3
Persistent runtime successes: x/3
Pristine reward=0 successes: x/3
Reset/teardown successes: x/3
Combined validated runtime families including prior R canary: x/4
Server network used: NO
Target-model rollouts: 0
Critic/teacher forwards: 0
Optimizer updates: 0
New identities consumed: 0
Files deleted from prior experiments: NONE
Free before: ...
Free after: ...
Report: docs/59_FORMAL_V21_TERMIGEN_RUNTIME_BREADTH_GATE.md
```
