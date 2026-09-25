# Formal v2.3 — Seal Batch-1 and Launch Deterministic Batch-2 Expansion

Date: 2026-09-25

## 0. Scope

Batch-1 H8 screening is complete on the server.

This protocol:

1. seals the completed Batch-1 result from authoritative server ledgers;
2. reconciles the rank99 lifecycle retry counters;
3. recomputes cumulative Protocol-109 quantity/diversity gates;
4. launches the next deterministic +32 expansion because the gates fail.

No scientific threshold, family rule, difficulty band, task identity, seed
formula, or model configuration is changed.

---

## 1. Expected Batch-1 seal

Before any Batch-2 qualification or Qwen call, seal Batch-1 from the immutable
canonical rollout ledger plus lifecycle/retry event ledger.

Expected Batch-1 result:

- unique screening tasks = 32
- canonical outcomes = 256 / 256
- exactly 8 canonical outcomes/task
- reward=1 = 78
- reward=0 = 178
- target-model attempts = 257
- infrastructure failed attempts = 1
- infrastructure retries = 1
- optimizer updates = 0
- critic calls = 0
- teacher forwards = 0
- blind/formal evaluation trajectories = 0

The single extra target-model attempt is the original rank99/slot1 lifecycle
failure. Its one exact authorized retry produced the canonical outcome.

The pre-inference missing-PYTHONPATH launch failure remains an engineering
startup event and must NOT increment target-model attempts or infra retry
counters.

If these values do not derive exactly from the canonical/event ledgers, STOP:

`FORMAL_H8_BATCH1_SEAL_MISMATCH`

---

## 2. Expected per-rank success counts

The Batch-1 canonical ledger is expected to yield these reward=1 counts out of
8:

```
97:0, 98:5, 99:0, 100:1, 101:7, 102:2, 103:3, 104:0,
105:0, 106:0, 107:0, 108:1, 109:6, 110:0, 111:6, 112:8,
113:2, 114:0, 115:1, 116:8, 117:0, 118:6, 119:1, 120:8,
121:2, 122:0, 123:0, 124:0, 125:6, 126:4, 127:1, 128:0
```

Expected difficulty distribution:

- FLOOR 0/8 = 13
- HARD_RESERVE 1/8 = 5
- CORE_MIXED 2..6/8 = 10
- NEAR_CEILING 7..8/8 = 4

No outcome may be rerun to reproduce these counts.

---

## 3. Batch-1 CORE_MIXED family reconciliation

Join the Batch-1 canonical difficulty result to the already-frozen pre-Qwen
family manifest by screen_rank + ordered_index + task_id.

Expected Batch-1 CORE_MIXED contribution:

- DATA_PROCESSING = 5
- TEXT_PROCESSING = 1
- SCRIPTING_AUTOMATION = 1
- ARCHIVE_COMPRESSION = 2
- DATABASE_OPERATIONS = 1
- FILE_OPERATIONS = 0
- LOG_MANAGEMENT = 0
- SYSTEM_TOOLING_OTHER = 0

Total Batch-1 CORE_MIXED = 10.

Do not relabel tasks from outcomes.

---

## 4. Cumulative Batch-0 + Batch-1 gate

Expected cumulative results after 128 screened tasks:

### CORE_MIXED quantity

- Batch-0 = 20
- Batch-1 = 10
- cumulative = 30

Required:

`>=32`

Result:

`FAIL`

### Cumulative CORE_MIXED family counts

- DATA_PROCESSING = 8
- TEXT_PROCESSING = 2
- SCRIPTING_AUTOMATION = 5
- ARCHIVE_COMPRESSION = 7
- DATABASE_OPERATIONS = 2
- FILE_OPERATIONS = 0
- LOG_MANAGEMENT = 0
- SYSTEM_TOOLING_OTHER = 6

Important Protocol-109 rule:

`SYSTEM_TOOLING_OTHER does NOT count toward the six-native-family diversity gate.`

Therefore native families currently satisfying >=3 CORE_MIXED are only:

- DATA_PROCESSING
- SCRIPTING_AUTOMATION
- ARCHIVE_COMPRESSION

Count = 3 native families.

Required = 6.

Result:

`FAIL`

Thus both quantity and diversity completion gates remain unmet.

Do not begin DEV benchmark or training.

---

## 5. Cumulative scientific counters after Batch-1

Expected cumulative Formal-v2.3 screening counters:

- canonical_valid_outcomes = 1024
- target_model_call_attempts = 1026
- infrastructure_failed_attempts = 2
- infrastructure_retries = 2

Derivation:

- Batch-0: 768 canonical / 769 attempts / 1 failure / 1 retry
- Batch-1: 256 canonical / 257 attempts / 1 failure / 1 retry

All training/critic/teacher/blind/formal-evaluation counters remain zero.

---

## 6. Batch-1 GitHub seal deliverables

Commit/push before Batch-2 target-model screening:

1. complete Batch-1 canonical result summary;
2. canonical rollout ledger hash/compact evidence;
3. lifecycle/retry event ledger hash/compact evidence;
4. rank99 repair/retry linkage;
5. 32-task success-count/difficulty table;
6. Batch-1 CORE_MIXED manifest;
7. cumulative Batch-0+1 CORE_MIXED manifest;
8. cumulative family table;
9. cumulative counter reconciliation;
10. storage snapshot.

Status after successful seal:

`FORMAL_H8_BATCH1_SEALED_EXPANSION_REQUIRED`

---

## 7. Batch-2 deterministic candidate stream

Batch-1 deterministic qualification processed ordered indices 257..290.

Therefore Batch-2 begins strictly after:

`ordered_index 290`

Traverse the already-frozen clean universe in ascending ordered_index.

Do NOT:

- select by family;
- target FILE/LOG/TEXT/DB because they are currently underrepresented;
- select by expected difficulty;
- use Batch-0/1 outcomes to reorder candidates;
- revisit excluded identities;
- use blind/DEV identities;
- admit contaminated/Qwen-exposed identities.

The stream remains outcome-independent.

---

## 8. Batch-2 model-free qualification

Before any Batch-2 Qwen call:

perform the same current r2 model-free qualification/staging/source-integrity
contract used for Batch-1.

Continue ascending until exactly:

`32 new RUNTIME_QUALIFIED tasks`

are collected.

Candidate-specific positive-control/build failures:

- record;
- exclude under frozen rules;
- continue forward.

Integrity/source/hash ambiguity:

- STOP; do not skip around it.

Infrastructure qualification failures:

- apply only the already-authorized bounded infra policy.

No target-model calls during qualification.

---

## 9. Batch-2 pre-Qwen freeze

For the selected 32 qualified tasks, freeze before Qwen:

- ascending qualified ordered_index order;
- global screen ranks 129..160;
- family labels using the unchanged instruction-only classifier;
- source/tree/metadata hashes;
- SIF path/bytes/hash;
- qualification identity;
- runtime/relay identities;
- exact 256 rollout keys.

Global seed formula remains:

`70000 + (screen_rank - 1)*8 + (rollout_slot - 1)`

Thus Batch-2 seeds are exactly:

`71024..71279`

Require:

- 32 tasks
- 256 unique keys
- 256 unique seeds
- no overlap with Batch-0/1 keys or seeds
- no blind/DEV overlap

Commit/push this pre-Qwen freeze to GitHub main before the first Batch-2 target
model call.

---

## 10. Batch-2 H8 screening

After pre-Qwen freeze verification, run:

- 32 tasks
- 8 rollouts/task
- 256 canonical outcomes if complete
- ranks 129..160
- seeds 71024..71279
- exact same Qwen3-8B
- H8
- thinking ON
- generation budget 4096
- same sampling/context settings
- same repaired lifecycle/runtime contract
- same parser/verifier/reward semantics

No valid outcome resampling.

Any new lifecycle/infra failure is fail-closed under the generic explicit
per-key retry policy.

---

## 11. Post-Batch-2 decision

At 256/256 Batch-2 canonical outcomes:

- seal Batch-2;
- recompute cumulative CORE_MIXED quantity;
- recompute cumulative native-family diversity;
- test deterministic balanced-subset constructibility;
- record storage and scientific counters.

If Protocol-109 gates all pass:

`FORMAL_H8_DIVERSITY_AWARE_SCREEN_COMPLETE`

Then continue Protocol-123 to pool freeze and DEV benchmark.

If gates remain unmet and cumulative screened candidates <256:

automatically continue the next deterministic +32 batch under the same
qualification -> pre-Qwen freeze -> screening sequence.

Do not stop merely because cumulative CORE_MIXED first crosses 32 if the
native-family diversity gate remains unmet.

---

## 12. Storage

Current observed free space is approximately 1.505 TB.

Retain the existing hard guard:

`1.1 TB`

If free space falls below the guard before a new screening batch:

`FORMAL_SCREEN_STORAGE_GUARD_STOP`

Do not automatically delete fourway.

---

## 13. Still forbidden

Until screening completion gate passes:

- DEV benchmark
- formal training / optimizer
- critic / teacher training calls
- blind evaluation
- Terminal-Bench
- family-rule changes
- difficulty-threshold changes
- outcome-driven task admission
- task/seed substitution

