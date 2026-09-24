# Formal v2.3 — Batch-0 Seal Count Correction Amendment

Date: 2026-09-24

## 0. Reason for amendment

Protocol 118 contained one Supervisor transcription error in the expected
Batch-0 CORE_MIXED family-count table.

This amendment does NOT change:

- any task identity;
- any target-model outcome;
- any family classifier rule;
- any frozen family label;
- any difficulty band;
- any screening threshold;
- any seed;
- any rollout;
- any quantity/diversity target.

The error was only in the human-written expected aggregate counts used by the
Batch-0 seal gate.

The authoritative sources are:

1. the frozen family manifest;
2. the frozen execution manifest;
3. the canonical 768-row rollout ledger.

Chat-transcribed per-rank success lists are non-authoritative and must not be
used as a seal gate when they disagree with the canonical ledger.

---

## 1. Verified frozen identity

GitHub verification confirms:

- screen_rank = 74;
- ordered_index = 230;
- task_id = `task_000000_86043975`;
- frozen primary_family = `TEXT_PROCESSING`;
- frozen task-tree SHA256 =
  `528b32c45d8bbb4c2973b0be5f78c46b621bda553489d0679769a3cbc5042a40`;
- family assignment was model-free/outcome-independent;
- both the family manifest and execution manifest agree on
  `TEXT_PROCESSING`.

The server canonical ledger reports this task as 2/8, therefore it is
CORE_MIXED under the already-frozen 2..6/8 rule.

No relabeling occurred.

---

## 2. Corrected Batch-0 CORE_MIXED family counts

Replace the erroneous expected table in Protocol 118 with:

- DATA_PROCESSING = 3
- TEXT_PROCESSING = 1
- SCRIPTING_AUTOMATION = 4
- ARCHIVE_COMPRESSION = 5
- DATABASE_OPERATIONS = 1
- FILE_OPERATIONS = 0
- LOG_MANAGEMENT = 0
- SYSTEM_TOOLING_OTHER = 6

Total:

`20 CORE_MIXED`

This correction preserves the already-reported total CORE_MIXED count of 20.

---

## 3. Diversity-gate consequence

The Batch-0 scientific decision is unchanged.

Native families with at least 3 CORE_MIXED tasks are:

- DATA_PROCESSING = 3
- SCRIPTING_AUTOMATION = 4
- ARCHIVE_COMPRESSION = 5

Thus:

- native families satisfying >=3 CORE_MIXED = 3;
- required = 6.

Quantity is also insufficient:

- CORE_MIXED = 20;
- required >=32.

Therefore Batch-0 still fails both the quantity and diversity completion gates
and deterministic expansion remains required.

---

## 4. Batch-0 seal authority

Resume the Batch-0 seal using the canonical server ledger as the authority for:

- per-rank success counts;
- reward totals;
- difficulty bands;
- CORE_MIXED membership.

Use the frozen family manifest as the authority for:

- primary family.

Join strictly by:

- task_id;
- screen_rank;
- ordered_index.

If those three identity fields disagree across artifacts, STOP with:

`FORMAL_H8_BATCH0_IDENTITY_MISMATCH`

Otherwise the corrected aggregate family counts above are expected.

The previously reported global Batch-0 checks remain expected:

- 96 unique tasks;
- 768 unique rollout keys;
- exactly 8 valid outcomes/task;
- reward=1: 153;
- reward=0: 615;
- CORE_MIXED: 20;
- FLOOR: 60;
- HARD_RESERVE: 6;
- NEAR_CEILING: 10;
- target-model attempts: 769;
- infrastructure failures/retries: 1/1;
- optimizer/critic/teacher/formal evaluation: 0;
- no blind overlap.

---

## 5. Seal and continue

If the corrected Batch-0 seal passes:

status:

`FORMAL_H8_BATCH0_SEALED_CORRECTED_COUNTS`

Commit/push the Batch-0 seal artifacts.

Then continue Protocol 118 exactly as already frozen:

- ordered_index >256;
- deterministic ascending candidate stream;
- model-free r2 qualification;
- exactly 32 newly qualified tasks per expansion batch;
- unchanged classifier;
- source/hash freeze before Qwen;
- H8 x8;
- cumulative quantity+diversity gate;
- continue +32 until success or 256 screened candidates.

No additional Supervisor round-trip is needed for a healthy Batch-1 start.

---

## 6. Forbidden

Do NOT:

- alter rank74 family;
- alter rank74 reward outcomes;
- re-run any Batch-0 canonical key;
- edit classifier rules;
- reclassify any task based on rewards;
- start training;
- start DEV training benchmark;
- call blind tasks;
- change H8 or difficulty bands.

This amendment corrects only a Supervisor aggregate-count transcription error.
