# CURRENT TASK — Formal v2.1 TermiGen Source Contract + DEV Runtime Audit (NO TRAINING)

> Canonical Supervisor instruction for Codex. Run `git pull origin main`, read this file, and execute exactly as written. Do not broaden scope. **No target-model reward screening or Formal-v2.1 training is authorized.**

## Context

The prior GitHub-native staging attempt was blocked only by lab-server network access:

- blocked record commit: `3c1b5e75327642193b006fd2e1db5fc0ad117ee6`
- report: `docs/52_FORMAL_V21_GITHUB_NATIVE_SOURCE_AUDIT.md`

The source has now been staged by a project-owned local relay and verified on the server:

- repository: `ucsb-mlsec/terminal-bench-env`
- pinned commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- server path: `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local/`
- file count: `31,213`
- Harbor task directories: `3,567`
- total bytes: `909,695,584`
- commit identity verified: YES
- `git fsck`: PASS
- local/server ZIP SHA256: matching
- no Hugging Face dependency
- no target-model reward/training/evaluation occurred

Do **not** fetch/clone the source again from the network. Use the verified server copy above as the immutable source for this task.

The scientific method under consideration remains:

`Hindsight-turn` vs `Hindsight-turn + RLSD token refinement`

This task is only a source/runtime feasibility audit. It does not create the Formal-v2.1 confirmatory protocol.

---

## Hard prohibitions

Throughout this task:

- NO Qwen3-8B target-policy rollout;
- NO target-model reward screening;
- NO Formal-v2.1 training;
- NO optimizer update;
- NO confirmatory blind identity selection;
- NO confirmatory training-task selection;
- NO Hindsight critic execution on target trajectories;
- NO RLSD teacher forward;
- NO outcome-driven task filtering;
- NO adaptive task generation;
- NO task-specific content repair;
- NO modification/deletion of Task16, Formal-v1, Formal-v2, fourway, or historical scientific assets;
- NO Hugging Face access attempt;
- NO re-download of TermiGen from GitHub;
- NO switch to rLLM as trainer.

Small DEV-only environment executions are allowed solely for source/runtime validation. Every DEV task touched becomes permanently excluded from later confirmatory Formal-v2.1 use.

---

## Phase 0 — Verify the relayed immutable source

1. Pull `origin/main` and verify commit `3c1b5e75327642193b006fd2e1db5fc0ad117ee6` is present.
2. Use exactly:
   `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local/`
3. Verify, without network access:
   - `git rev-parse HEAD == 03bddac74ada2fa344df0e93b4a3ace2034294d1`;
   - repository integrity / `git fsck` passes;
   - regular-file count = 31,213 or explain any deterministic counting-method difference;
   - top-level Harbor task dirs = 3,567;
   - total source bytes ≈ 909,695,584, recording exact fresh measurement;
   - `termigen_env.zip` SHA256 matches the already relayed/verified value recorded on server.
4. Record fresh `df -B1 /mnt/data`.
5. Confirm no project-owned target training/eval process is running.

If commit/integrity drift is found: `BLOCKED_SOURCE_INTEGRITY` and STOP.

Create/update append-only evidence:
`docs/evidence/formal_v21/termigen_source_stage_manifest_v2.json`

Do not rewrite the old blocked network-access record.

---

## Phase 1 — Full source-contract audit

Audit all top-level:
`environments_harbor/<task>/`

For every task, count and record existence/hashes where appropriate for:

- `instruction.md`
- `task.toml`
- `environment/Dockerfile`
- other environment payload files
- `tests/test.sh`
- verifier/test implementation files
- any shipped reference solution / oracle / gold patch / successful trajectory / witness artifact

Also inspect the pinned `termigen_env.zip` file listing/metadata to determine whether the TerminalBench-format copy includes any additional reference/oracle assets not present in Harbor format.

Explicitly distinguish:

1. verifier/test exists;
2. upstream task is described as verified;
3. executable reference/witness is shipped;
4. successful trajectory is shipped;
5. no witness is available.

Do not infer an executable witness merely from a README claim.

Define `METADATA_COMPLETE` minimally as:

- instruction exists;
- task metadata exists;
- environment build recipe exists;
- verifier/test entrypoint exists.

Create:
`docs/evidence/formal_v21/termigen_source_contract_audit_v2.json`

Required headline counts:

- total Harbor tasks;
- metadata-complete tasks;
- tasks missing instruction;
- tasks missing build recipe;
- tasks missing verifier;
- shipped executable witness count;
- shipped successful trajectory count;
- no-witness count.

No target model may be run.

---

## Phase 2 — Freeze DEV-only tasks before any environment execution

Create deterministic ordering over all `METADATA_COMPLETE` Harbor tasks using:

1. task directory name ascending;
2. task tree SHA/hash as tie-breaker.

Freeze the first **12** tasks as:

`TERMIGEN_DEV_ONLY_PERMANENTLY_EXCLUDED`

Before building/running any of these tasks, create and commit/push:

`docs/evidence/formal_v21/termigen_dev_freeze.json`

Each record must contain:

- task name/id;
- deterministic order index;
- task tree SHA/hash;
- instruction SHA256;
- Dockerfile SHA256;
- verifier/test hashes;
- role = `DEV_ONLY_PERMANENTLY_EXCLUDED`.

Once frozen, these 12 may never be used in any later Formal-v2.1 confirmatory blind/training pool, regardless of success/failure.

If fewer than 12 metadata-complete tasks exist: STOP `BLOCKED_TERMIGEN_SOURCE_CONTRACT`.

---

## Phase 3 — DEV runtime feasibility, sequential only

Run the 12 frozen DEV tasks sequentially. Do not build tasks in parallel.

Goal: determine whether TermiGen environments and verifier/test lifecycle can run under the lab's current user-space infrastructure.

Preferred route:

1. use repository-native Harbor/local Docker execution if it is available and permitted;
2. otherwise use one uniform project-owned conversion/runner path (e.g. Dockerfile -> Apptainer/SIF) across all applicable tasks;
3. no task-specific patches.

For each DEV task record:

- environment build success/failure;
- environment start success/failure;
- shell/command execution available;
- verifier/test command runnable;
- pristine verifier result;
- teardown success;
- external dependency/runtime blocker if any;
- runtime path used.

Important semantics:

- a pristine task is normally unsolved;
- therefore final verifier FAIL on pristine state is expected and is **not** a task invalidity;
- if pristine verifier PASSes, classify `PRISTINE_ALREADY_SOLVED_OR_LEAKY`.

If a shipped upstream witness/reference exists:

- replay it only on DEV tasks;
- do not edit it;
- record whether final verifier then passes.

If no shipped witness exists:

- do not invent one;
- classify successful runtime/verifier tasks as `RUNTIME_VERIFIER_USABLE_NO_SHIPPED_WITNESS`;
- state clearly that local satisfiability was not independently replayed.

Task-specific repair is forbidden.

A uniform/global harness correction is allowed only if it is demonstrably independent of task semantics, documented append-only before rerun, and applied consistently.

Create:
`docs/evidence/formal_v21/termigen_dev_runtime_results_v2.json`

---

## Phase 4 — SkyRL / Terminal-RLSD compatibility audit

Using the actual pinned TermiGen task contract and the existing SkyRL/Terminal-RLSD code, map:

- `instruction.md` -> student prompt;
- environment startup -> environment init;
- shell command/action -> agent action;
- stdout/stderr/state -> observation;
- TermiGen verifier/test -> binary terminal outcome reward;
- multi-turn history -> SkyRL flattened response/action masking;
- termination/done semantics -> rollout termination.

Answer precisely:

1. Can TermiGen be wrapped as a SkyRL environment without changing actor-loss semantics?
2. Can the same Hindsight critic input remain `(task, ordered actions, observations, terminal outcome)`?
3. Can Hierarchical RLSD still compute teacher/student log-prob differences on the student's sampled action tokens only?
4. Can observation/template tokens remain actor-loss masked?
5. Can the frozen formulas remain exactly unchanged?
6. What environment adapter/plumbing code is required?
7. What, if anything, would be a genuine scientific-method change rather than environment plumbing?

Target desired boundary:

- environment adapter may change;
- Hindsight transform unchanged;
- RLSD token transform unchanged;
- actor loss unchanged.

If formulas or credit semantics need material modification, classify `SCIENTIFIC_CONFOUND`.

Output:
`docs/evidence/formal_v21/termigen_skyrl_compatibility_audit_v2.json`

---

## Phase 5 — Source-capacity gate

Count all metadata-complete tasks at the pinned commit.

Remove the 12 DEV-consumed identities.

Do **not** run model reward and do **not** choose future confirmatory identities.

Report:

- total task dirs;
- metadata-complete tasks;
- DEV environment build/start successes;
- DEV verifier runnable count;
- pristine leakage/already-solved count;
- tasks with shipped witness/reference;
- tasks without shipped witness;
- untouched metadata-complete tasks remaining after DEV exclusion.

Source readiness classes:

### `TERMIGEN_SOURCE_CAPACITY_STRONG`
if all are true:

- >= 500 untouched metadata-complete tasks remain;
- DEV environment+verifier lifecycle succeeds on >= 8/12;
- a uniform environment adapter path exists;
- Hindsight/RLSD credit formulas remain unchanged;
- no target-model outcome was inspected.

### `TERMIGEN_SOURCE_CAPACITY_POSSIBLE`
if all are true:

- >= 100 untouched metadata-complete tasks remain;
- DEV lifecycle succeeds on >= 6/12;
- failures are predominantly uniform engineering/runtime issues rather than per-task semantic corruption;
- method formulas remain unchanged.

Otherwise:
`TERMIGEN_SOURCE_NOT_READY`.

These are engineering/source-readiness gates only, not statistical evidence.

---

## Phase 6 — Scientific implications of source switch

Write a concise comparison:

### Prior pilot line
`Task16: Endless-style tasks + SkyRL`

### Candidate Formal-v2.1 line
`TermiGen tasks + SkyRL + same Hindsight/Hierarchical algorithms`

Explicitly discuss:

- loss of strict same-task-distribution continuity with Task16;
- gain from an independent terminal task source;
- Task16 should remain pilot/gating evidence rather than pooled Formal-v2.1 evidence;
- Formal-v2.1 Hindsight vs Hierarchical comparison can remain internally paired;
- source switch happened before Formal-v2.1 target-model outcomes and because Endless/HF payload was inaccessible;
- whether adding a fresh GRPO arm becomes more scientifically useful after a source switch, but **do not decide it from target-model rewards**.

Do not claim cross-source generalization before running the future experiment.

---

## Phase 7 — Report and next gate

Create append-only report:

`docs/53_FORMAL_V21_TERMIGEN_SOURCE_AND_RUNTIME_AUDIT.md`

Do not overwrite the previous blocked network-access report.

Return exactly one:

### `READY_TO_DESIGN_TERMIGEN_FORMAL_V21`
Use only if source capacity is STRONG or POSSIBLE and the adapter can preserve the scientific method unchanged.

### `BLOCKED_TERMIGEN_RUNTIME`
Source is present but current runtime cannot execute a sufficient DEV sample.

### `BLOCKED_TERMIGEN_SOURCE_CONTRACT`
Source lacks enough metadata-complete/verifiable tasks or the task contract is fundamentally unsuitable.

### `BLOCKED_SOURCE_INTEGRITY`
Relayed source identity/integrity does not match the pinned commit.

### `BLOCKED_SCIENTIFIC_CONFOUND`
TermiGen requires material changes to the Hindsight/RLSD credit method.

Also create/update:

- `docs/evidence/formal_v21/termigen_source_audit_summary_v2.json`
- `docs/evidence/formal_v21/termigen_dev_consumed_manifest.json`

Do not implement the full adapter, create a new preregistration, select confirmatory identities, screen Qwen3-8B rewards, or start training in this task.

---

## Storage / process safety

Current source payload is only ~0.91 GB, but environment builds can be much larger.

Requirements:

- record `df -B1 /mnt/data` before and after;
- emergency free-space floor remains `60,000,000,000` bytes;
- sequential environment builds only;
- do not retain duplicate build outputs unnecessarily;
- do not delete prior scientific assets;
- release all project-owned DEV processes on completion;
- do not touch unrelated user processes.

If cleanup of DEV-only build artifacts is desired, first seal path/hash/bytes and delete only artifacts created by this task. Report exact deletion. If uncertain, keep them.

No GPU model inference is authorized.

---

## Git output

Commit/push small reports/manifests only. Do not commit source payload, ZIP, images, SIFs, or model files.

Suggested commit:

`formal-v21: audit relayed TermiGen source and dev runtime`

---

## Completion format

```text
Formal v2.1 TermiGen source/runtime audit complete.

Commit: <sha>
Overall: READY_TO_DESIGN_TERMIGEN_FORMAL_V21 / BLOCKED_TERMIGEN_RUNTIME / BLOCKED_TERMIGEN_SOURCE_CONTRACT / BLOCKED_SOURCE_INTEGRITY / BLOCKED_SCIENTIFIC_CONFOUND
Pinned TermiGen commit: 03bddac74ada2fa344df0e93b4a3ace2034294d1
Source integrity: PASS/FAIL
Task directories: ...
Metadata-complete tasks: ...
Shipped executable/reference witnesses: ...
Shipped successful trajectories: ...
DEV tasks frozen: 12
DEV environment build/start success: .../12
DEV verifier runnable: .../12
DEV pristine leakage/already-solved: ...
DEV witness replay success: .../12 or NOT_AVAILABLE
Untouched metadata-complete tasks remaining: ...
SkyRL adapter feasible: YES/NO
Credit formulas unchanged: YES/NO
Source capacity: STRONG/POSSIBLE/NOT_READY
Target-model reward rollouts: 0
Optimizer updates: 0
Confirmatory identities selected: NO
Files deleted from prior experiments: NONE
Free before: ...
Free after: ...
Report: docs/53_FORMAL_V21_TERMIGEN_SOURCE_AND_RUNTIME_AUDIT.md
```

## Supervisor note

Even if the result is `READY_TO_DESIGN_TERMIGEN_FORMAL_V21`, do **not** implement the full adapter, freeze Formal-v2.1 confirmatory tasks, run Qwen3-8B reward screening, or start training. Wait for the next Supervisor-authored task.
