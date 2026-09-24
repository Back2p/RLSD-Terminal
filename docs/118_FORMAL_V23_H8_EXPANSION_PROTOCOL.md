# Formal v2.3 — Seal Batch-0 and Continue Deterministic Diversity Expansion

Date: 2026-09-24

## 0. Purpose

The initial frozen H8 screening batch is complete:

- 96 tasks;
- 8 rollouts/task;
- 768 canonical outcomes;
- reward=1: 153;
- reward=0: 615;
- CORE_MIXED: 20;
- FLOOR: 60;
- HARD_RESERVE: 6;
- NEAR_CEILING: 10;
- target-model attempts: 769;
- infrastructure failures/retries: 1/1;
- optimizer/critic/teacher/formal evaluation: 0;
- free space: approximately 1.4 TB.

Formal training remains CLOSED.

This protocol:

1. seals Batch-0;
2. continues deterministic +32 screening expansion under Protocol 109;
3. requires model-free runtime qualification before any newly admitted
   expansion task reaches Qwen;
4. repeats +32 batches until the frozen quantity+diversity target is met or
   total screened candidates reach 256.

---

## 1. Seal Batch-0 before any new Qwen call

Before constructing an expansion batch, create/commit/push the complete Batch-0
result.

Required checks:

- exactly 768 unique canonical keys;
- exactly 96 unique tasks;
- exactly 8 valid outcomes/task;
- 153 reward=1 and 615 reward=0;
- difficulty counts:
  - CORE_MIXED = 20
  - FLOOR = 60
  - HARD_RESERVE = 6
  - NEAR_CEILING = 10
- target-model attempts = 769;
- infrastructure failures = 1;
- infrastructure retries = 1;
- prior rank4/slot1 incident remains the only infrastructure-failed attempt;
- optimizer_updates = 0;
- critic_calls = 0;
- teacher_forwards = 0;
- formal_evaluation_trajectories = 0;
- blind identities absent;
- source-resolution and stdio-repair provenance preserved.

Expected CORE_MIXED family counts from the frozen Batch-0 family manifest must
be independently recomputed from the canonical ledger:

- DATA_PROCESSING = 3
- TEXT_PROCESSING = 0
- SCRIPTING_AUTOMATION = 4
- ARCHIVE_COMPRESSION = 6
- DATABASE_OPERATIONS = 1
- FILE_OPERATIONS = 0
- LOG_MANAGEMENT = 0
- SYSTEM_TOOLING_OTHER = 6

Therefore Batch-0 does NOT satisfy the frozen Protocol-109 gate:

- quantity 20 < 32;
- native families with >=3 CORE_MIXED currently = 3
  (DATA_PROCESSING, SCRIPTING_AUTOMATION, ARCHIVE_COMPRESSION), < 6.

If any Batch-0 integrity check differs, STOP:
`FORMAL_H8_BATCH0_SEAL_MISMATCH`

Do not construct Batch-1 until the seal passes.

---

## 2. Expansion candidate stream

Expansion candidate admission remains fully deterministic and outcome
independent.

Start strictly after the current final Phase-A replacement boundary:

`ordered_index > 256`

Traverse the already-frozen clean ordered universe in ascending ordered_index.

Do NOT:

- target underrepresented families;
- inspect target-model rewards before admission;
- reorder by semantic type;
- select "promising" tasks;
- revisit previously excluded/contaminated identities.

Apply the existing conservative clean/contamination exclusions.

Blind-primary, blind-alternate, DEV, previously Qwen-exposed, or otherwise
excluded identities must never enter the expansion stream.

---

## 3. Model-free runtime qualification is mandatory

Candidates beyond the original frozen 96 were not part of the final Phase-A
training-screen qualification set.

Therefore, BEFORE family freeze or Qwen screening, each new candidate must pass
the same project-owned r2 model-free qualification semantics used by the
forward-only Phase-A process.

For each candidate in ascending ordered_index:

### Task-specific qualification failure

- record exact failure;
- mark excluded for this expansion;
- do not use Qwen;
- continue forward to the next clean ordered candidate.

### Infrastructure blocker

Use the previously frozen forward-only qualification policy:

- bounded exact retry only for clearly external infrastructure failure;
- at most two additional infra attempts for the same candidate during
  model-free qualification;
- no reward/model call is involved;
- if still unstable, exclude candidate from this expansion and move forward.

### Integrity/hash mismatch

STOP immediately:

`FORMAL_EXPANSION_QUALIFICATION_INTEGRITY_BLOCKED`

Do not move forward past an unresolved identity-integrity problem.

Continue until exactly 32 newly RUNTIME_QUALIFIED candidates have been
collected for the batch.

No target-model calls are permitted during this section.

---

## 4. Freeze source identity and family label before Qwen

For each newly qualified 32-task batch, BEFORE the first target-model call:

1. freeze global screening rank;
2. freeze ordered_index/task_id;
3. freeze SIF path/bytes/SHA256;
4. freeze canonical task source path;
5. freeze task-tree SHA256;
6. freeze instruction/task metadata hashes;
7. pass source-resolution preflight;
8. assign primary task family using the EXACT SAME already-frozen
   `formal_v23_primary_family_rules_v2_instruction_only` classifier.

Do not modify classifier rules, precedence, vocabulary, or fallback behavior.

Do not manually relabel FILE/LOG/TEXT/etc. after seeing Batch-0 outcomes.

The classifier remains outcome-independent even if its resulting distribution
is inconvenient.

Commit/push each batch's qualification + source + family freeze BEFORE Qwen
model calls for that batch.

---

## 5. Global rank and seed schedule

The original 96 keep global ranks 1..96 and seeds 70000..70767.

Expansion Batch-1:

- global screen ranks 97..128;
- slots 1..8;
- effective seeds 70768..71023.

For every expansion key use the already-frozen formula equivalent to:

`seed = 70000 + (global_screen_rank - 1) * 8 + (slot - 1)`

Continue monotonically for later batches.

Maximum rank under this protocol:

- global screen rank 256;
- maximum seed 72047.

No duplicate seed/key is allowed.

---

## 6. H8 screening contract for every expansion batch

For every newly frozen qualified task:

- exact same Qwen3-8B;
- H8;
- thinking ON;
- generation budget 4096;
- same context/input limits;
- same sampling;
- same repaired runtime08 + vLLM 0.9.2 environment unless an explicitly
  reviewed compatibility fix is required;
- same parser/verifier semantics;
- exactly 8 valid H8 rollouts/task;
- no reward-based retry/resampling.

Difficulty bands remain:

- 0/8 FLOOR
- 1/8 HARD_RESERVE
- 2..6/8 CORE_MIXED
- 7..8/8 NEAR_CEILING.

---

## 7. Batch loop

After each complete +32 batch:

1. seal all canonical outcomes;
2. recompute cumulative CORE_MIXED count;
3. recompute cumulative CORE_MIXED family counts;
4. test Protocol-109 quantity gate;
5. test Protocol-109 diversity gate;
6. test constructibility of the deterministic 32-task balanced subset;
7. record free disk bytes;
8. verify zero training/critic/teacher/blind-eval activity.

### Success

Stop expansion immediately if ALL hold:

- cumulative CORE_MIXED >=32;
- >=6 native families have >=3 CORE_MIXED each;
- a valid deterministic 32-task balanced subset is constructible;
- no family exceeds 40% of that balanced subset.

Status:

`FORMAL_H8_DIVERSITY_AWARE_SCREEN_COMPLETE`

### Otherwise

If cumulative screened tasks <256 and integrity/storage gates pass:

- automatically construct the next deterministic +32 batch;
- repeat Sections 2–7.

No Supervisor round-trip is required between healthy batches.

### At 256 candidates

If CORE_MIXED <32:

`FORMAL_CORE_MIXED_QUANTITY_INSUFFICIENT`

If CORE_MIXED >=32 but diversity/subset gate fails:

`FORMAL_CORE_MIXED_DIVERSITY_INSUFFICIENT`

Then STOP.

---

## 8. Storage guard

Current free space is approximately 1.4 TB.

After qualification and after each screening batch record:

`df -B1 /mnt/data`

If free bytes fall below:

`1,100,000,000,000`

STOP before starting another batch:

`FORMAL_SCREEN_STORAGE_GUARD_STOP`

Do not delete fourway automatically.

---

## 9. Infrastructure failures during Qwen screening

Preserve the existing strict screening retry policy.

A new failure after a target-model call must:

- preserve the unsealed key;
- record attempt counters separately;
- stop for review unless the exact bounded retry is already unambiguously
  authorized by the existing infrastructure policy.

Do not silently retry, replace task, replace seed, or convert to reward=0.

Pre-model qualification/startup failures do not increment target-model attempt
counters.

---

## 10. Still forbidden

- optimizer/training;
- DEV 1-update benchmark;
- critic;
- teacher;
- privileged guideline use;
- blind primary/alternate model calls;
- formal evaluation;
- Terminal-Bench;
- H16 screening;
- family classifier changes;
- difficulty threshold changes;
- outcome-driven candidate ordering;
- use of HARD_RESERVE to fake the 32 CORE_MIXED target;
- fourway deletion;
- AgentWorld changes.

---

## 11. Deliverables

Create/commit/push:

1. `docs/118_FORMAL_V23_H8_BATCH0_AND_EXPANSION_RESULT.md`
2. sealed Batch-0 canonical result summary
3. cumulative canonical screening ledger
4. expansion qualification ledger
5. expansion exclusion/retry ledger
6. per-batch qualification manifests
7. per-batch source-resolution manifests
8. per-batch frozen family manifests
9. per-batch H8 screening summaries
10. cumulative task difficulty + family table
11. full CORE_MIXED manifest
12. HARD_RESERVE manifest
13. deterministic 32-task balanced subset if success
14. cumulative family distribution
15. storage ledger
16. exact scientific counters

Then STOP.

Do not start DEV benchmarking or formal training automatically.
