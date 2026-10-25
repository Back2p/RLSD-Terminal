# Task117-v12 Step3 export-only CPU adapter

## Decision

**`CPU_EXPORT_ADAPTER_PASS`** for the isolated CPU shard-consolidation adapter. This does not authorize or claim that an HF export, model load, or DEV40 evaluation has occurred.

The frozen Task117-v12 run remains `TRAINING_FAILED / ONE_SHOT_CONSUMED`. The original `global_step_3` checkpoint, training run, claim, and prior audit were not modified. No export/evaluation claim was created, no output model was written, and no GPU, Trainer, Ray, Verifier, or model forward was started.

## Why CPU consolidation is supported by the actual checkpoint

The pinned SkyRL implementation in the v12 execution environment was inspected directly:

- `skyrl_train/distributed/fsdp_strategy.py:365-435`, `save_ckpt()`: enters `StateDictType.SHARDED_STATE_DICT` with CPU offload and writes separate per-rank `model_world_size_4_rank_N.pt`, optimizer, and extra-state files.
- `:449-530`, `load_ckpt()`: loads each rank's model state and restores it under an active FSDP state context; optimizer loading is conditional. This is a training restore path and is not called by this adapter.
- `:552-602`, `save_hf_model()`: gathers a full state with `get_model_state_dict(... full_state_dict=True, cpu_offload=True)` or the FSDP2 full-state API, saves on rank zero, then executes `dist.barrier()`. The native HF save path therefore requires a live multi-rank FSDP worker collective.
- The repository's `scripts/export_update_final.py` only copies/symlinks an already existing HF tree; it does not convert native FSDP shards.

The actual frozen Step3 policy checkpoint was loaded read-only on CPU. Each of the four model files contains 399 DTensor entries, all placed as `Shard(dim=0)` on mesh `[0,1,2,3]`. For every tensor, the four local shard dimensions sum to its declared global dimension 0, and all non-sharded dimensions, key sets, global shapes, dtype, placement, and mesh agree. Concatenation along dimension 0 produces the HF layout. An HF Qwen3 architecture skeleton constructed on the `meta` device from the local config has the same 399 keys and exact tensor shapes.

The checkpoint tensors are FP32 even though `config.json` declares BF16. The adapter preserves checkpoint values and FP32 storage; it does not silently cast. The frozen Task86 evaluator's explicit BF16 loading behavior remains a later loadability check. The source tokenizer has 151,669 IDs while config vocab is 151,936; the model embedding is padded. Validation requires every tokenizer ID to fit within that embedding rather than incorrectly requiring those counts to be equal.

## Adapter behavior and isolation

`scripts/task117_v12_step3_export_only.py` is independent of SkyRL's Trainer and does not import training modules. It:

1. Forces `CUDA_VISIBLE_DEVICES` empty and fails if CUDA has initialized or remains visible.
2. Verifies the exact four policy model files against the source SHA manifest and nine config/tokenizer/template files against their small-file manifest.
3. Loads only those four model files with `map_location="cpu"`; optimizer and extra-state files are never opened.
4. Rejects a missing rank/key, non-`Shard(0)` placement, wrong mesh, different dtype, incompatible local/global shape, or mismatch with Qwen3 HF keys/shapes.
5. In export mode only, copies the allowlisted config/tokenizer/template files and writes one standard `model.safetensors`. It deliberately does not copy the source `model.safetensors.index.json`, because that index points at the four unrelated source model files. It writes into a new output root through a sibling staging directory and refuses any destination inside the v12 run/checkpoint tree or an existing output path.
6. Requires a fresh export claim bound to the exact checkpoint path, both manifests, destination, script SHA, zero GPU count, run ID, and approval status. `--validate-only` rejects any output or claim argument.

The script has no training, resume, optimizer step, backward, rollout, generator, Verifier, Critic, Teacher, or checkpoint-save call. The AST gate checks these prohibitions. Export mode performs structural safetensors inspection and records output SHA, but an actual weighted `from_pretrained` load and model forward remain explicitly `NOT_RUN` and require later approval/verification.

## Evidence and source-hash note

- `CPU_VALIDATION_RESULT.json`: actual read-only server validation summary.
- `CPU_TEST_LOG.txt`: exact commands and terminal results.
- `STEP3_SOURCE_MODEL_SHA256.json`: four model-shard SHA values copied from the Phase-A audit; `STEP3_METADATA_SOURCE_SHA256.json`: hashes of the nine small metadata/tokenizer files.

All four current model shard sizes match Phase A. Current rank 0–2 SHA values exactly match its table. The archived rank-3 entry has only **63 hex characters**; the current valid SHA256 is `f9b62ea837ad361b5c932cf12eb9d7b97f3e14ff6b9a5659833364ff14523b1a`, exactly the archived value plus a trailing `a`. The old audit was not changed. The new manifest records this explicit erratum; this should be acknowledged when issuing any future export claim rather than described as an exact 64-character historical match.

The full validate-only path rechecked all four current model shard hashes against the corrected manifest, loaded/merged the actual Step3 model tensors in CPU memory, validated the Qwen3 meta-architecture, and wrote no model output. It began with 511,439,470,592 bytes of available RAM; CUDA was hidden and uninitialized.

## Proposed separate execution identities (not created)

### Export-only CPU claim proposal

- Run ID: `task117-v12-step3-hf-export-20261025`
- Root: `/mnt/data/ywj/task117_v12_step3_export_20261025`
- Claim path: `/mnt/data/ywj/task117_v12_step3_export_20261025/status/STEP3_EXPORT_CLAIM.json`
- Output: `/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3`
- Resources: CPU only, zero GPUs; require at least 128 GiB currently available RAM and 48 GiB free output-disk space. Model weights are about 32.8 GB FP32; staging and final rename are on the same output filesystem. Refresh current resource state immediately before any future claim.
- Claim contract checked by the script: schema `TASK117_V12_STEP3_EXPORT_CLAIM_V1`, status `APPROVED_FOR_SINGLE_CPU_EXPORT`, exact run ID/checkpoint path, SHA256 of both manifest files, exact output path, exporter script SHA256, and `max_gpu_count: 0`.

Dry-run command (read-only; already passed):

```bash
cd /mnt/data/ywj/task117_v12_step3_export_cpu_check_20261025
CUDA_VISIBLE_DEVICES= /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
  scripts/task117_v12_step3_export_only.py --validate-only \
  --checkpoint-dir /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/checkpoints/global_step_3 \
  --metadata-root /dev/shm/rlsd_task117_rebuild \
  --checkpoint-manifest handoff/v12_step3_export/STEP3_SOURCE_MODEL_SHA256.json \
  --metadata-manifest handoff/v12_step3_export/STEP3_METADATA_SOURCE_SHA256.json
```

Actual export command (dry-run template only; **not run**):

```bash
cd /mnt/data/ywj/task117_v12_step3_export_cpu_check_20261025
CUDA_VISIBLE_DEVICES= /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
  scripts/task117_v12_step3_export_only.py --execute-export \
  --checkpoint-dir /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/checkpoints/global_step_3 \
  --metadata-root /dev/shm/rlsd_task117_rebuild \
  --checkpoint-manifest handoff/v12_step3_export/STEP3_SOURCE_MODEL_SHA256.json \
  --metadata-manifest handoff/v12_step3_export/STEP3_METADATA_SOURCE_SHA256.json \
  --output-dir /mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3 \
  --claim-record /mnt/data/ywj/task117_v12_step3_export_20261025/status/STEP3_EXPORT_CLAIM.json
```

The export is one CPU-only operation, not a model training run. After it, a separately authorized read-only HF tree/loadability check should bind the output hash, config/tokenizer/template hashes, keys/shapes/dtype and `global_step=3`. `INIT_IDENTITY_UNPROVEN` must remain in the export receipt.

### DEV40 claim proposal (not created or authorized)

- Run ID: `task117-v12-step3-dev40-20261025`
- Root: `/mnt/data/ywj/task117_v12_step3_dev40_20261025`
- Claim path: `/mnt/data/ywj/task117_v12_step3_dev40_20261025/status/STEP3_DEV40_CLAIM.json`
- Protocol: frozen Task86 paired manifest; 10 held-out tasks × 4 slots; BF16, TP=4, temperature 0, max 4,096 generated tokens/turn, up to 8 turns; SIFs read-only. The existing manifest/harness/SIF identities are listed in Phase-A `CHECKPOINT_EXPORT_READINESS.md`; refresh all current files and GPU/resource checks before execution.
- Budget proposal: 4×RTX 4090 for TP=4, one model loaded at a time, at least 128 GiB available RAM and reserve at least 128 GiB disk for logs/artifacts/cache; exact runtime/disk use must be freshly estimated from the evaluator before the separate claim.
- If the reconstructed initialization can be independently identified and loaded, evaluate it and Step3 on the same 40 slots for a paired comparison. Otherwise report Step3 `success/40` alone and show historical 70% and M3 60% only as non-causal context. In either case preserve `INIT_IDENTITY_UNPROVEN`; do not claim an RLSD causal gain or external generalization.

## Current boundary

**No export claim, no HF output, no model-weighted HF load, no DEV40 claim, no DEV40 run, no GPU activity.** The next decision is whether to authorize one fresh CPU export claim, with the rank-3 historical digest erratum explicitly acknowledged.
