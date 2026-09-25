# Formal v2.3 — Seal Batch-2 and Launch Deterministic Batch-3 Expansion

Date: 2026-09-26

## 0. Scope

Batch-2 H8 screening is complete on the server.

Protocol-109 quantity now passes, but native-family diversity still fails.

This protocol:

1. seals Batch-2 from authoritative server ledgers;
2. freezes the exact deterministic Batch-3 boundary;
3. adds compatibility-only Batch-3 runner support before any Batch-3 Qwen call;
4. runs the next deterministic +32 qualification/freeze/screening cycle.

No scientific threshold, classifier, task ordering rule, horizon, model,
sampling, parser, verifier, reward, or seed formula is changed.

---

## 1. Expected Batch-2 seal

Before Batch-3 qualification, seal Batch-2 from the canonical rollout ledger
and screening event ledger.

Expected Batch-2 aggregate:

- canonical outcomes = 256 / 256
- target-model attempts = 256
- infrastructure failures = 0
- infrastructure retries = 0
- reward=1 = 65
- reward=0 = 191
- optimizer updates = 0
- critic calls = 0
- teacher forwards = 0
- blind evaluation trajectories = 0
- formal evaluation trajectories = 0

The earlier wrong-Python startup exited before model inference and is not a
target-model attempt or infra retry.

If authoritative ledgers do not reproduce these values exactly:

`FORMAL_H8_BATCH2_SEAL_MISMATCH`

STOP.

Do not rerun any Batch-2 key to reproduce the summary.

---

## 2. Cumulative counters after Batch-2

Expected cumulative Formal-v2.3 screening counters:

- canonical_valid_outcomes = 1280
- target_model_call_attempts = 1282
- infrastructure_failed_attempts = 2
- infrastructure_retries = 2

Derivation:

- Batch-0 = 768 / 769 canonical/attempts
- Batch-1 = 256 / 257
- Batch-2 = 256 / 256

All optimizer/critic/teacher/blind/formal-evaluation counters remain zero.

---

## 3. Protocol-109 gate after Batch-2

Expected cumulative CORE_MIXED count:

`36`

Quantity gate:

`36 >= 32 => PASS`

Known native-family CORE_MIXED counts that meet or approach the gate:

- DATA_PROCESSING = 10
- ARCHIVE_COMPRESSION = 9
- SCRIPTING_AUTOMATION = 5
- DATABASE_OPERATIONS = 3

These four native families currently satisfy >=3.

`SYSTEM_TOOLING_OTHER` does NOT count toward the six-native-family gate.

Required native-family count:

`6`

Observed qualifying native-family count:

`4`

Result:

`DIVERSITY_GATE_FAIL`

The exact full cumulative family table must be derived from the frozen family
manifests joined to canonical difficulty results during seal. If that exact
join disagrees with the above aggregate, STOP and report the discrepancy.

Do not enter DEV benchmark or formal training.

---

## 4. Exact Batch-3 deterministic boundary

Batch-2 qualification traversed exactly 43 ordered candidates:

`291..333`

This was independently verified from the committed Batch-2 qualification
attempt ledger.

Therefore Batch-3 starts strictly after:

`ordered_index 333`

Do not restart at the last selected task. The boundary is the last candidate
already consumed by deterministic qualification, including model-free failed
candidates.

Batch-3 global screening ranks are prospectively frozen as:

`161..192`

Global seed formula remains:

`70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)`

Therefore Batch-3 seed range is:

`71280..71535`

---

## 5. Compatibility-only Batch-3 code gate

Before Batch-3 qualification/screening, patch the runner code so Batch-3 is an
explicitly pinned profile.

### Qualification runner

The qualification runner must explicitly require for batch_number=3:

- start_after_ordered_index = 333
- first_screen_rank = 161

Reject any other Batch-3 boundary/rank tuple.

Retain Batch-0/1/2 behavior byte/semantically unchanged.

### Screening runner

Add explicit Batch-3 support for the generated schemas/statuses:

- `FORMAL_V23_H8_BATCH3_SCREEN_FROZEN_MODEL_FREE_256_KEYS`
- `formal_v23_h8_batch3_source_resolution_manifest_v1`
- `BATCH3_SOURCE_HASH_PREFLIGHT_PASS_MODEL_FREE`
- `formal_v23_h8_batch3_candidate_type_manifest_v1`
- `FROZEN_MODEL_FREE_BEFORE_BATCH3_QWEN`
- `formal_v23_h8_batch3_runtime_qualification_manifest_v1`
- `BATCH3_32_RUNTIME_QUALIFIED_MODEL_FREE`

As with Batch-2, the screening runner must require the independently committed
full canonical manifest SHA256 as an external trust anchor.

It must verify:

- 32 exact frozen tasks
- ranks 161..192
- 256 exact rank/slot keys
- seeds 71280..71535
- all ordered indices >333 and strictly ascending
- cross-manifest task/family/qualification/SIF/source/runtime identities
- zero pre-Qwen scientific counters.

### Tests

At minimum test:

- Batch-0/1/2 preservation;
- Batch-3 exact boundary 333;
- reject Batch-3 start 332 or 334;
- ranks 161..192;
- seeds 71280..71535;
- 256-key lattice;
- independent expected canonical hash required;
- source/type/qualification cross-link validation;
- no silent retry behavior regression.

Run focused tests, py_compile, and git diff --check.

This patch is engineering compatibility only. It must not inspect Batch-3
rewards because none exist yet.

Commit/push and verify on GitHub main before Batch-3 qualification.

Status:

`BATCH3_RUNNER_COMPATIBILITY_COMMITTED_AND_VERIFIED`

---

## 6. Batch-2 GitHub seal deliverables

Commit/push compact Batch-2 result evidence before proceeding:

1. canonical ledger hash/compact result;
2. event ledger hash;
3. per-task 0..8 success counts;
4. difficulty bands;
5. frozen-family join;
6. cumulative CORE_MIXED pool summary;
7. full native-family diversity table;
8. cumulative counter reconciliation;
9. storage snapshot;
10. statement that Protocol-109 quantity passes but diversity fails.

Status:

`FORMAL_H8_BATCH2_SEALED_BATCH3_REQUIRED`

---

## 7. Batch-3 deterministic model-free qualification

After Sections 5 and 6 pass:

traverse the already-frozen clean candidate stream strictly in ascending
ordered_index after 333.

Continue until exactly:

`32 new RUNTIME_QUALIFIED tasks`

are collected.

Do NOT:

- target Text/File/Log or any underrepresented family;
- select by likely difficulty;
- reorder by prior outcomes;
- revisit Batch-0/1/2 consumed candidates;
- use DEV or blind identities;
- alter contamination boundaries.

Candidate-specific model-free qualification failures are recorded and the
deterministic stream continues.

Integrity/hash ambiguity => STOP.

No Qwen calls during qualification.

---

## 8. Batch-3 pre-Qwen freeze

Before the first Batch-3 Qwen request, freeze:

- 32 selected qualified tasks in ascending qualified order;
- ranks 161..192;
- unchanged instruction-only family labels;
- source/task-tree/metadata hashes;
- SIF path/bytes/hash;
- qualification identities;
- runtime/relay/bundle identities;
- 256 rollout keys;
- seeds 71280..71535.

Verify no overlap with:

- Batch-0/1/2 selected or consumed identities as applicable;
- DEV;
- blind primary;
- blind alternate.

Commit/push freeze artifacts to GitHub main.

Fetch back and reverse-verify raw hashes and the full canonical screening
manifest SHA256.

Only then record:

`BATCH3_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

---

## 9. Batch-3 H8 screening

After the verified freeze, run exactly:

- 32 tasks x 8
- 256 canonical outcomes if complete
- ranks 161..192
- seeds 71280..71535
- same exact Qwen3-8B
- H8
- thinking ON
- generation budget 4096
- same context/sampling/stops
- same repaired Apptainer runtime
- same parser/verifier/reward semantics.

No valid-outcome resampling.

New infra/lifecycle failures remain fail-closed under the existing explicit
exact-key retry policy.

---

## 10. Post-Batch-3 decision

At 256/256:

- seal Batch-3;
- recompute cumulative CORE_MIXED quantity;
- recompute all native-family counts;
- exclude SYSTEM_TOOLING_OTHER from the six-native-family count;
- test balanced-subset constructibility;
- reconcile counters and storage.

If all Protocol-109 gates pass:

`FORMAL_H8_DIVERSITY_AWARE_SCREEN_COMPLETE`

Then continue Protocol-123:

pool freeze -> DEV five-condition benchmark -> select feasible N -> formal
training.

If diversity still fails and cumulative screened tasks remain below the frozen
256-task cap:

continue deterministic +32 automatically.

After Batch-3, cumulative screened tasks would be 192, leaving room for
Batch-4 and Batch-5 if needed.

---

## 11. Storage

Current observed free space ~= 1.498 TB.

Hard guard remains:

`1.1 TB`

Below guard before a new batch =>

`FORMAL_SCREEN_STORAGE_GUARD_STOP`

Do not auto-delete protected historical artifacts.

---

## 12. Still forbidden until screening gate passes

- DEV benchmark
- formal optimizer training
- critic/teacher training calls
- blind/formal evaluation
- Terminal-Bench
- family-rule changes
- difficulty-threshold changes
- outcome-driven candidate selection
- task/seed substitution
