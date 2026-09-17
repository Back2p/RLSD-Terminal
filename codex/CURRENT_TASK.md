# CURRENT TASK — Formal v2.1 GitHub-Native TermiGen Source Feasibility Audit (NO TRAINING)

> Canonical Supervisor instruction for Codex. Run `git pull origin main`, read this file, and execute exactly as written. Do not broaden scope. **No target-model reward screening or Formal-v2.1 training is authorized.**

## Context

Latest HF staging result:
`7e5a4a1481faf5eefead3bb61a112ba247a6636b`

Report:
`docs/51_FORMAL_V21_HF_SOURCE_STAGING_AND_DEV_REPLAY.md`

Current source status:
`BLOCKED_SOURCE_STAGING`

The exact Endless HF revision could not be resolved from the server even under bounded attempts. The server/user also reports Hugging Face access is generally unreliable. Do not spend more time repeatedly retrying HF in this task.

Supervisor source search found no verified ModelScope/OpenDataLab/Kaggle mirror for the exact `obiwan96/endless-terminals@26ecf784...` payload.

A GitHub-native alternative is available:

- repository: `ucsb-mlsec/terminal-bench-env`
- source: TermiGen verified terminal environments
- pinned commit for this audit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- repository directly contains `environments_harbor/`
- README claims 3,500+ verified Docker environments across 11 categories
- task shape includes `instruction.md`, `task.toml`, `environment/`, and `tests/`
- `termigen_env.zip` also exists for TerminalBench-format tasks

This source change is being considered **because of source accessibility/runtime constraints, before any Formal-v2.1 target-model outcome exists**. It is not an outcome-driven source switch.

The purpose of this task is to decide whether TermiGen can support a clean new Formal-v2.1 protocol while keeping the RL algorithm comparison unchanged.

---

## Scientific boundary

The primary scientific comparison remains conceptually:

`Hindsight-turn` vs `Hindsight-turn + RLSD token refinement`

This task does NOT freeze a new confirmatory protocol yet.

Potential source change:

`Endless tasks -> TermiGen GitHub-native tasks`

would alter the task distribution/environment source and therefore must be explicitly audited and preregistered before any target-model reward.

SkyRL remains the intended trainer unless this audit proves integration infeasible.

---

## Hard prohibitions

Throughout this task:
- NO Qwen3-8B target-policy reward rollout;
- NO Formal-v2.1 training;
- NO optimizer update;
- NO confirmatory blind identity selection;
- NO confirmatory training-task selection;
- NO Hindsight critic execution on target trajectories;
- NO RLSD teacher forward;
- NO outcome-driven task filtering;
- NO adaptive task generation;
- NO task-specific content repair;
- NO deletion/modification of Task16/Formal-v1/Formal-v2/fourway assets;
- NO use of Hugging Face as a required dependency for this source audit;
- NO switch to rLLM as trainer in this task.

Small DEV-only environment executions are allowed solely for source/runtime validation and must be permanently excluded from any later confirmatory pool.

---

## Phase 0 — Preflight

1. Pull `origin/main`.
2. Verify the HF staging result commit `7e5a4a1481faf5eefead3bb61a112ba247a6636b` is present.
3. Record fresh `df -B1 /mnt/data`.
4. Current reference free space: `539032645632` bytes.
5. Emergency free-space floor: `60000000000` bytes.
6. Confirm no project-owned target training/eval process is running.
7. Do not retry the blocked HF source as part of this task.

---

## Phase 1 — Pin and stage the GitHub-native TermiGen source

Clone/fetch exactly:

- repo: `https://github.com/ucsb-mlsec/terminal-bench-env.git`
- commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`

Use a project-owned path under `/mnt/data/ywj/`.

Do not use floating `main` after the initial clone. Verify HEAD equals the pinned commit.

Record:
- commit SHA;
- repository bytes;
- file count;
- `environments_harbor/` task-directory count;
- `termigen_env.zip` bytes/hash;
- no-HF-dependency assertion.

Create:
`docs/evidence/formal_v21/termigen_source_stage_manifest.json`

If GitHub staging itself fails: stop `BLOCKED_GITHUB_SOURCE_ACCESS`.

---

## Phase 2 — Audit the source contract before execution

Inspect the pinned repo and determine the exact task contract.

For every top-level `environments_harbor/<task>/`, count existence of:
- `instruction.md`
- `task.toml`
- `environment/Dockerfile`
- other environment payload files
- `tests/test.sh`
- test implementation files
- any reference solution / oracle / gold patch / successful trajectory / witness artifact if present anywhere in the repo or corresponding TerminalBench zip

Important:
- do NOT assume the README phrase `verified environments` means an executable reference solution is shipped;
- explicitly distinguish:
  1. verifier/test availability;
  2. upstream claim of verification;
  3. shipped executable witness/reference;
  4. shipped successful trajectory;
  5. no witness available.

Also inspect `termigen_env.zip` metadata/listing without unnecessarily extracting everything if possible, to determine whether TerminalBench-format tasks contain extra oracle/solution artifacts absent from Harbor format.

Create:
`docs/evidence/formal_v21/termigen_source_contract_audit.json`

Report exact counts.

---

## Phase 3 — Determine compatibility with the current Terminal-RLSD stack

Compare TermiGen task semantics with the current Endless/SkyRL integration.

Document mapping for:

- task instruction -> student prompt
- environment startup -> current environment init
- shell command/action -> agent action
- stdout/stderr/state -> observation
- tests/test.sh or equivalent -> binary terminal verifier reward
- multi-turn history -> SkyRL response/action masking
- task completion/done semantics

Answer concretely:

1. Can TermiGen be wrapped as a SkyRL environment without changing the actor-loss / credit-assignment implementation?
2. Can Hindsight critic still consume the same completed `(action, observation, outcome)` trajectory format?
3. Can Hierarchical RLSD still apply teacher/student log-prob refinement only on sampled action tokens?
4. What adapter code is required?
5. Which changes are environment-source plumbing only, versus changes that would alter the scientific method?

Expected desired result:
- environment adapter changes are allowed in a future task;
- Hindsight/RLSD credit formulas remain unchanged.

If method formulas would need to change materially, flag this as a scientific confound.

Output:
`docs/evidence/formal_v21/termigen_skyrl_compatibility_audit.json`

---

## Phase 4 — Freeze a small DEV-only runtime subset before execution

We need evidence that GitHub-native tasks can actually run on the lab server.

Build a deterministic source ordering using:
1. task directory name ascending;
2. tree/hash tie-breaker.

Before running/building any selected task, freeze the first **12 metadata-complete tasks** as:

`TERMiGEN_DEV_ONLY_PERMANENTLY_EXCLUDED`

Create and push:
`docs/evidence/formal_v21/termigen_dev_freeze.json`

Each record:
- task ID/name
- task tree SHA/hash
- instruction hash
- Dockerfile hash
- test hash
- order index
- role = DEV_ONLY

These 12 may never be used in a later Formal-v2.1 confirmatory blind/training pool.

If fewer than 12 metadata-complete tasks exist: stop `BLOCKED_TERMIGEN_SOURCE_CONTRACT`.

---

## Phase 5 — DEV runtime feasibility, no target model

For the frozen 12 DEV tasks, work sequentially.

Goal: determine whether the environment/test lifecycle can run under available user-space infrastructure.

Preferred execution route:
1. use the repository's native Harbor/local Docker route if available and permitted;
2. otherwise evaluate a uniform project-owned Dockerfile -> Apptainer/SIF conversion path;
3. do not apply task-specific patches.

For each task record:
- environment build/start success;
- initial shell availability;
- test/verifier command executable;
- pristine verifier outcome;
- external dependency failure if any;
- teardown success.

A pristine task is normally expected not to satisfy the final task tests. A failing final test on pristine state is therefore not itself an invalidity.

If a shipped upstream reference/witness exists, replay it only on DEV tasks and record whether final verifier passes.

If no shipped witness exists:
- do NOT invent one;
- classify the task as `RUNTIME_VERIFIER_USABLE_NO_SHIPPED_WITNESS` if environment starts and verifier runs;
- preserve the fact that satisfiability is supported only by upstream verification provenance, not by our own local witness replay.

No target Qwen policy is allowed.

Create:
`docs/evidence/formal_v21/termigen_dev_runtime_results.json`

---

## Phase 6 — Assess source capacity without outcome-driven selection

Count all metadata-complete source tasks at the pinned commit.

Remove the 12 DEV-consumed tasks.

Do not run target-model rewards and do not choose future blind identities.

Report:
- total task dirs;
- metadata-complete tasks;
- tasks with runnable verifier/test contract;
- tasks with shipped witness/reference;
- tasks without shipped witness;
- DEV runtime successes/failures;
- untouched source tasks remaining after DEV exclusion.

For planning, classify source capacity:

### `TERMIGEN_SOURCE_CAPACITY_STRONG`
if:
- >= 500 untouched metadata-complete tasks remain;
- DEV runtime succeeds on at least 8/12 tasks;
- a uniform environment adapter path exists;
- no target-model outcomes were inspected.

### `TERMIGEN_SOURCE_CAPACITY_POSSIBLE`
if:
- >= 100 untouched metadata-complete tasks remain;
- DEV runtime succeeds on at least 6/12;
- remaining failures look like uniform engineering/runtime issues rather than per-task semantic breakage.

Otherwise:
`TERMIGEN_SOURCE_NOT_READY`.

These thresholds are engineering/source-readiness gates, not Formal-v2.1 statistical thresholds.

---

## Phase 7 — Scientific implications of changing source

Write a concise analysis comparing:

### Original line
Task16 / Formal-v2 attempt:
`Endless-style tasks + SkyRL`

### Candidate Formal-v2.1 line
`TermiGen tasks + SkyRL + same Hindsight/Hierarchical methods`

Explicitly discuss:
- loss of strict same-distribution continuity with Task16;
- gain in source independence and stronger cross-task-source validation;
- whether Task16 should become pilot evidence only;
- why the Formal-v2.1 primary comparison remains internally paired and unbiased;
- why the source switch is not outcome-driven (it occurred because Endless payload is inaccessible before target Formal-v2.1 outcomes);
- whether a fresh GRPO arm becomes scientifically necessary after source switch.

Do not decide the final protocol by looking at target-model rewards; none are allowed.

---

## Phase 8 — Decide the next protocol gate

Create:
`docs/52_FORMAL_V21_GITHUB_NATIVE_SOURCE_AUDIT.md`

Return exactly one overall status:

### `READY_TO_DESIGN_TERMIGEN_FORMAL_V21`
Use only if source capacity is STRONG/POSSIBLE and the adapter can preserve the Hindsight/RLSD scientific method unchanged.

### `BLOCKED_TERMIGEN_RUNTIME`
Source exists but current user-space runtime cannot execute a sufficient DEV sample.

### `BLOCKED_TERMIGEN_SOURCE_CONTRACT`
Source lacks enough complete/verifiable task assets or has a fundamental contract problem.

### `BLOCKED_GITHUB_SOURCE_ACCESS`
GitHub staging itself fails.

The report must recommend, without implementing, whether the next task should be:
1. build a TermiGen->SkyRL adapter on DEV-only tasks;
2. design a new Formal-v2.1 preregistration;
3. search another source.

Do NOT start any of those automatically.

Also create:
`docs/evidence/formal_v21/termigen_source_audit_summary.json`

---

## Storage/process safety

Current free-space reference:
`539032645632` bytes.

Do not extract/copy duplicate large archives unnecessarily.
Do not build environments in parallel.
Do not modify prior scientific assets.
Release all project-owned DEV processes after each task.
Do not touch unrelated user processes.

No GPU model inference is needed or authorized.

---

## Git output

Commit/push small reports/manifests only; do not commit large archives/images.

Suggested commit:
`formal-v21: audit GitHub-native TermiGen source feasibility`

---

## Completion format

```text
Formal v2.1 GitHub-native TermiGen source audit complete.

Commit: <sha>
Overall: READY_TO_DESIGN_TERMIGEN_FORMAL_V21 / BLOCKED_TERMIGEN_RUNTIME / BLOCKED_TERMIGEN_SOURCE_CONTRACT / BLOCKED_GITHUB_SOURCE_ACCESS
Pinned TermiGen commit: 03bddac74ada2fa344df0e93b4a3ace2034294d1
Task directories: ...
Metadata-complete tasks: ...
Shipped executable/reference witnesses: ...
DEV tasks frozen: 12
DEV environment start/build success: .../12
DEV verifier runnable: .../12
DEV witness replay success: .../12 or NOT_AVAILABLE
Untouched tasks remaining: ...
SkyRL adapter feasible: YES/NO
Credit formulas unchanged: YES/NO
Target-model reward rollouts: 0
Optimizer updates: 0
Confirmatory identities selected: NO
Files deleted from prior experiments: NONE
Free space: ...
Report: docs/52_FORMAL_V21_GITHUB_NATIVE_SOURCE_AUDIT.md
```

## Supervisor note

Even if the result is `READY_TO_DESIGN_TERMIGEN_FORMAL_V21`, do not implement the adapter, select confirmatory tasks, run Qwen3-8B screening, or start training. Wait for the next Supervisor-authored task.
