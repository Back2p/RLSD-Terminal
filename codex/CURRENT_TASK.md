# CURRENT TASK — Formal v2.1 TermiGen Persistent Multi-Turn Adapter Smoke (NO MODEL / NO TRAINING)

> Canonical Supervisor instruction after `6e0c427065cc85660f955aedc36293c490901c8e`.
> One real offline TermiGen SIF has passed build -> relay -> offline import -> shell -> verifier -> teardown.
> Do **not** build more task images yet. The next gate is whether one persistent TermiGen episode can support real multi-turn agent semantics and clean reset.

## Frozen runtime asset

Reuse only the already-consumed DEV task:

- task ID: `R_package_dependency_missing_medium`
- TermiGen source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- SIF:
  `/mnt/data/ywj/formal_v21_runtime/import/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.sif`
- SIF SHA256:
  `3ada442106af3eeffd0003b0544a81214d0c852a6b8722a54f748e4bc9df0bfa`
- frozen tests:
  `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local/environments_harbor/R_package_dependency_missing_medium/tests`
- project-owned Apptainer 1.5.3 path: use the exact working binary already recorded by the canary evidence.

Do not consume any new DEV or confirmatory identity.

## Why this gate exists

The previous canary proves an isolated command and verifier can execute. It does **not** prove that separate agent turns share one mutable environment state.

A valid terminal-agent episode must satisfy:

```text
reset/start episode
  -> action turn 1 changes/observes state
  -> action turn 2 sees turn-1 mutation
  -> action turn 3 sees same episode state
  -> final verifier runs against that same state
  -> teardown
  -> reset starts a clean state with prior mutation gone
```

If state does not persist across turns, the environment is not usable for ReAct/SkyRL rollout even though the one-shot runtime canary passed.

---

## Goal

Implement and validate one generic project-owned TermiGen SIF environment primitive that provides:

- `reset/start`;
- persistent multi-turn shell `step(command)`;
- stdout/stderr/return-code observation capture;
- final verifier/reward execution in the same episode state;
- clean `close/teardown`;
- fresh reset isolation;
- ordered action/observation trace suitable for later mapping into existing `terminal_rlsd.provenance`.

This gate uses scripted shell commands only.

NO model inference is authorized.

---

## Hard prohibitions

- NO Qwen3-8B rollout;
- NO target-model reward screening;
- NO Hindsight critic;
- NO RLSD teacher forward;
- NO optimizer update / training / formal evaluation;
- NO new task identity;
- NO new image build/relay;
- NO Dockerfile/test/task semantic edit;
- NO server network access;
- NO use/modification of another user's processes/files;
- NO modification of the existing dirty server checkout;
- NO deletion of prior experiment/runtime assets.

Use only project-owned paths under `/mnt/data/ywj`.

---

## Phase 0 — Preflight and code sync

1. Verify Git evidence commit:
   `6e0c427065cc85660f955aedc36293c490901c8e`.

2. Verify SIF exists and SHA256 matches the frozen value.

3. Verify source commit/tests still match the previously recorded identities.

4. Record:
   ```bash
   df -B1 /mnt/data
   ```

5. The server Git remote currently cannot authenticate. Do not touch the old dirty checkout.
   Use the established **complete Git bundle -> separate project-owned checkout** method for any new code needed by this task.
   Record bundle HEAD and code hashes used for execution.

---

## Phase 1 — Implement the minimal persistent environment adapter

Add a small generic module, preferably:

`src/terminal_rlsd/termigen_env.py`

The implementation must be independent of model/Ray/CUDA logic.

Recommended API shape (names may vary slightly if repo conventions require):

```python
class TermiGenSifEnv:
    def reset(self) -> ...
    def step(self, command: str, timeout_s: float | None = None) -> StepResult
    def verify(self) -> VerifyResult
    def close(self) -> None
```

A step result must retain at least:

- ordered turn index;
- exact environment action text;
- stdout;
- stderr;
- exit code;
- timeout flag;
- bounded observation text;
- timestamps/duration if convenient.

The episode object must retain:

- task ID;
- session/episode ID;
- ordered action texts;
- ordered observation texts;
- terminal verifier reward/result;
- termination reason;
- runtime provenance (SIF hash/source commit).

### Persistent state requirement

Preferred mechanism: one project-owned persistent Apptainer instance/session for the whole episode, with writable tmpfs/overlay semantics that remain alive across multiple `step()` calls.

Do **not** implement `step()` as unrelated fresh `apptainer exec --writable-tmpfs` invocations if mutations disappear between turns.

If Apptainer `instance start` is the viable mechanism, use a unique project-owned instance name and ensure:
- frozen tests are bound read-only;
- episode verifier logs are bound to an episode-specific project-owned host directory;
- no global/server state is modified;
- instance is always stopped in `close()` / failure cleanup.

If the preferred persistent-instance primitive is impossible under the current user-space runtime, stop with `BLOCKED_PERSISTENT_EPISODE_RUNTIME`; do not silently emulate persistence in host files.

---

## Phase 2 — Unit tests without real SIF

Add focused tests for adapter logic that do not require the real server runtime, including at minimum:

1. command/result ordering;
2. stdout + stderr + return-code capture contract;
3. timeout/error representation;
4. idempotent cleanup;
5. invalid lifecycle calls fail clearly (e.g. step before reset);
6. episode trace has one action + one observation record per turn.

Do not rewrite existing RLSD credit/provenance formulas.

Existing tests for `terminal_rlsd.provenance` must remain passing.

---

## Phase 3 — Real multi-turn server smoke on the existing DEV SIF

Use exactly one fresh episode.

Run deterministic scripted actions that do not solve the task.

Required semantics:

### Turn 1 — basic shell/environment observation
Example:
```bash
pwd
```

Require:
- command executes;
- observation captured;
- rc recorded.

### Turn 2 — create an episode-local marker
Use a neutral path such as:
```bash
printf 'termigen-adapter-smoke\n' > /tmp/termigen_adapter_smoke_marker
cat /tmp/termigen_adapter_smoke_marker
```

Require exact marker observed.

### Turn 3 — prove persistence across turns
Run a separate `step()`:
```bash
test -f /tmp/termigen_adapter_smoke_marker && cat /tmp/termigen_adapter_smoke_marker
```

Require:
- rc = 0;
- same marker visible.

This is the critical persistence assertion.

### Final verifier in SAME episode

Without resetting/stopping the instance first, run the frozen verifier via the adapter:

`/bin/bash /tests/test.sh`

Require:
- verifier actually runs;
- numeric reward file is produced;
- expected pristine/non-solving reward remains `0`.

The smoke marker must not be interpreted as a task solution.

### Teardown

Close/stop the episode and verify no adapter-owned Apptainer instance/process remains.

---

## Phase 4 — Fresh reset isolation

Start a second fresh episode with the same SIF.

First action:

```bash
test ! -e /tmp/termigen_adapter_smoke_marker
```

Require rc = 0.

This proves reset isolation rather than accidental host persistence.

Optionally run `pwd` as a second harmless action.

Run verifier again only if needed to establish reset correctness; do not inspect any target-model outcome.

Close cleanly.

---

## Phase 5 — Provenance bridge contract

Do **not** invoke a model/tokenizer.

Instead prove the environment adapter exposes exactly the ordered text fields required by the existing provenance layer:

- `environment_action_texts`;
- `observation_texts`;
- turn count/order;
- terminal reward;
- termination reason.

Add a small pure-code bridge/helper or contract test showing that, when flattened token IDs/loss mask are later supplied by the SkyRL rollout layer, these text fields can be passed into existing:

`build_trajectory_provenance(...)`

without changing:
- action-token ownership;
- observation masking;
- RLSD formulas;
- Hindsight formulas.

A synthetic token-ID fixture is acceptable **only as an interface/unit test**.
Do not claim this validates real tokenizer alignment.

Explicitly distinguish:

- **validated now:** runtime turn ordering/state/reset/text trace;
- **already unit-tested:** provenance action/observation mask invariants;
- **not yet validated:** real Qwen/SkyRL tokenizer flattening and model rollout integration.

---

## Phase 6 — Evidence

Create:

`docs/58_FORMAL_V21_TERMIGEN_PERSISTENT_ADAPTER_SMOKE.md`

Create compact evidence:

- `docs/evidence/formal_v21/termigen_adapter_smoke.json`

Record:

- source/SIF identities and SHA256;
- code/bundle execution HEAD;
- Apptainer version;
- persistent-runtime mechanism;
- episode 1 ID;
- per-turn command/rc and observation hashes or bounded text;
- persistence assertion;
- verifier rc + reward.txt;
- teardown;
- episode 2 ID;
- reset-marker absence assertion;
- remaining adapter-owned instances/processes = 0;
- unit test results;
- existing RLSD/provenance regression test results;
- server free space before/after;
- server network used = false;
- target-model rollouts = 0;
- critic/teacher forwards = 0;
- optimizer updates = 0;
- new identities consumed = 0.

Do not commit huge runtime logs; commit compact hashes/excerpts only.

---

## Pass/fail gate

Return exactly one:

### `TERMIGEN_ADAPTER_SMOKE_PASS`

Only if all of these pass:

- persistent episode starts;
- >=3 scripted turns execute;
- turn-2 mutation is visible in turn 3;
- verifier executes in the same episode state and writes valid numeric reward;
- episode teardown leaves no owned instance;
- second reset does not contain prior marker;
- adapter unit tests pass;
- existing terminal RLSD/provenance tests still pass.

### `BLOCKED_PERSISTENT_EPISODE_RUNTIME`

SIF works one-shot but no safe persistent mutable episode can be maintained under the current user-space Apptainer primitive.

### `BLOCKED_ADAPTER_IMPLEMENTATION`

Runtime primitive is viable but adapter/tests have a reproducible implementation failure.

### `BLOCKED_ENGINEERING_GATE`

Unexpected SIF/source/storage/code-sync/process-integrity problem.

---

## Supervisor stop condition

Even on `TERMIGEN_ADAPTER_SMOKE_PASS`, STOP.

Do not:

- build additional TermiGen images;
- run Qwen3-8B;
- do reward screening;
- choose confirmatory tasks;
- generate privileged guidelines;
- integrate Hindsight/teacher inference into a real rollout;
- start Formal v2.1 training.

The Supervisor will review this smoke and then decide the Formal-v2.1 data/materialization and arm design.

## Completion format

```text
Formal v2.1 TermiGen persistent adapter smoke complete.

Commit: <sha>
Overall: TERMIGEN_ADAPTER_SMOKE_PASS / BLOCKED_PERSISTENT_EPISODE_RUNTIME / BLOCKED_ADAPTER_IMPLEMENTATION / BLOCKED_ENGINEERING_GATE
DEV task: R_package_dependency_missing_medium
SIF SHA256 match: PASS/FAIL
Persistent runtime mechanism: ...
Episode 1 start: PASS/FAIL
Turn count: ...
Cross-turn marker persistence: PASS/FAIL
Same-episode verifier runnable: PASS/FAIL
Same-episode reward.txt: 0/1/NOT_RUN
Episode 1 teardown: PASS/FAIL
Episode 2 reset: PASS/FAIL
Prior marker absent after reset: PASS/FAIL
Adapter unit tests: PASS/FAIL
Existing RLSD/provenance regression tests: PASS/FAIL
Server network used: NO
Target-model rollouts: 0
Critic/teacher forwards: 0
Optimizer updates: 0
New identities consumed: 0
Files deleted from prior experiments: NONE
Free before: ...
Free after: ...
Report: docs/58_FORMAL_V21_TERMIGEN_PERSISTENT_ADAPTER_SMOKE.md
```
