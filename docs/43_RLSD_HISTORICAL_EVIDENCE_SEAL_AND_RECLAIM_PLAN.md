# RLSD Historical Evidence Seal and Reclaim Plan

Audit date: 2026-09-17  
Host: `lh4090-node031`  
Scope: `/mnt/data/ywj/rlsd_reproduction_20260907/runs` only

## Executive result

The read-only evidence seal is complete for the 54 top-level run directories:
9 checkpoint-bearing material runs and 45 metadata-only runs. No file was
deleted, no process was killed, and no training or evaluation was started.

The directory is large because each of the nine material runs saved a full
FSDP actor checkpoint tree even though the training configuration used LoRA
rank 8. Each tree contains eight approximately 4.39 GB
`model_world_size_*` shards, eight optimizer shards, and eight extra-state
shards. `adapter_config.json` is metadata only; no standalone adapter weight
export was found.

The evidence package is intentionally conservative:

- small metadata-only runs have per-run file/tree hashes in
  `docs/evidence/storage/rlsd_historical_runs/non_checkpoint_runs.json`;
- nine material runs have per-run config, log, console, tracker, launch hashes,
  checkpoint composition, purpose, metrics, and reconstruction assessment;
- full model-shard/tree SHA256 output was not recorded into the GitHub package
  in this pass, so all 9 material checkpoint trees remain
  `NEEDS_HASH_VERIFICATION` and are not deletion candidates yet.

## 1. Fresh storage snapshot

| Quantity | Bytes |
|---|---:|
| `/mnt/data` free at audit | 540,981,354,496 |
| `runs/` regular-file bytes | 316,563,264,806 |
| `runs/` `du -sb` including directory overhead | 316,563,600,678 |
| top-level run directories | 54 |
| checkpoint-bearing runs | 9 |
| metadata-only runs | 45 |

The earlier approximate figure `316,565,196,800` was not reused as the exact
result; the fresh read-only snapshot above is the audit value. The difference
is small relative to 316.6 GB and does not change the cleanup classification.

## 2. Run classification

### Material checkpoint runs

All nine are non-canonical engineering assets. They are not Task11/Formal-v1,
Task14, Task16, or fourway primary-result checkpoints. The exact per-run JSON
files contain absolute path, config/log hashes, training steps, final known
metrics, model layout, and recommendation.

| Run | Role/status | Steps | Bytes | Final overall reward | Recommendation |
|---|---|---:|---:|---:|---|
| `rlsd_lora8_bootstrap_step10_20260908` | bootstrap | 10 | 35,181,166,447 | 0.134375 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_bootstrap_teacher2_20260908` | bootstrap | 2 | 35,169,808,293 | 0.0953125 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_bootstrap_cross2_20260908` | bootstrap | 2 | 35,169,801,497 | 0.1265625 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_cpu_sync_smoke2_20260907` | sync test | 2 | 35,174,432,450 | 0 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_deltasync_cross2_20260908` | sync test | 2 | 35,169,803,404 | 0 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_smoke17` | smoke; checkpoint/log step mismatch | 2 / log 1 | 35,156,307,363 | 0.06875 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_smoke18` | smoke | 2 | 35,172,772,610 | 0.109375 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_syncfix_teacher_layout5_20260908` | sync test | 1 | 35,169,381,836 | 0.0359375 | NEEDS_HASH_VERIFICATION |
| `rlsd_lora8_syncfix_teacher_layout7_20260908` | sync test | 1 | 35,169,374,453 | 0.0359375 | NEEDS_HASH_VERIFICATION |

Role totals:

- checkpoint engineering smoke/bootstrap: `175,849,856,210` bytes;
- checkpoint sync tests: `140,682,992,143` bytes;
- all material checkpoint bytes: `316,532,848,353` bytes.

### Metadata-only runs

The remaining 45 runs total `30,416,453` bytes. They include early smoke,
sync, formal-launch/OOM, and aborted attempts; none contains a
`global_step_*` checkpoint tree. Their exact names, bytes, statuses,
deterministic tree hashes, and recommendations are in the aggregate JSON.

| Group | Count | Bytes | Current treatment |
|---|---:|---:|---|
| Explicitly safe failed/OOM/aborted metadata | 20 | included in 15,665,816-byte candidate set | `SAFE_TO_DELETE_AFTER_APPROVAL` |
| Explicitly completed/non-canonical smoke/sync metadata | 7 | included in candidate set | `SAFE_TO_DELETE_AFTER_APPROVAL` |
| Metadata-only runs with insufficient completion evidence | 18 | remainder | `NEEDS_EVIDENCE_SEAL` / `UNKNOWN_DO_NOT_DELETE` |

The 27 directories currently marked safe-after-approval are listed exactly in
`non_checkpoint_runs.json`; this audit itself did not delete them.

## 3. Why the 316.6 GB is large

The nine checkpoint trees contain, in aggregate:

| Component | Bytes |
|---|---:|
| FSDP actor model shards | 315,928,383,888 |
| optimizer shards | 449,138,592 |
| extra-state shards | 1,090,152 |
| Hugging Face metadata/tokenizer files | 127,101,808 |
| `adapter_config.json` files | 7,448 |

The dominant cost is therefore repeated full actor model shards, not the
optimizer or logs. The run configs say LoRA rank 8, but the saved actor trees
are not adapter-only exports. A base model exists at
`/mnt/data/ywj/rlsd_reproduction_20260907/models/Qwen3-VL-8B-Instruct`, yet
the current checkpoint contents do not establish that deleting the model
shards would leave a loadable adapter.

## 4. Reconstruction and duplicate assessment

### LoRA-only recovery

Current answer: **0 verified bytes**.

Every material config is LoRA rank 8, but the checkpoint contains full
`model_world_size_*` shards plus optimizer and extra-state shards. The
`adapter_config.json` files contain configuration only; no standalone
`adapter_model.*` weights were verified. Therefore:

- base model exists: yes;
- adapter metadata exists: usually yes;
- standalone adapter weights sufficient for recovery: not verified;
- merge-produced full copy proven redundant: no;
- safe “keep adapter, delete full copy” recommendation: none in this pass.

### Full-model duplicates

No full-model duplicate is marked high-confidence. Equal shard sizes and
similar run configurations are not a duplicate proof. Complete model-shard
and checkpoint-tree SHA256 evidence must be recorded before treating any of
the nine trees as a deletion candidate.

## 5. Deletion recommendations

### Can be considered in the next approval round

Only the 27 metadata-only directories whose JSON recommendation is
`SAFE_TO_DELETE_AFTER_APPROVAL` should enter the next deletion review. They
are small (15,665,816 bytes total), non-canonical, have no checkpoint tree,
and have per-run tree hashes sealed in the repository.

Expected free after that conservative approved cleanup:

`540,981,354,496 + 15,665,816 = 540,997,020,312` bytes.

This is an estimate; current free space remains `540,981,354,496` because no
deletion occurred.

### Must remain blocked

- all nine material checkpoint trees: `NEEDS_HASH_VERIFICATION`;
- the 18 insufficient-evidence metadata-only runs:
  `NEEDS_EVIDENCE_SEAL` or `UNKNOWN_DO_NOT_DELETE`;
- all directories outside this task scope, especially Task16,
  `formal_poc_v1`, and `fourway_20260908`.

## 6. Impact on scientific assets

Deleting only the approved metadata-only candidates after a separate review
would not affect the RLSD reproduction conclusion, Formal v1, Task14, or
Task16: they are not canonical result checkpoints. It would discard raw
engineering-launch logs, but their identity, status, sizes, and tree hashes
would remain in the compact evidence package.

Deleting any material checkpoint could affect replay/debugging of the old RLSD
engineering path. It would not alter the reported formal results, but it
should not happen until full shard hashes and a final dependency check are
sealed. No material deletion is authorized by this report.

## 7. Formal-v2 free-space scenarios

Using the current free-space snapshot and the earlier planning estimates of
349 GB for 3 arms × 3 seeds, 382 GB for 2 arms × 5 seeds, and 546 GB for 3
arms × 5 seeds:

| Additional release | Free after release | Margin vs 3×3 | Margin vs 2×5 | Margin vs 3×5 |
|---:|---:|---:|---:|---:|
| 0 GB | 540.98 GB | 191.98 GB | 158.98 GB | -5.02 GB |
| 100 GB | 640.98 GB | 291.98 GB | 258.98 GB | 94.98 GB |
| 200 GB | 740.98 GB | 391.98 GB | 358.98 GB | 194.98 GB |
| 300 GB | 840.98 GB | 491.98 GB | 458.98 GB | 294.98 GB |

These are planning margins, not a new experiment authorization.

## 8. Audit conclusion

`PASS_WITH_MATERIAL_HASH_GATE_BLOCKED`

The historical RLSD directory has been enumerated and compactly sealed for
the purposes of a safe cleanup plan. The only immediate high-confidence
reclaim set is metadata-only and small. The approximately 316.5 GB of
checkpoint material is plausibly reclaimable because it is non-canonical
engineering output, but it is not yet marked safe: full model-shard/tree hash
evidence and final approval are still required.

Files deleted: **NONE**  
Processes killed: **NONE**  
Training/evaluation started: **NO**
