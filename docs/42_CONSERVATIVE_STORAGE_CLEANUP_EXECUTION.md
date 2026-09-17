# Conservative Storage Cleanup #1

Status: `PASS`

Authorization: `SUPERVISOR_APPROVED_EXACT_FOUR_DUPLICATES`

Audit prerequisite: `2f3ed841231860cd7fd741eac92c029cf1c0e90b`

## Scope

Only the following four exact, previously hash-proven duplicate directories
were removed:

1. `/mnt/data/ywj/turn_credit_pilot_v1/runs/baseline/seed_29/exports/global_step_6`
2. `/mnt/data/ywj/turn_credit_pilot_v1/runs/nll_turn/seed_29/exports/global_step_6`
3. `/mnt/data/ywj/turn_credit_pilot_v1/runs/hindsight/seed_13/exports/global_step_6`
4. `/mnt/data/ywj/turn_credit_pilot_v1/runs/hindsight/seed_29/exports/global_step_6`

No glob, wildcard, parent-directory deletion, `find -delete`, or expanded
cleanup scope was used.

## Pre-delete gates

- Audit commit `2f3ed84` was an ancestor of the local HEAD.
- All four candidates were owned by `ywj:ywj` and measured
  `32,778,985,472` bytes each.
- All four canonical `global_step_5` directories existed with seven weight
  shards each.
- Immediate pre-delete rechecks passed for all four metadata files and all
  seven safetensors shards in every pair.
- No user process had a candidate as cwd, command argument, or open file.

## Result

| Measurement | Bytes | Decimal |
|---|---:|---:|
| Free before | 409,865,412,608 | 409.865 GB |
| Free after | 540,981,354,496 | 540.981 GB |
| Actual reclaim | 131,115,941,888 | 131.116 GB |
| Expected reclaim | 131,115,941,888 | 131.116 GB |
| Difference | 0 | 0 GB |

After each deletion, the exact candidate path was absent and the
corresponding canonical step5 remained present with all seven shards.

The four canonical step5 exports were then independently checked against the
archived inventory shard hashes; all four passed.

## Protected scope verification

- Task16 touched: **NO**
- Formal POC touched: **NO**
- RLSD historical runs touched: **NO**
- Fourway touched: **NO**
- Processes killed: **NONE**
- Training started: **NO**
- Evaluation started: **NO**

The stale Apptainer/fakeroot/apt processes and the unrelated AgentWorld
processes were not modified.

The detailed machine-readable record is
`docs/evidence/storage/cleanup_001_execution.json`.

