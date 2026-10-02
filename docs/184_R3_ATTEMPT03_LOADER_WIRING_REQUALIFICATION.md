# R3 Attempt03 Pre-Launch Loader-Wiring Requalification

**Scope:** a model-free correction to the still-unconsumed Protocol183 attempt03 launch path. This is not a new training attempt: no `RUN_STARTED` marker, Qwen3-8B weight load, training forward, optimizer update, generation, or endpoint has occurred.

## Finding

The first attempt03 synthetic FlashAttention smoke, data/config preflight, and launch audit passed. A final source-path review then found that `r3_train_sft.train()` imports `AutoModelForCausalLM` locally inside the function; it is not a module attribute on `r3_train_sft`. The initial wrapper incorrectly looked up `trainer.AutoModelForCausalLM`. Dispatching that version would have failed before model initialization and would not have applied the backend.

The initial evidence is immutable and remains at `status_sft_attempt03_flashattn/`. The corrected requalification uses a new `status_sft_attempt03_flashattn_recheck1/` directory, verifies the original three gate artifacts against pinned SHA256 values, and reuses the already-passed synthetic kernel smoke by exact hash. It does not overwrite or delete prior evidence or create either training or endpoint output root.

## Narrow correction

Before calling the unchanged trainer function, the executor now imports the pinned Transformers-exported `AutoModelForCausalLM` class, temporarily wraps that class's `from_pretrained`, and then invokes `trainer.train()`. The trainer's local `from transformers import AutoModelForCausalLM` therefore receives the patched same class. The wrapper adds only `attn_implementation="flash_attention_2"`, validates the loaded config, fsyncs a per-rank attestation, and restores the exact original class descriptor after the trainer returns or raises.

All science fields and prior runtime rationale remain as Protocol183: frozen Qwen3-8B bytes, 19 examples/token IDs, action-only loss, seed17, three epochs, global batch4, 15 updates, LR `1e-6`, optimizer/moments, FP32 parameter and optimizer states, BF16 FSDP compute/reduce, FULL_SHARD and CPU offload, gradient checkpointing, no packing/truncation, and U15-only export. The allocator remains `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`; `PYTORCH_ALLOC_CONF` remains unset. Only the runtime attention backend is FA2.

## Requalification gates

1. Focused model-free tests and compilation pass, including a test that exercises the trainer's local import through a fake `transformers` module and verifies loader restoration and per-rank attestation.
2. The original attempt03 preflight, binding, and launch-audit SHA256 values match the pinned values; the prior FlashAttention synthetic smoke remains byte-identical.
3. Fresh recheck preflight and fresh launch audit pass against the pinned training data, model inventory/config, source hashes, runtime, host process/GPU state, disk guard, and absent attempt03 run roots.
4. The backend path in pinned Transformers 4.53.0 is source-checked: FP32 load dtype emits a warning (not a load-time rejection); FSDP's frozen training mixed-precision policy supplies BF16 compute. No model weights are loaded for this source check.
5. Only after all gates pass may the single Protocol183 attempt03 four-rank training dispatch occur. Any failure after `RUN_STARTED` or model initialization consumes the one-shot attempt; preserve evidence and do not start another attempt under Protocol183/184.

## Evidence boundary

The prior failed training attempts remain engineering evidence, not SFT outcomes. A future successful attempt03 remains one-seed, N20, in-pool preliminary evidence; it does not establish held-out generalization, statistical significance, or capability bounds.
