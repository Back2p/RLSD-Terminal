# Historical Checkpoint Evidence and Reclaimability Audit

Audit status: `PASS_WITH_RECLAIM_PLAN`

Scope: read-only audit of the user's historical assets under
`/mnt/data/ywj`. No training, rollout, evaluation, deletion, or process stop
was performed.

## 1. Result

The storage pressure is historical checkpoint accumulation, not Task16.
The first high-confidence reclaim candidate is four superseded
`turn_credit_pilot_v1` `global_step_6` exports. Each was compared with the
corresponding canonical `global_step_5` export using metadata hashes and all
seven safetensors shard SHA256 values.

| Scope | Bytes | Decision |
|---|---:|---|
| `/mnt/data` free | 409,865,412,608 | current snapshot |
| `/mnt/data/ywj` visible `du` | 2,971,453,886,464 | current snapshot |
| Turn-credit exact duplicate candidates | 131,115,941,888 | `SAFE_TO_DELETE_AFTER_APPROVAL` |
| RLSD historical run collection | 316,565,196,800 | possible, evidence/hash seal incomplete |
| Fourway non-primary candidate groups | 425,485,664,256 | possible, evidence/hash seal incomplete |
| `formal_poc_v1` | 329,491,017,728 | keep; formal result assets |
| `/mnt/data/ywj/.cache` | 8,135,421,952 | rebuildable candidate, process check required |

The conservative cleanup would raise nominal free space to
`540,981,354,496` bytes, but nothing was deleted in this audit.

## 2. Exact turn-credit duplicate proof

The following four pairs are byte-for-byte identical at the file level. The
canonical side is the `global_step_5` export used by the Task14 report; the
`global_step_6` side is the superseded duplicate.

- `baseline/seed_29`: step6 duplicates step5
- `nll_turn/seed_29`: step6 duplicates step5
- `hindsight/seed_13`: step6 duplicates step5
- `hindsight/seed_29`: step6 duplicates step5

For every pair, `config.json`, `model.safetensors.index.json`,
`tokenizer_config.json`, and `generation_config.json` matched. All seven
weight shard hashes matched. The complete machine-readable hash evidence is
in `docs/evidence/storage/historical_storage_inventory.json`.

These are only deletion candidates. Approval is still required before any
server mutation.

## 3. Historical RLSD collection

`/mnt/data/ywj/rlsd_reproduction_20260907/runs` contains
`316,565,196,800` bytes. Nine material checkpoint runs account for
`316,534,067,200` bytes; the remainder is small run metadata.

The material runs are exploratory LoRA/smoke or bootstrap runs, including
`rlsd_lora8_bootstrap_step10_20260908`, `rlsd_lora8_bootstrap_teacher2_20260908`,
`rlsd_lora8_bootstrap_cross2_20260908`, `rlsd_lora8_deltasync_cross2_20260908`,
`rlsd_lora8_cpu_sync_smoke2_20260907`, `rlsd_lora8_smoke17`,
`rlsd_lora8_smoke18`, and the two teacher-layout syncfix runs.

Some have compact GitHub evidence under the sibling
`rlsd_reproduction_20260907/evidence/remote_runs/` tree; others do not have a
complete local evidence bundle. No full canonical model/adapter hash was
sealed for this collection. Therefore the collection is not
`SAFE_TO_DELETE_AFTER_APPROVAL` yet. The inventory marks the subset with
missing evidence as `NEEDS_EVIDENCE_SEAL` and the rest as
`NEEDS_HASH_COMPARISON`.

## 4. Fourway collection

`/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs` contains
`1,458,362,769,408` bytes.

The following primary result assets remain protected:

- `rlsd_fixed4096_pair100_v1`
- `rlsd_pair100_fixedlambda_v1`
- `rlsd_pair100_v1_fix1`
- `grpo_pair100_v1`
- `grpo_fixed4096_pair100_v2` (stopped after step60, with evidence)
- `rlsd_opsd_transfer_100_20260912`
- `grpo_opsd_transfer_100_20260912`
- `math_rlsd_fixed3072_100_v1`
- `math_grpo_fixed3072_100_v2`
- `math_rlsd100_v1`

Three full-4B smoke trees and five 35-GB smoke trees together account for
`340,373,495,808` bytes and are possible reclaim candidates only after their
compact evidence, purpose, and canonical artifact identity are sealed.
Qualification/diagnostic trees account for `84,987,158,528` bytes and remain
in the same evidence-first state. No fourway checkpoint was deleted.

## 5. Formal POC and caches

`formal_poc_v1` remains protected. Its ten final exports are formal Task11
result assets; its evaluation views are pointer/symlink-style views rather
than ten additional materialized model copies. No formal result tree was
deleted.

The user cache is about 8.135 GB, mostly pip, Hugging Face, and vLLM cache.
It is a possible rebuildable candidate, but it was not deleted because active
user processes and future experiments still need a process-aware check.

## 6. Stale process audit

No process was killed. The following user-owned processes were observed:

| PIDs | Association | Status |
|---|---|---|
| `1771687`, `1771695` | old Apptainer apt install attached to a Task16 generated SIF/build log | `STALE_SAFE_TO_STOP_AFTER_APPROVAL` |
| `3399148`, `3399227`, `3399256`, `3399531`, `3399536` | old fakeroot Apptainer build under `rlsd_terminal_fakeroot_helper_retry` / runtime10 base-image paths | `STALE_SAFE_TO_STOP_AFTER_APPROVAL` |
| `1297595`, `1327602` | long-running AgentWorld/loopback service | `UNKNOWN; DO_NOT_TOUCH` |

The stale apt processes held about 165 MB of deleted-open files in aggregate;
this is not the main disk pressure. Any stop requires a separate explicit
approval and a final process/ownership check.

## 7. Cleanup tiers

### Conservative

After explicit approval, remove only the four verified duplicate
`global_step_6` trees. Nominal reclaim: `131,115,941,888` bytes.

### Moderate

After an append-only evidence seal and, where required, a full canonical
artifact hash, consider the old RLSD smoke collection and the fourway smoke
and qualification groups. Their nominal upper bound is recorded in the
inventory, not treated as immediately safe.

### Aggressive

Not recommended in this audit. This would downgrade or remove historical
formal checkpoints, which would weaken replayability and should require a
separate scientific-asset decision.

## 8. Safety conclusion

No files were deleted. No process was killed. No system configuration was
changed. The next safe action is supervisor approval for the four exact
duplicate trees, followed by a fresh `df`, ownership, process, and hash
manifest check before deletion.

