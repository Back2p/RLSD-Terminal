# R3 attempt03 OOM: model-free RMSNorm kernel probe

- Date: 2026-10-03 (Asia/Shanghai)
- Scope: diagnose the preserved first-forward OOM without resuming or changing attempt03
- Status: operator-level candidate identified; full FSDP qualification and any new SFT run are not authorized by Protocol185

## Immutable experiment boundary

Attempt03 remains closed under Protocol185. Its `RUN_STARTED.json`, four rank model-load attestations, and OOM log were not changed. No model was loaded or instantiated in this probe; no generation, full-model forward, optimizer update, endpoint, critic, or teacher activity occurred. The probe ran only a synthetic standalone Qwen3 RMSNorm module and, in one test, read one 4,096-element RMSNorm tensor from the frozen safetensors shard.

The unchanged scientific profile under review is seed17, the frozen 19-example N20 manifest, Qwen3-8B, LR `1e-6`, three epochs, global batch four, 15 updates, BF16 forward/backward, full-parameter AdamW/FSDP training, action-only loss, and the same paired endpoint. Any later run must use a new attempt root and a separately sealed recovery plan; it must never resume or reuse attempt03.

## Host and exact runtime sources

Read-only host checks identified `lh4090-node031`, Python `3.12.14`, PyTorch `2.7.0+cu128`, Transformers `4.53.0`, and FlashAttention `2.8.0.post2`. The attempt03 source attests four FSDP ranks, BF16 compute, `FULL_SHARD`, CPU parameter offload, and gradient checkpointing.

The installed Transformers `modeling_qwen3.py` has SHA256 `c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff`. Its `Qwen3RMSNorm.forward` is the same sequence exercised here: cast input to FP32, square/mean, multiply by reciprocal RMS, cast back to input dtype, then multiply by the learned weight. The installed FlashAttention `ops/layer_norm.py` imports a separate `dropout_layer_norm` extension; no such extension was present in the bound virtualenv search paths, so `flash_attn.ops.rms_norm` is not an immediately usable fused replacement in this runtime. PyTorch 2.7.0's `torch.rms_norm` entry point exists, but its pinned native implementation is a composition of upcast, power, mean, reciprocal-square-root, multiply, and cast operations rather than a demonstrated low-memory fused kernel.

## Probe method

On physical GPU 0, with no matching training process and zero GPU memory allocated before the probe, the exact installed `Qwen3RMSNorm.forward` body was tested in two forms:

1. unmodified eager forward;
2. that same bound forward wrapped with `torch.compile(fullgraph=True, dynamic=True)`.

The same seeded BF16 inputs were used in both paths at `[1, 3903, 4096]` (the rank-1 failing row) and `[1, 5269, 4096]` (the frozen dataset maximum). Forward and backward were exercised using a synthetic scalar loss. The compile cache was isolated under `/tmp/r3-rmsnorm-probe.2FblVM`; no experiment output root was touched.

A second comparison used the actual checkpoint tensor `model.layers.0.input_layernorm.weight` read alone from `model-00001-of-00005.safetensors` through `safetensors.safe_open`; the Qwen3-8B model was not instantiated. The tensor was BF16 and bound by SHA256 `00695bad97c2abc77a9d1ce57e4d4a5e5c2b574387fcb4029ef5ce12239b2530`. Eager and compiled paths used identical input and weight values at both tested lengths.

## Results

| Shape | Weight | Eager peak allocated | Compiled peak allocated | Reduction | Max abs output diff | Mean abs output diff | Max abs input-grad diff | Max abs weight-grad diff |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `[1,3903,4096]` | checkpoint layer-0 weight | 479,625,728 B | 383,705,600 B | 95,920,128 B (91.5 MiB) | 0.0004883 | 0.00001290 | 4.55e-12 | 5.96e-8 |
| `[1,5269,4096]` | checkpoint layer-0 weight | 650,115,072 B | 519,747,584 B | 130,367,488 B (124.3 MiB) | 0.0004883 | 0.00001282 | 2.73e-12 | 5.96e-8 |

The follow-up four-rank model-free compatibility probe used `torchrun` on physical GPUs 0–3. It wrapped a standalone `Qwen3RMSNorm` in FSDP with `FULL_SHARD`, BF16 parameter/reduce/buffer precision, CPU parameter offload, `use_orig_params=True`, and non-reentrant activation checkpointing around the norm. Each rank used the same frozen checkpoint norm tensor and exercised both sequence lengths. All four ranks reported finite outputs and input gradients for both lengths; each rank reported peak allocated bytes of 383,689,728 for length 3,903 and 519,726,080 for length 5,269. The probe performed zero full-model loads/forwards, generation, optimizer updates, endpoint trajectories, critic calls, or teacher forwards. It did not load the Qwen3-8B model or construct the full transformer.

With unit weights, outputs were exactly equal at the 3,903-token shape. The checkpoint-weight test had about 73.5% bitwise-equal outputs; the remaining differences were small BF16 numerical differences. This is evidence of numerical closeness for one actual norm vector and two synthetic input lengths, not a proof of full-model or training-trajectory equivalence.

## Interpretation and limits

The result supports a focused hypothesis: compiling only the existing Qwen3 RMSNorm forward can eliminate enough large eager intermediates to reduce isolated peak allocated memory by roughly 92–124 MiB. That exceeds the 32 MiB allocation that failed in attempt03 by a useful margin and is more targeted than changing attention, sequence length, batch, precision, or optimizer.

It does **not** prove that the full four-rank FSDP/CPU-offload/gradient-checkpointed training forward will fit. The probe did not include full-model activations, FSDP all-gathers for transformer layers, logits, optimizer state, or other layers. It also documents a finite numerical difference; a new recovery must bind that runtime change explicitly, freeze tolerance criteria before qualification and retain the passed model-free four-rank FSDP/activation-checkpoint compatibility gate as a required prelaunch gate.

The next safe engineering action is a separately sealed, one-shot attempt04 plan whose only runtime intervention is wrapping the unchanged installed `Qwen3RMSNorm.forward` in `torch.compile(fullgraph=True, dynamic=True)`. It must preserve the scientific inputs/config above, use a new root, prove source/config/data hashes, verify per-rank patch installation, precompile and qualify exact failing/max shapes, and stop permanently if its first model forward or any later step fails. This file itself does not authorize that run.

## Extended four-rank topology preflight

The first expanded harness invocation did not pass: its eager numeric-reference module remained on CPU while its synthetic input was on CUDA. The exception was a model-free harness device mismatch; no Qwen weights/full model were loaded, no attempt04 output root or `RUN_STARTED` was created, and all distributed workers exited. The harness was corrected to place both reference modules on each worker's local GPU, and the same model-free preflight was rerun.

The corrected run used the pinned runtime on `lh4090-node031`, `torch.distributed.run` with four local ranks, the exact installed `Qwen3RMSNorm.forward`, and the checkpoint layer-0 weight bound above. Before the FSDP topology pass, eager and compiled outputs plus input/weight gradients were compared at lengths 3,903 and 5,269 against frozen tolerances: max output absolute difference `6e-4`, mean output absolute difference `1.5e-5`, max input-gradient difference `1e-10`, and max weight-gradient difference `1e-7`. Every rank stayed within those bounds.

The FSDP topology used 36 synthetic decoder blocks, two distinct RMSNorm module instances per block (72 total), `FULL_SHARD`, BF16 mixed precision, CPU parameter offload, `use_orig_params=True`, and non-reentrant activation checkpointing. Each rank completed forward/backward at both frozen sequence lengths with finite loss and gradients. Each rank observed two Dynamo graphs across the two tested lengths, reused over all 72 norm instances; this did not fan out into one graph per norm module. Peak allocated bytes per rank were 2,653,791,232 at length 3,903 and 3,646,571,520 at length 5,269.

The machine-readable result and rejected harness invocation are recorded separately under `docs/evidence/r3_text_reconstructed_20261002/sft_attempt04_compiled_rmsnorm/`. This remains a synthetic RMSNorm/FSDP compatibility check, not a full Qwen3 model forward or proof that the complete SFT step fits. No model, generation, optimizer, critic, teacher, or endpoint activity occurred.
