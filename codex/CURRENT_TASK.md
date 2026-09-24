# CURRENT TASK — Re-Seal Batch-0 With Corrected Family Counts, Then Expand

> Supervisor correction:
> `docs/119_FORMAL_V23_BATCH0_FAMILY_COUNT_CORRECTION.md`
>
> Correction commit:
> `974fdfea839abca57cf671e67316407f0ec3800e`
>
> Parent expansion protocol:
> `docs/118_FORMAL_V23_H8_EXPANSION_PROTOCOL.md`

## Current status

The prior Batch-0 seal STOP was caused by a Supervisor transcription error in
the expected family aggregate, not by a scientific-data inconsistency.

Frozen identity verification confirms rank74 / ordered_index230 /
`task_000000_86043975` is `TEXT_PROCESSING`.

Use the canonical 768-row server ledger as the authority for reward/success
counts. Use the frozen family manifest as the authority for primary family.

## Correct expected CORE_MIXED family counts

- DATA_PROCESSING = 3
- TEXT_PROCESSING = 1
- SCRIPTING_AUTOMATION = 4
- ARCHIVE_COMPRESSION = 5
- DATABASE_OPERATIONS = 1
- FILE_OPERATIONS = 0
- LOG_MANAGEMENT = 0
- SYSTEM_TOOLING_OTHER = 6
- TOTAL CORE_MIXED = 20

The scientific conclusion is unchanged:

- quantity gate fails: 20 < 32
- diversity gate fails: only 3 native families have >=3 CORE_MIXED, need 6

## Execute

1. Re-run only the Batch-0 seal/aggregation check from the already-complete
   canonical ledger.
2. Do NOT rerun any Batch-0 model call.
3. Join ledger and family data strictly by task_id + screen_rank +
   ordered_index.
4. If all corrected checks pass, record:
   `FORMAL_H8_BATCH0_SEALED_CORRECTED_COUNTS`
5. Commit/push the Batch-0 seal artifacts.
6. Continue Protocol 118 Batch-1 construction and screening:
   - ordered_index >256
   - deterministic ascending stream
   - model-free r2 qualification
   - collect exactly 32 RUNTIME_QUALIFIED candidates
   - freeze source/hash/family before Qwen
   - global ranks 97..128
   - seeds 70768..71023
   - H8 x8
7. Continue later +32 batches automatically if gates remain unmet, up to the
   256-candidate cap.

## Still forbidden

- any Batch-0 rerun
- family relabeling
- classifier changes
- task/seed substitution
- formal training
- DEV training benchmark
- blind model calls
- H16 screening
- formal evaluation
- Terminal-Bench

Stop only on the existing Protocol-118 integrity/storage/infra gates or when
screening completes.
