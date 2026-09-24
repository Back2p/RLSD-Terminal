# Formal v2.3 H8 Batch-0 — Corrected Result Seal

Date: 2026-09-24  
Status: `FORMAL_H8_BATCH0_SEALED_CORRECTED_COUNTS`

## Outcome

Batch-0 is sealed from the existing canonical server ledger. No Batch-0 Qwen
rollout was rerun. The original Batch-0 outcome ledger remains authoritative
for success counts; the model-call-frozen family manifest remains authoritative
for each task's primary family.

The reconciliation joined all three identity fields:

- `task_id`
- `screen_rank`
- `ordered_index`

The 768 canonical rows contain 96 unique tasks and exactly slots 1–8 for every
task. They match the sealed screening summary task-by-task and slot-by-slot.
The 96 frozen family, execution, and source-resolution records have the same
identity set; family labels and task-tree hashes agree across the manifests.

## Corrected Batch-0 results

| Measure | Result |
| --- | ---: |
| Canonical valid outcomes | 768 / 768 |
| Reward 1 | 153 |
| Reward 0 | 615 |
| Target-model call attempts | 769 |
| Canonical target-model reward rollouts | 768 |
| Infrastructure-failed attempts | 1 |
| Authorized exact infrastructure retries | 1 |

Difficulty bands, computed from the canonical ledger:

| Band | Rule | Tasks |
| --- | --- | ---: |
| `FLOOR` | 0/8 | 60 |
| `HARD_RESERVE` | 1/8 | 6 |
| `CORE_MIXED` | 2–6/8 | 20 |
| `NEAR_CEILING` | 7–8/8 | 10 |

Corrected `CORE_MIXED` counts by the frozen, outcome-independent primary
family manifest:

| Primary family | Tasks |
| --- | ---: |
| `DATA_PROCESSING` | 3 |
| `TEXT_PROCESSING` | 1 |
| `SCRIPTING_AUTOMATION` | 4 |
| `ARCHIVE_COMPRESSION` | 5 |
| `DATABASE_OPERATIONS` | 1 |
| `FILE_OPERATIONS` | 0 |
| `LOG_MANAGEMENT` | 0 |
| `SYSTEM_TOOLING_OTHER` | 6 |
| **Total** | **20** |

The correction changes no task identity, family label, classifier, reward,
band, seed, or threshold. In particular, rank 74 / ordered index 230 /
`task_000000_86043975` is frozen as `TEXT_PROCESSING` in both the type and
execution manifests and has 2/8 successes in the canonical ledger. The stale
family table in Protocol 118 is superseded by the correction in Protocol 119.

The scientific decision is unchanged: `CORE_MIXED` count 20 is below 32, and
only three native families have at least three `CORE_MIXED` tasks
(`DATA_PROCESSING`, `SCRIPTING_AUTOMATION`, and `ARCHIVE_COMPRESSION`), below
the six-family requirement. Batch-0 is sealed but is not a training-pool pass.

## Attempt accounting and boundaries

The event ledger records one lifecycle failure for rank 4 / slot 1 / seed
70024, followed by one authorized exact infrastructure retry after the stdio
lifecycle repair (repair commit `0c61cba6ebe86729b4d00e1307a6933633a9d7d`).
That first attempt did not create a canonical outcome. Therefore the correct
accounting is 769 target-model call attempts but 768 canonical reward
rollouts. No adaptive resampling or duplicate canonical key occurred.

The screened task identities have no overlap with the frozen blind primary
and blind alternate pools. The recorded model-free family freeze preceded
all model calls. Activity counters remain zero for optimizer updates, critic
calls, teacher forwards, blind evaluation trajectories, and formal evaluation
trajectories.

The recorded pre-screen storage gate was 1,515,287,449,600 free bytes. This is
the timestamped gate evidence, not a claim about current free space.

## Reproducibility artifacts

The adjacent `docs/evidence/formal_v23/screening/batch_000_initial_96/`
directory contains the canonical summary and 768-row rollout ledger, the
append-only event ledger, frozen execution/type/source manifests, resolved
configuration, runner log, and storage snapshots. Their SHA-256 values are
recorded in `formal_v23_h8_batch0_seal.json`.

Key frozen hashes:

- canonical screening manifest: `7f803d7f70ac4151fc3bfbeb4d5c96563948053af0d27015548e7af4f7bf6ba4`
- execution manifest: `3b39b0ff450b0073bc664591484e95d720a3937e1ccf23ac3cb460532cf8e55d`
- candidate type manifest: `b39676581cab5ca6f94c89a73060fb3fd168bbc41b71c027c6aa07d64cd17639`
- source-resolution manifest: `f4b80d35681b004c42795e3836ce4cdfb7c417c23439d029c56c1c4fdb28a98d`

## Next step

Batch-0 meets its corrected seal checks, so continue under Protocol 118 as
amended by Protocol 119. Batch-1 must traverse the clean ordered universe
strictly above ordered index 256, qualify candidates model-free in ascending
order, and freeze exactly 32 newly runtime-qualified task identities,
source/SIF/task hashes, and unchanged family labels before the first Qwen
screening request. Batch-1 screening, if and only if that pre-Qwen freeze is
committed and all runtime/storage/integrity gates pass, uses global ranks
97–128, seeds 70768–71023, H8, and eight rollouts per task.

Formal training, DEV training benchmarks, blind model calls, H16 screening,
formal evaluation, and Terminal-Bench remain closed.
