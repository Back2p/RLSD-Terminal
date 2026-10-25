# Task117-v12 Step3 CPU export closeout

**Status:** `CPU_HF_EXPORT_COMPLETE / STRUCTURAL_VALIDATION_PASS / HF_WEIGHTED_LOAD_NOT_RUN / DEV40_NOT_RUN`

The one-time export was executed under the conditional authorization in [Issue #26 comment 6398646392](https://github.com/Back2p/RLSD-Terminal/issues/26#issuecomment-6398646392). The original Task117-v12 training run remains `TRAINING_FAILED / ONE_SHOT_CONSUMED`; no training resume or retry occurred.

## What ran

- Execution commit: `170ddd4c9b241e680ad29a206578111b1d42b02a`; server checkout was detached at this commit and clean.
- Exporter SHA256: `8610efab4d1a51bdfece05fc8bc6a8c9ca07d2d5b88cfdd7c98bb4cca232fda4`.
- Run ID: `task117-v12-step3-hf-export-20261025`.
- Source: `/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/checkpoints/global_step_3`.
- Output: `/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3`.
- Export process exit code: `0`; persistent tmux session exited; staging directory removed by atomic publish.
- Only the four policy MODEL shards and nine allowlisted metadata/tokenizer/template files were read. Optimizer shards: **0 reads**.
- No training, optimizer, backward, rollout, Verifier, Critic, Teacher, GPU, HF weighted `from_pretrained` load, model forward, Hub access/upload, or DEV40 was run.

## Integrity and resources

- Fresh preclaim `--validate-only`: `CPU_EXPORT_ADAPTER_PASS`; four source shard hashes and nine metadata hashes matched the frozen manifests; 399 FP32 tensors merged on CPU and matched the Qwen3 HF meta architecture key/shape set.
- Actual export: 399 tensor keys; key-by-key shapes and FP32 dtype passed the exporter’s safetensors validation.
- `model.safetensors`: 32,762,987,816 bytes; independently recomputed SHA256 `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`, matching the exporter manifest.
- Deterministic source-to-output value spot-check: 9 rows across `lm_head.weight`, `model.layers.24.self_attn.v_proj.weight`, and `model.norm.weight`; all exactly equal.
- Nine copied config/tokenizer/template files: all hashes matched the source metadata manifest.
- Output tree: 32,778,873,812 bytes, 11 files.
- At claim creation: available RAM 511,872,368,640 bytes; `/mnt/data` free 596,808,036,352 bytes. After export: available RAM 511,894,568,960 bytes; `/mnt/data` free 564,029,100,032 bytes.
- The export process forced `CUDA_VISIBLE_DEVICES=`; `torch.cuda.is_available()` and `torch.cuda.is_initialized()` were both false.

## Frozen evidence identities

- Claim SHA256: `a835c910a765f0b3eb69040bbb8826f59d8d0f16dcd202a04bb72f04458d0f76`.
- Authorization plan SHA256: `6a469f189a8f841ec055dda905fabf3d542600fd7f3814205dad701ac4964cb1`.
- Export log SHA256: `5ed69a893109080f15761d5600ceec3bfbc6f7fb1e5938e8b57474b3ba429568`.
- Preclaim validation log SHA256: `618da434c0629d7bb3c335a85d4fc9becfcb7d69356b2e02d697ff852010d7a2`.
- Post-export integrity receipt SHA256: `bbc3414bc941f26ffbe06d0cb1ffa8e5420ee84113b82d2f7f09919b9e87dfbd`.
- HF export manifest SHA256: `dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e`.
- Source model manifest SHA256: `a9c0d070dfc97ab9ed4680f7d56eb5878dc7da1d4e213f0c73fd4d965403e250`.
- Metadata manifest SHA256: `311ffadd29d9ef5cf4d83c9e5ff5de8b420ad8c0ed373167ff1bad24f1cc8ad6`.

The accepted rank-3 erratum remains explicit: the old audit recorded a 63-character SHA prefix; the current full digest ends in `...23b1a`. The historical audit was not edited.

**Scientific boundary:** `INIT_IDENTITY_UNPROVEN` remains unchanged. This export is not proof of byte-equivalence to the historical 70% initialization or of an RLSD causal gain. HF weighted model loadability and DEV40 require separate authorization.
