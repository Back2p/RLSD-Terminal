# Formal v2.3 — Pre-Training Storage, Pool, Runtime, and Benchmark Readiness Gate

Date: 2026-09-22

## Supervisor objective

The next experiment is intended to be the first standardized controlled
comparison, not another small mechanism pilot.

The desired final comparison contains five conditions on the same frozen task
distribution:

1. BASE — original Qwen3-8B, no optimizer update;
2. GRPO — trajectory/outcome-level RL baseline;
3. PURE_RLSD — RLSD token refinement without Hindsight turn credit;
4. HINDSIGHT — turn-level Hindsight credit without RLSD token refinement;
5. HINDSIGHT_RLSD — Hindsight turn credit + RLSD token refinement.

Formal model training must NOT start in this task.

Before training, this task must establish:

- sufficient server free space;
- the actual usable training-pool size;
- semantic task-family distribution;
- a reproducible storage-retention policy;
- measured per-method runtime and disk growth;
- the largest balanced train-pool size that fits the user's preferred
  2–3 day budget and hard 4-day limit;
- a frozen small Terminal-Bench external-validation plan.

This protocol supersedes immediate execution of Protocol 109. Its diversity
rules remain inputs to this readiness gate.

---

## 1. Precondition: formal screening must not already have produced outcomes

Perform a read-only check first.

If any canonical Formal-v2.3 H8 training-screen target-model trajectory was
sealed before this protocol commit:

- do not delete it;
- do not rerun it;
- do not pretend the following pool rules were frozen earlier;
- STOP and report:
  `PRETRAINING_READINESS_AFTER_SCREENING_STARTED`.

If zero formal training-screen target-model trajectories exist, continue.

---

## 2. Current scientific assets to preserve

Before cleanup, create one machine-readable preserve manifest.

At minimum preserve or consolidate exact copies of:

### Current model/runtime

- exact Qwen3-8B used by Formal-v2.3:
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`
- exact model/tokenizer/weight hashes from DEV seal;
- r2 fully-offline verifier bundle;
- required Apptainer/runtime binaries;
- current Python/SkyRL runtime actually needed for Formal-v2.3;
- current repository / exact Git commit.

### Current Formal-v2.3 scientific state

- frozen Phase-A manifests;
- 16 blind primary identities;
- 8 blind alternate identities;
- frozen training-screen stream/order;
- source/SIF/verifier assets required by the current 120 identities;
- any later deterministic clean candidates needed for possible screening
  expansion;
- DEV H8/H16 evidence already committed to GitHub need not remain duplicated on
  server if the server copy has no runtime dependency, but deletion requires an
  explicit byte-for-byte GitHub-seal check first.

### Compact historical evidence

Historical Task14/15/16 / Formal-v1/v2.1/v2.2 reports and compact evidence
already committed to GitHub are sufficient as the scientific record for old
mechanism pilots unless a current runtime dependency points to their server
artifacts.

Do not delete unrelated AgentWorld/project assets or other users' files.

---

## 3. Canonicalize current Formal-v2.3 assets before deleting historical roots

The current Phase-A manifests reference some SIF/source paths under historical
r1/r2 roots.

Before deleting any historical root:

1. create a new canonical current root, e.g.
   `/mnt/data/ywj/formal_v23_current_assets_20260922/`;
2. copy/reflink only the source/SIF/runtime assets needed by:
   - current 120 frozen identities;
   - deterministic post-boundary candidates needed for screening expansion up
     to the 256-candidate cap;
3. verify every copied asset against its frozen SHA256/tree identity;
4. write a path-remap manifest;
5. prove the current runtime can use the canonicalized asset paths without
   changing task bytes or semantics.

Only after this gate may old materialization roots be considered for deletion.

---

## 4. Aggressive project-local cleanup authorization

The user explicitly authorizes aggressive removal of OLD project artifacts
that no longer contribute to the current Formal-v2.3 experiment.

Cleanup scope is strictly:

`/mnt/data/ywj`

and only paths owned by the user/project with no live-process dependency.

### 4.1 High-priority deletion candidates

After evidence/path-dependency checks, prioritize removal of:

- old Task14/15/16 resumable optimizer/checkpoint trees;
- old Task14/15/16 full-model final exports when their result evidence is
  already sealed and the weights are not used by current Formal-v2.3;
- old Formal-v1 / Formal-v2.1 / Formal-v2.2 materialization trees, SIFs,
  archives, runtime roots, caches, and rollout journals after current-needed
  assets are canonicalized;
- failed/aborted engineering-smoke run directories;
- duplicate historical Qwen model copies not equal to the current exact
  Formal-v2.3 Qwen3-8B artifact;
- old Ray/vLLM/tmp/cache directories with no active process;
- obsolete Docker/Apptainer build caches under the user's project tree;
- duplicate raw evidence whose exact scientific content is already committed
  and verified in GitHub.

### 4.2 Never delete in this task

- the exact current Qwen3-8B artifact;
- current Formal-v2.3 canonical task/SIF assets;
- current r2 offline runtime/bundle;
- frozen manifests/hashes;
- Git repository scientific records;
- anything used by an active process;
- unrelated AgentWorld assets unless separately proven to belong solely to
  this RLSD-Terminal experiment and explicitly listed;
- another user's data;
- system/global files.

### 4.3 Deletion evidence

Before deleting each top-level target record:

- path;
- owner;
- bytes;
- scientific role;
- why not needed by current Formal-v2.3;
- whether compact evidence is in GitHub;
- open-process dependency check;
- action.

After cleanup, record actual bytes reclaimed and new `df -B1 /mnt/data`.

No broad wildcard deletion without the manifest.

---

## 5. Storage objective

Cleanup should maximize safe free space.

Planning targets:

- preferred pre-screen/pre-training free space: >= 1.5 TB;
- minimum acceptable space before formal main training planning: >= 1.0 TB.

If <1.0 TB remains after all high-confidence cleanup, do not start main
training. Report the remaining top storage consumers for Supervisor review.

These are planning gates, not claims that training will consume 1.0–1.5 TB.

---

## 6. Diversity-aware H8 screening

After cleanup and canonicalization, execute the scientific rules from Protocol
109:

- H8 only;
- frozen Qwen3-8B/generation/runtime contract;
- difficulty:
  - 0/8 FLOOR
  - 1/8 HARD_RESERVE
  - 2..6/8 CORE_MIXED
  - 7..8/8 NEAR_CEILING
- deterministic model-free primary task-family labels;
- initial 96 candidates;
- deterministic +32 expansions;
- maximum 256 screened candidates;
- no blind calls;
- no outcome-driven candidate admission.

Do NOT stop merely because 32 CORE_MIXED exist.

Continue only as required by the Protocol-109 quantity/diversity gate and the
pool-capacity analysis below.

Freeze the complete:

- task-difficulty table;
- task-family table;
- CORE_MIXED pool;
- HARD_RESERVE pool;
- family distribution.

No training in this phase.

---

## 7. Candidate formal train-pool sizes

After screening, construct deterministic type-balanced CORE_MIXED candidate
subsets for:

`N in {32, 40, 48, 56, 64}`

subject to availability.

Each candidate subset must:

- use CORE_MIXED only;
- maximize represented native families under the frozen taxonomy;
- contain at least 6 native families where the full pool permits;
- use at least 3 tasks per counted family;
- have no primary family >40%;
- use frozen rank/order as the deterministic tie-breaker.

If the total CORE_MIXED pool is smaller than a candidate N, omit that N.

Do not automatically use HARD_RESERVE to inflate N.

---

## 8. DEV-only runtime benchmark for main-experiment planning

Before any formal training, run a bounded engineering benchmark on permanently
exposed DEV tasks, not on blind or formal training-screen identities.

Use four fixed DEV tasks spanning as many available semantic families as
possible, frozen before runtime measurements.

Run one optimizer-update engineering benchmark for each TRAINABLE arm:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

Engineering benchmark contract:

- exact current Qwen3-8B initialization;
- H8;
- 4 DEV tasks;
- 4 rollouts/task;
- 16 training trajectories/arm;
- exactly 1 optimizer update;
- same optimizer/model/runtime settings intended for the formal experiment;
- no formal evaluation;
- no blind identities;
- outputs are engineering-only and must never become scientific results.

Also benchmark BASE inference throughput on the same four DEV tasks.

For each arm measure:

- rollout wall time;
- teacher-forward wall time where applicable;
- optimizer/update wall time;
- total wall time;
- peak GPU memory;
- disk growth before/after rollout;
- disk growth before/after optimizer checkpoint;
- resumable checkpoint bytes;
- final compact export bytes;
- raw journal bytes;
- runtime/cache bytes;
- cleanup-reclaimable bytes.

After measurements, engineering-smoke large artifacts may be deleted only after
their metrics/hashes are sealed.

---

## 9. Planning training schedule

For capacity estimation use this candidate controlled schedule:

- training seeds per trainable arm: 3;
- trainable arms: 4;
- BASE: no optimizer updates;
- tasks per optimizer update: 4;
- rollouts per task per update: 4;
- task schedule: deterministic type-balanced round-robin;
- each formal task appears exactly 3 times per seed
  (`3 coverage epochs`).

For a train pool of N tasks:

- updates per trained run = `3 * ceil(N / 4)`;
- nominal trajectories per trained run =
  `updates * 4 tasks/update * 4 rollouts/task`.

For divisible N:

- N=32 -> 24 updates -> 384 trajectories/run;
- N=40 -> 30 updates -> 480 trajectories/run;
- N=48 -> 36 updates -> 576 trajectories/run;
- N=56 -> 42 updates -> 672 trajectories/run;
- N=64 -> 48 updates -> 768 trajectories/run.

Across 4 trained arms × 3 seeds this yields respectively:

- N=32 -> 4,608 training trajectories;
- N=40 -> 5,760;
- N=48 -> 6,912;
- N=56 -> 8,064;
- N=64 -> 9,216.

These are planning values only. Do not train in this task.

---

## 10. Time-budget decision rule

User preference:

- preferred total main-experiment window: 2–3 days;
- hard maximum: 4 days.

Use the measured DEV engineering benchmark to project each N candidate.

Include:

- 12 trained runs (4 trainable methods × 3 seeds);
- BASE internal evaluation;
- formal blind evaluation for all required checkpoints;
- checkpoint/export overhead;
- 20% wall-time contingency;
- expected method-specific teacher overhead.

Select the LARGEST N that satisfies:

### Preferred plan
projected end-to-end main experiment <=72 hours.

If none >=32 fits <=72h:

### Extended plan
select the largest N with projected end-to-end <=96 hours.

If N=32 does not fit <=96h, STOP with:

`FORMAL_MAIN_EXPERIMENT_TIME_BUDGET_BLOCKED`

and report the bottleneck rather than silently reducing seeds/methods.

Do not reduce from 3 seeds or remove a requested method without Supervisor
review.

---

## 11. Storage-retention policy for formal training

The final training protocol must NOT repeat historical checkpoint accumulation.

Planning retention policy:

### During an active run

Retain:

- one latest resumable optimizer checkpoint;
- compact metrics/provenance;
- raw trajectories required for audit.

When a new resumable checkpoint is verified, the previous resumable
checkpoint may be deleted according to an append-only deletion ledger.

### At successful run completion

Retain permanently until final analysis:

- one semantic final model/export;
- final model hashes;
- config;
- metrics;
- mechanism diagnostics;
- compact trajectory/provenance evidence.

After semantic final export + independent loadability validation:

- run-local superseded optimizer/FSDP scratch may be reclaimed.

### Global gate

Before each new run:

- record free bytes;
- project remaining worst-case bytes;
- require at least 25% safety margin above projected remaining storage need.

If the gate fails, STOP before starting the next run.

---

## 12. Internal formal evaluation plan

Do not execute evaluation in this readiness task.

The later main protocol should evaluate:

- BASE original model;
- GRPO × 3 seeds;
- PURE_RLSD × 3 seeds;
- HINDSIGHT × 3 seeds;
- HINDSIGHT_RLSD × 3 seeds;

on the exact same frozen blind task set and evaluation seed schedule.

No method-specific evaluation task selection.

Primary comparisons should include:

- GRPO vs BASE;
- PURE_RLSD vs GRPO;
- HINDSIGHT vs GRPO;
- HINDSIGHT_RLSD vs HINDSIGHT;
- HINDSIGHT_RLSD vs GRPO;
- optionally PURE_RLSD vs HINDSIGHT_RLSD for interaction interpretation.

---

## 13. External Terminal-Bench mini validation plan

Freeze only the plan in this task; do not run it yet.

Use the then-current official stable Terminal-Bench release after explicit
version verification.

Prefer Terminal-Bench 2.1 if it remains the latest stable corrected release.

Create a fixed 10-task mini subset before seeing any trained-model
Terminal-Bench outcomes:

- select deterministically from the official benchmark;
- aim for coverage across benchmark domains;
- run oracle/reference validation first;
- preserve task/version hashes;
- use the same fixed subset for all methods.

External validation is a GENERALIZATION SANITY CHECK, not a leaderboard claim.

Preferred scope after main training:

- BASE original model;
- all 3 seeds for each of 4 trained methods;
- same 10 tasks;
- identical agent/runtime/horizon policy where technically compatible.

If Terminal-Bench's native harness semantics require a different interaction
budget, freeze that harness choice before any trained-model result and report it
as an external protocol difference.

---

## 14. Required readiness report

Create/commit/push:

1. `docs/110_FORMAL_V23_PRETRAINING_READINESS_RESULT.md`
2. pre-cleanup storage inventory
3. preserve manifest
4. deletion manifest + actual reclaimed bytes
5. post-cleanup storage inventory
6. current-asset canonicalization/remap manifest
7. diversity-aware screening result
8. full task family/difficulty distribution
9. candidate balanced subsets N=32/40/48/56/64 where available
10. DEV engineering benchmark result for all five conditions
11. time projection for each candidate N
12. storage projection for each candidate N
13. recommended maximum N under 72h and 96h
14. frozen proposed Terminal-Bench mini-validation manifest/rule
15. exact scientific counters

Then STOP.

Do not start formal main training automatically.
