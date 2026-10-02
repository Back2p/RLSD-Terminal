# R3 SFT Attempt 03 — FlashAttention-2 Runtime Recovery

**Purpose:** complete the already-frozen R3 text-reconstructed N20 SFT-versus-zero-update BASE diagnostic after two pre-update GPU OOMs. This is an engineering recovery for the same single SFT arm, not a new method, seed, dataset, or budget.

## Evidence motivating this narrowly scoped recovery

- Attempt01 OOMed in the first Qwen3-8B training forward before an optimizer update.
- Attempt02 kept the exact same frozen inputs and training fields and enabled only `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`. It again OOMed on the deterministic first batch, rank 1, at `query.contiguous()` while requesting 32 MiB; only 2.62 MiB remained free.
- The failed sample is task `task_000000_4ad2b6d1`, 3,903 input tokens. The frozen 19-example set reaches 5,269 tokens.
- In the pinned Transformers 4.53.0 Qwen3 implementation, the SDPA path makes transposed Q/K/V contiguous. The same pinned runtime has `flash-attn 2.8.0.post2`; Qwen3 declares FlashAttention-2 support, and `flash_attention_2` is registered. A model-free synthetic BF16 GQA kernel smoke at the frozen maximum sequence length 5,269 passed with finite output and 0 bytes allocated after release.

This evidence supports testing the alternate attention backend. It does not prove a full Qwen3-8B forward will fit or that sequence length alone caused the prior OOM.

## Scope and invariant scientific fields

This new attempt is distinct from, and does not alter, the immutable attempt01/02 records. It starts from the exact original Qwen3-8B checkpoint; it never resumes either failed attempt.

The only training-runtime field changed relative to attempt02 is the Hugging Face attention backend passed at model construction: `attn_implementation="flash_attention_2"`. The already-tested allocator setting `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` remains enabled for training; the legacy `PYTORCH_ALLOC_CONF` alias stays unset. The frozen SFT manifest, 19 examples and token IDs, action-only loss/mask, tokenizer, model bytes, seed 17, 3 epochs, global batch 4, 15 updates, LR `1e-6`, optimizer/moments, dtype, FULL_SHARD FSDP, CPU offload, gradient checkpointing, no packing/truncation, and U15-only export remain unchanged. Endpoint evaluation uses the BASE allocator/backend profile and the same frozen 40-key manifest.

The attention kernel can change floating-point rounding. Record and disclose the backend; do not call it byte-identical training. It remains the same mathematical attention and SFT objective, and is used only to make the already-frozen long-context diagnostic executable.

## One-shot attempt03 contract

- Fresh roots only:
  - `runs/sft_attempt03_flashattn_seed17_3epoch/`
  - `runs/endpoint_sft_attempt03_flashattn_u15_seed17_eval40/`
  - `status_sft_attempt03_flashattn/`
- Preserve and hash-check attempt01 and attempt02 `RUN_STARTED.json` markers before every gate.
- The executor must pass only `attn_implementation="flash_attention_2"` into the trainer's otherwise frozen `AutoModelForCausalLM.from_pretrained()` call. It must verify the returned model config reports `_attn_implementation == "flash_attention_2"` on each rank, and fsync a rank-specific attestation before the first training forward.
- The synthetic smoke uses the exact pinned runtime, Qwen3 GQA head geometry (32 query heads, 8 KV heads, 128 head dimension), BF16, causal attention, and the longest frozen sequence. It loads no model weights and is not counted as a model call.
- Model-free tests, compile checks, immutable-input checks, fresh GPU/process/disk audit, and the exact launcher audit must all pass before starting one fresh attempt03 training run.
- If any source/data/backend attestation, runtime gate, training forward, loss, optimizer step, export, or endpoint gate fails, preserve it and stop. There is no attempt04 under this protocol.

## Exact progression gates

1. Tests prove isolated attempt03 paths; fail-closed attention-backend injection; no changes to other `from_pretrained` arguments; and refusal if the loaded config reports another backend.
2. FlashAttention synthetic smoke passes and releases all allocations.
3. Trainer model-free preflight and immediate launch audit verify the exact frozen manifest, JSONL, model inventory/config, trainer sources, attempt01/02 markers, runtime identity, output-root absence, zero activity, and the 1.1 TB disk guard.
4. One four-GPU launch. Require 15/15 optimizer updates, 19 examples × 3 deterministic epochs (57 example exposures), finite loss/gradient/update metrics, no intermediate checkpoints, and a sealed final-only U15 export with model-free loadability validation.
5. Only after U15 seals, run the frozen paired 40-key endpoint with the unchanged evaluator/verifier. Require 40/40 canonical rows with exact `(task_id, eval_slot, eval_seed)` alignment, record parser/runtime/timeout/generation details, and keep all training/update/critic/teacher counters at zero during evaluation.
6. Copy and SHA-verify evidence; report R3 only as single-seed, N20, in-pool preliminary. No held-out, generalization, significance, or capability-bound claims. Do not advance to R4, extra seeds, blind, or Terminal-Bench in this recovery.

## Current authorization boundary

This document authorizes the single, isolated attempt03 runtime recovery described above because the overall active R3 goal remains incomplete and the two earlier runs completed no optimizer update. It does **not** authorize changing scientific fields, resuming prior state, or any additional attempt after attempt03. Any further run after an attempt03 failure requires a new review of the two-week research line.
