# CURRENT TASK — Commit Batch-2 Freeze, Then Run H8 Screening

> Supervisor protocol:
> `docs/131_FORMAL_V23_BATCH2_PRE_QWEN_FREEZE_AND_SCREEN.md`
>
> Protocol commit:
> `2f4ff56a183ed05a58bab62090fb44abaf002a82`
>
> Parent expansion protocol:
> `docs/130_FORMAL_V23_BATCH1_SEAL_AND_BATCH2_EXPANSION.md`
>
> Master experiment protocol:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`

## Current Batch-2 state

Qualification is complete:

- encountered candidates = 43
- BUILD_PASS = 43 / 43
- RUNTIME_QUALIFIED = 32
- RUNTIME_QUALIFICATION_FAILED = 11
- qualification retries = 0
- Batch-2 H8 screening = 0 / 256
- Batch-2 target-model calls = 0
- optimizer/critic/teacher/blind/formal evaluation = 0
- free bytes ~= 1,499,527,118,848

Runner stopped correctly at:

`BATCH2_PRE_QWEN_FREEZE_READY_STOP`

## Execute now

NO Qwen call until the freeze is committed and reverse-verified.

1. From a clean latest-main worktree/clone, copy the already-generated Batch-2
   qualification/freeze artifacts byte-for-byte.
2. Do not rerun qualification.
3. Verify:
   - 32 selected RUNTIME_QUALIFIED
   - 11 qualification failures
   - 43/43 BUILD_PASS
   - no qualification retries
   - global ranks 129..160
   - 256 rollout keys
   - seeds 71024..71279
   - unchanged family classifier
   - source/task-tree/metadata/SIF/runtime identities
   - no Batch-0/1 overlap
   - no DEV/blind overlap
   - all Batch-2 pre-Qwen model/training/eval counters = 0
4. Read the FULL canonical SHA256 from the generated Batch-2 screening manifest
   (reported prefix `adb123ef...`), recompute it, and preserve it exactly.
5. Commit/push all Batch-2 pre-Qwen manifests/ledgers + compact freeze report to
   GitHub main.
6. Fetch the committed files back from GitHub and verify raw hashes plus the
   full canonical manifest SHA256.
7. Record:
   `BATCH2_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`
8. Only then launch Batch-2 H8 screening:
   - 32 tasks x 8
   - ranks 129..160
   - seeds 71024..71279
   - exact frozen Qwen3-8B/H8/runtime/sampling/parser/verifier contract
9. Run to 256/256 unless an existing hard STOP gate fires.
10. Seal Batch-2 and recompute cumulative Protocol-109 quantity/diversity gates.
11. If still unmet and cumulative screened tasks <256, continue another
    deterministic +32 batch automatically.
12. If gates pass, continue Protocol-123 to pool freeze -> DEV benchmark ->
    automatic N selection -> formal training.

## Historical counters before Batch-2 Qwen

Cumulative Formal-v2.3:

- canonical outcomes = 1024
- target-model attempts = 1026
- infrastructure failures/retries = 2 / 2

Batch-2 local before Qwen:

- canonical outcomes = 0
- target-model attempts = 0
- infrastructure failures/retries = 0 / 0

## Hard rules

Do not:

- call Qwen before reverse-verified freeze
- rerun qualification
- reclassify failed qualification tasks
- reorder selected tasks by family/difficulty
- resample valid outcomes
- silently retry a future infra-failed key
- start DEV/training/blind/Terminal-Bench early

Storage guard remains 1.1 TB.

Healthy deterministic progression does not require another Supervisor
round-trip.
