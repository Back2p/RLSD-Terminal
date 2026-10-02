# R3 SFT Attempt 02 — Allocator-Only Engineering Recovery

Date: 2026-10-02

Status: authorized bounded recovery, pending live model-free gates.

## Research-line placement

R3 remains the current two-week diagnostic: test whether the frozen 19
successful, parser-valid, text-reconstructed N20 demonstrations can be learned
by full-parameter Qwen3-8B action-only SFT, compared with the already sealed
zero-update BASE on the same 40 frozen (task_id, eval_slot, eval_seed) keys.
This is a single-seed, in-pool preliminary diagnostic—not held-out
generalization, statistical significance, or a model-capability bound.

Attempt01 loaded the frozen Qwen3-8B weights but OOMed in the first training
forward before loss completion or any optimizer update. It remains preserved
as an engineering failure, not a negative SFT result. The paired BASE remains
22/40. This recovery must not alter or overwrite either record.

## Attempt02 boundary

This document authorizes one distinct engineering-recovery attempt, after
the user directed execution to continue. Attempt02 uses a new output root and
changes exactly one runtime-only variable:

    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

It leaves the Qwen3-8B bytes, the 19-example training JSONL and identities, the
paired 40-key endpoint manifest, seed, order, tokenizer serialization, epochs,
batching, optimizer, LR, precision, FSDP, gradient checkpointing, loss mask,
action-only objective, export policy, evaluation settings, verifier, and
resource guards unchanged. The allocator option changes memory allocation
behavior only; it is bound in a separate attempt record, not inserted into the
scientific TRAINING_CONFIG.

Only these new paths may be used:

- Training: runs/sft_attempt02_seed17_3epoch/
- U15 endpoint: runs/endpoint_sft_attempt02_u15_seed17_eval40/
- Attempt status/evidence: status_sft_attempt02/

Attempt01 remains at runs/sft_seed17_3epoch/ with its immutable
RUN_STARTED.json. No output may be moved, deleted, resumed, or combined.
If attempt02 has any model-consuming failure, preserve its evidence and stop:
there is no attempt03, resume, changed batch/sequence length, dtype, model,
seed, data, optimizer, or training budget under this recovery.

## Frozen training and endpoint contract

- Exact model: /mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B
- Pinned runtime: /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python
  (Python 3.12.14; Torch 2.7.0+cu128; Transformers 4.53.0; vLLM 0.9.2)
- Training data: the byte-frozen selected-19 JSONL and existing training
  manifest; the 19 rows, ordering, token IDs, and action labels must hash-match.
- Seed 17; 3 epochs; 19 examples; global batch 4; target 15 optimizer updates;
  final-only U15 export; no resume.
- AdamW LR 1e-6; frozen betas/epsilon/weight decay and max-grad norm;
  FULL_SHARD FSDP, CPU parameter offload, gradient checkpointing; BF16
  forward/backward and FP32 parameters/optimizer moments; no packing or
  truncation; same action-only global active-token mean objective.
- Endpoint, only after exact U15 export/loadability checks: the existing frozen
  20-task × 2-slot paired manifest, H8, same N20 evaluator/runtime/verifier.
  Endpoint remains zero optimizer updates, critic calls, and teacher forwards.

## Model-free gates before attempt02

1. Preserve and hash-check attempt01 RUN_STARTED.json; require the new
   attempt02 training and endpoint roots, preflight, binding, and launch audit
   to be absent.
2. On lh4090-node031, run a one-byte CUDA allocation with the pinned Torch
   runtime and the exact allocator environment on GPU 0 only. The process must
   report an observed expandable allocator segment, then exit; it loads no
   model and performs no forward, generation, optimizer, critic, teacher, or
   endpoint operation.
3. Run the exact trainer's existing model-free preflight with attempt02-only
   output paths patched by the isolated executor. Bind the exact allocator
   smoke, current pinned trainer source hashes, data/model/paired-manifest
   hashes, unchanged training config, attempt01 marker, free/projected disk,
   1.1 TB guard, process list, and 8-GPU idle snapshot.
4. Run the exact launch-audit helper as a separate pre-model invocation and
   fsync its attestation. It must still record zero model/runtime activity and
   both attempt02 output roots absent.
5. Verify model-free tests and compile checks. No source/config patch to the
   pinned trainer or evaluator is allowed in this recovery; only the
   versioned attempt wrapper and evidence/test additions are new.
6. Immediately before launch, require the fresh audit to pass, at least
   1,100,000,000,000 free bytes after the frozen reservation calculation, all
   eight RTX4090 idle, no conflicting trainer, exact hashes, and absent output
   roots. Do not reclaim storage.

The endpoint must run with PYTORCH_CUDA_ALLOC_CONF and PYTORCH_ALLOC_CONF
unset, matching BASE inference behavior. The allocator override applies only
to attempt02 SFT training.

## Stop and interpretation rules

- If the allocator smoke or any model-free gate fails, do not start training.
- If attempt02 OOMs or otherwise fails after model initialization, preserve the
  run root and stop; no further training retry is authorized here.
- Do not treat attempt01 or a failed attempt02 as zero success or an SFT
  capability result.
- Only a sealed 15/15-update U15 export plus a validated 40/40 paired endpoint
  answers the R3 SFT-versus-BASE question.
- If complete, report the pair as single-seed, N20, in-pool, preliminary; do
  not advance to R4, extra seeds, blind evaluation, or Terminal-Bench in this
  recovery.
