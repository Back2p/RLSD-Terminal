# Formal v2.3 — Seal Storage PASS and Execute Diversity-Aware H8 Screening

Date: 2026-09-22

## 0. Scope

This task has two strictly ordered phases:

A. seal the completed storage/process cleanup result;
B. only if A passes, execute the already-frozen diversity-aware H8 training-screen.

Formal main training, DEV training benchmark, critic/teacher training use, blind
evaluation, and Terminal-Bench remain CLOSED.

---

## 1. Seal completed storage cleanup

The server reports:

- status: `FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB`;
- current available bytes:
  `1,515,289,047,040`;
- deleted historical roots:
  - `/mnt/data/ywj/formal_poc_v1`
  - `/mnt/data/ywj/task16_hierarchical_gate_v1`
  - `/mnt/data/ywj/turn_credit_pilot_v1`
  - prior phase:
    `/mnt/data/ywj/rlsd_reproduction_20260907/runs`
- stale process trees exited under targeted SIGTERM;
- SIGKILL count = 0;
- fourway untouched;
- AgentWorld untouched;
- GPU compute processes = 0;
- formal screening/training/evaluation = 0.

Server ledger:

`/mnt/data/ywj/formal_v23_process_resolution_ledger_20260922.json`

Expected SHA256:

`5ec952bbd59c00ab26fb250e71bcd6728f8ee2d0b6a6e8fdb1f496f0f342481f`

Before screening:

1. verify the ledger SHA256;
2. copy/convert compact evidence into the repository;
3. create:
   `docs/113_FORMAL_V23_PROCESS_RESOLUTION_CLEANUP_RESULT.md`;
4. record actual final `df -B1 /mnt/data`;
5. verify exact current Qwen3-8B hashes;
6. verify Phase-A manifests and blind manifests unchanged;
7. verify current r2 runtime/bundle identities;
8. verify required current task/SIF assets still resolve;
9. verify screening/model/optimizer/critic/teacher/formal-eval counters remain 0.

If any integrity gate fails:

`FORMAL_V23_STORAGE_SEAL_INTEGRITY_BLOCKED`

and STOP.

If all pass:

`FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB_SEALED`

Then proceed to Phase B.

---

## 2. Scientific screening protocol authority

Execute the frozen diversity-aware screening rules from:

`docs/109_FORMAL_V23_DIVERSITY_AWARE_SCREEN_PROTOCOL.md`

while preserving the formal horizon decision from:

`docs/108_FORMAL_V23_H8_DIFFICULTY_SCREEN_PROTOCOL.md`

No change is authorized to:

- FORMAL_HORIZON = H8;
- exact Qwen3-8B identity;
- generation/runtime contract;
- difficulty bands:
  - 0/8 FLOOR
  - 1/8 HARD_RESERVE
  - 2..6/8 CORE_MIXED
  - 7..8/8 NEAR_CEILING;
- blind isolation;
- reward/retry rules.

---

## 3. Pre-screen prerequisite

Confirm again that no canonical Formal-v2.3 training-screen target-model
trajectory exists before the first call.

If any exists unexpectedly, STOP:

`FORMAL_SCREEN_PREEXISTING_OUTCOME_BLOCKED`

Do not rerun or delete it.

---

## 4. Freeze model-free task-family labels

Before target-model reward outcomes for a candidate are observed, assign the
frozen primary family under Protocol 109:

1. FILE_OPERATIONS
2. LOG_MANAGEMENT
3. DATA_PROCESSING
4. TEXT_PROCESSING
5. SCRIPTING_AUTOMATION
6. ARCHIVE_COMPRESSION
7. DATABASE_OPERATIONS
8. SYSTEM_TOOLING_OTHER

Type labeling must remain:

- deterministic;
- model-free;
- reward-free;
- outcome-independent.

Freeze classifier source/config SHA and candidate type manifest before model
calls for each batch.

---

## 5. Screening execution

### Initial batch

Screen exactly the frozen 96 training-screen identities:

- H8;
- 8 rollouts/task;
- exactly 768 canonical trajectories if completed;
- seeds 70000..70767 under the frozen formula.

After completion compute:

- successes/8 per task;
- difficulty category;
- family distribution;
- CORE_MIXED count.

### Deterministic expansion

If Protocol-109 quantity + diversity criteria are not satisfied:

- append the next 32 eligible clean candidates in ascending ordered_index;
- freeze their model-free family labels;
- run 8 H8 rollouts/task;
- continue in +32 batches;
- maximum total screened candidates = 256.

No selective category-targeted candidate admission.

No threshold relaxation.

---

## 6. Screening completion target

Success requires:

### Quantity

At least 32 CORE_MIXED tasks.

### Diversity

Among the seven native families:

- at least 6 represented;
- each counted family has at least 3 CORE_MIXED tasks.

A deterministic 32-task balanced CORE_MIXED subset must be constructible with:

- >=6 native families where available;
- >=3 tasks per counted family;
- no family >40%;
- frozen rank as tie-breaker.

If success:

`FORMAL_H8_DIVERSITY_AWARE_SCREEN_COMPLETE`

If 256 candidates are exhausted without quantity:

`FORMAL_CORE_MIXED_QUANTITY_INSUFFICIENT`

If quantity exists but diversity cannot be satisfied:

`FORMAL_CORE_MIXED_DIVERSITY_INSUFFICIENT`

Then STOP.

---

## 7. Storage guard during screening

The cleanup target was met narrowly at about 1.515 TB.

Screening must not recreate historical storage accumulation.

Rules:

- preserve compact rollout journals/evidence;
- retain only task/runtime assets required for reproducibility/current use;
- do not create optimizer checkpoints;
- do not duplicate Qwen weights;
- do not retain temporary archive/import intermediates after successful hash-
  verified materialization when they are safely reproducible;
- record free bytes after each batch.

Hard screening storage stop:

If available space falls below:

`1,100,000,000,000 bytes`

STOP before starting another batch:

`FORMAL_SCREEN_STORAGE_GUARD_STOP`

Do not touch fourway automatically.

The 1.1 TB guard preserves room for the later DEV benchmark and main-training
capacity decision.

---

## 8. Still forbidden

- formal training;
- optimizer updates;
- training critic;
- training teacher;
- privileged guideline use;
- blind primary/alternate model calls;
- formal evaluation;
- Terminal-Bench evaluation;
- H16 screening;
- changing difficulty bands;
- changing task-family labels based on reward;
- reward-based resampling;
- deleting fourway;
- deleting current Formal-v2.3 assets;
- touching AgentWorld.

---

## 9. Deliverables

### Cleanup seal

Create/commit/push:

1. `docs/113_FORMAL_V23_PROCESS_RESOLUTION_CLEANUP_RESULT.md`
2. compact copy of the cleanup ledger / SHA evidence
3. post-cleanup df/integrity evidence

### Screening

Create/commit/push:

4. `docs/114_FORMAL_V23_DIVERSITY_AWARE_H8_SCREEN_RESULT.md`
5. type-classifier source/config + SHA
6. candidate type manifest
7. canonical screening rollouts ledger
8. task difficulty + family table
9. per-batch summary
10. full CORE_MIXED manifest
11. HARD_RESERVE manifest
12. 32-task balanced subset if constructible
13. family-distribution summary
14. infra-retry ledger
15. storage-per-batch ledger
16. exact scientific counters

Then STOP.

Do not begin DEV training benchmark automatically.
