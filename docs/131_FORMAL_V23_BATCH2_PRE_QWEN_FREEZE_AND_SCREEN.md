# Formal v2.3 — Batch-2 Pre-Qwen Freeze Seal and H8 Screening

Date: 2026-09-25

## 0. Current state

Batch-2 deterministic model-free qualification is complete.

Observed qualification state:

- candidate traversal began strictly after ordered_index 290;
- encountered candidates = 43;
- BUILD_PASS = 43 / 43;
- RUNTIME_QUALIFIED = 32;
- RUNTIME_QUALIFICATION_FAILED = 11;
- qualification retries = 0;
- Batch-2 target-model calls = 0;
- Batch-2 canonical screening outcomes = 0;
- optimizer updates = 0;
- critic calls = 0;
- teacher forwards = 0;
- blind/formal evaluation trajectories = 0;
- GPU model workload = 0;
- free bytes observed ~= 1.4995 TB.

The qualification runner stopped at:

`BATCH2_PRE_QWEN_FREEZE_READY_STOP`

This is the required pre-Qwen gate.

---

## 1. Seal the qualification evidence before Qwen

Before the first Batch-2 target-model request, commit/push the exact server
artifacts produced by the completed qualification run.

Required artifacts include:

1. Batch-2 qualification manifest;
2. Batch-2 candidate-type/family manifest;
3. Batch-2 source-resolution manifest;
4. Batch-2 screening execution manifest;
5. qualification attempt ledger;
6. build ledger;
7. failed-candidate disposition ledger;
8. implementation/runtime identity;
9. source/SIF/task-tree/metadata integrity evidence;
10. compact pre-Qwen result report.

Do NOT rerun qualification merely to produce cleaner evidence.

The 11 qualification failures remain model-free exclusions under the already
frozen qualification rules.

Do not substitute them after seeing their failure reason except by continuing
the already-deterministic ascending stream, which has already produced the
first 32 RUNTIME_QUALIFIED tasks.

---

## 2. Freeze identity

The Batch-2 selected set must be exactly the 32 RUNTIME_QUALIFIED identities
already emitted by the completed deterministic qualification run.

Preserve their exact ascending qualified order.

Assign:

- global screen ranks = 129..160;
- rollout slots = 1..8;
- total canonical key universe = 256.

No family-aware reordering.

No reward/difficulty-aware reordering.

No replacement after this freeze.

---

## 3. Seed lattice

Use the unchanged global seed formula:

`seed = 70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)`

Therefore Batch-2 seeds are exactly:

`71024..71279`

Require before Qwen:

- 256 unique canonical keys;
- 256 unique effective seeds;
- exact rank range 129..160;
- no overlap with Batch-0/Batch-1 key or seed ranges.

---

## 4. Canonical manifest hash

The already-generated Batch-2 screening execution manifest contains the
authoritative full canonical SHA256.

The operator/report may abbreviate it as beginning with:

`adb123ef...`

Do not use the abbreviated value as a trust anchor.

Before screening:

1. obtain the full canonical SHA256 from the generated manifest;
2. recompute it from the canonical manifest body;
3. commit the manifest to GitHub main;
4. fetch the committed file back;
5. recompute again;
6. pass that independently verified full value to the Batch-2 screening runner
   through its frozen expected-manifest-hash gate.

Any mismatch:

`BATCH2_PRE_QWEN_MANIFEST_HASH_BLOCKED`

STOP before Qwen.

---

## 5. Cross-manifest and live-asset verification

From the committed artifacts verify:

- qualification selected count = 32;
- qualification failed count = 11;
- build pass count = 43;
- no qualification retry;
- task/rank/qualified-rank/order identities agree;
- family labels are from the unchanged instruction-only classifier;
- source-resolution records agree with the execution manifest;
- live source task-tree hashes match;
- instruction/task metadata hashes match;
- live SIF bytes/size/hash match;
- runtime/relay/bundle identities match;
- no Batch-0/Batch-1 selected-task overlap;
- no DEV overlap;
- no blind-primary/alternate overlap;
- all pre-Qwen scientific counters are zero;
- free bytes >= 1.1 TB.

If any scientific identity or integrity mismatch occurs:

`BATCH2_PRE_QWEN_FREEZE_INTEGRITY_BLOCKED`

STOP.

---

## 6. GitHub reverse verification

Use a clean latest-main worktree/clone.

Do not use or clean any stale/dirty user checkout.

After push:

- fetch the committed artifacts from GitHub main;
- compare raw SHA256 against the server-sealed copies;
- verify the exact full screening-manifest canonical hash;
- verify the commit is descendant of Protocol 130 and the Batch-2 runner
  compatibility commit.

Only then record:

`BATCH2_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

---

## 7. Historical counters carried into Batch-2

Before the first Batch-2 Qwen call:

Cumulative Formal-v2.3 screening state remains:

- canonical_valid_outcomes = 1024;
- target_model_call_attempts = 1026;
- infrastructure_failed_attempts = 2;
- infrastructure_retries = 2.

Batch-2 local:

- canonical_valid_outcomes = 0;
- target_model_call_attempts = 0;
- infrastructure_failed_attempts = 0;
- infrastructure_retries = 0.

Qualification/build/reference-solution work does not increment target-model
attempt counters.

---

## 8. Authorized Batch-2 H8 screening

Only after Sections 1–6 PASS:

run exactly:

- 32 frozen Batch-2 tasks;
- 8 rollouts/task;
- 256 canonical outcomes if complete;
- ranks 129..160;
- seeds 71024..71279;
- exact Qwen3-8B identity;
- H8;
- thinking ON;
- generation budget 4096;
- same frozen context/sampling/stops;
- same repaired Apptainer lifecycle adapter;
- same parser/verifier/reward semantics;
- same runtime08 / vLLM 0.9.2 scientific execution contract.

No completed valid outcome may be rerun.

Any new target-model lifecycle/infrastructure failure is fail-closed and
requires the existing explicit exact-key retry protocol. Do not silently
retry.

---

## 9. Batch-2 completion gate

At 256/256 canonical outcomes:

1. seal Batch-2;
2. compute all 32 task success counts;
3. classify FLOOR / HARD_RESERVE / CORE_MIXED / NEAR_CEILING;
4. join to frozen family labels;
5. recompute cumulative CORE_MIXED pool over Batch-0+1+2;
6. recompute native-family diversity, with SYSTEM_TOOLING_OTHER excluded from
   the six-native-family count;
7. test deterministic balanced-subset constructibility;
8. reconcile cumulative attempts/failures/retries;
9. record storage.

If all Protocol-109 gates pass:

`FORMAL_H8_DIVERSITY_AWARE_SCREEN_COMPLETE`

Then continue Protocol 123 to pool freeze and DEV benchmark.

If gates remain unmet and total screened candidates <256:

continue the next deterministic +32 expansion automatically.

Do not stop merely because CORE_MIXED quantity crosses 32 if native-family
diversity remains insufficient.

---

## 10. Still forbidden before screening completion gate

- DEV benchmark;
- formal training / optimizer updates;
- critic/teacher training calls;
- blind/formal evaluation;
- Terminal-Bench;
- outcome-driven task selection;
- classifier/family-rule changes;
- difficulty-threshold changes;
- task/seed substitution.

