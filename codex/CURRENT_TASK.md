# CURRENT TASK — Seal Storage PASS and Run Diversity-Aware H8 Screening

> Supervisor protocol:
> `docs/114_FORMAL_V23_STORAGE_SEAL_AND_H8_SCREEN_PROTOCOL.md`
>
> Protocol commit:
> `19329f70ab2950cede0acb0c398e24d8bf7c1e1d`

## Status

Formal main training remains CLOSED.

## Phase A — seal cleanup result

Verify and seal the completed cleanup result first.

Expected server ledger:

`/mnt/data/ywj/formal_v23_process_resolution_ledger_20260922.json`

Expected SHA256:

`5ec952bbd59c00ab26fb250e71bcd6728f8ee2d0b6a6e8fdb1f496f0f342481f`

Expected final available bytes:

`1,515,289,047,040`

If integrity passes, record:

`FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB_SEALED`

If not, STOP.

## Phase B — diversity-aware H8 screening

Only after Phase A passes:

- freeze model-free family labels;
- screen initial 96 tasks;
- H8 only;
- 8 rollouts/task;
- expand +32 deterministically if needed;
- maximum 256 screened candidates.

Difficulty bands remain:

- 0/8 FLOOR
- 1/8 HARD_RESERVE
- 2..6/8 CORE_MIXED
- 7..8/8 NEAR_CEILING

Completion target:

- >=32 CORE_MIXED;
- >=6 native families;
- >=3 CORE_MIXED per counted family;
- deterministic type-balanced 32-task subset constructible.

## Storage guard

Record free space after each screening batch.

If free space <1.1 TB, STOP before another batch.

Do not touch fourway automatically.

## Forbidden

- formal training / optimizer updates
- DEV training benchmark
- blind model calls
- formal evaluation
- Terminal-Bench
- H16 screening
- task threshold changes
- reward-based resampling
- AgentWorld changes
- fourway deletion

## Deliverables

Create/commit/push everything required by Protocol 114.

Then STOP.

Do not begin the DEV 1-update benchmark automatically.
