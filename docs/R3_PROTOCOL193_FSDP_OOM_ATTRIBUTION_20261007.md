# Protocol193 first-batch FSDP OOM attribution — 2026-10-07

Status: **read-only engineering attribution; no recovery run or model behavior.**
Protocol193 remains closed after its consumed one-shot claim. This note uses the
preserved Protocol193 log/config, frozen tokenized rows, and a pinned-runtime
meta-device construction of the exact Qwen3-8B architecture. No checkpoint
weights were opened by the meta construction; no CUDA device was initialized.

## Direct evidence

- Protocol193 wrapped each complete `Qwen3DecoderLayer` as one FSDP unit:
  `transformer_auto_wrap_policy(transformer_layer_cls={type(model.model.layers[0])})`.
- Frozen Qwen3 config: 36 layers, hidden size 4,096, MLP intermediate size
  12,288, 32 query heads, 8 KV heads. A meta-device construction under the
  pinned server runtime measured the first decoder layer at **192,946,432
  parameters**. At BF16 this is **368.016 MiB**. Its children account for
  80.000 MiB in Qwen3Attention and 288.000 MiB in Qwen3MLP; norms account for
  the small remainder.
- The failure requested **370.00 MiB** in FSDP's
  `_alloc_padded_unsharded_flat_param()` / `_alloc_storage()` path while
  unsharding a decoder layer. This closely matches one complete BF16 decoder
  layer plus FSDP padding. The sizing match is strong evidence that the
  current layer-level all-gather unit is the immediate allocation involved;
  the log does not record an FSDP unit ID, so it is not claimed as proof of the
  entire memory-pressure cause.
- On rank 1, only **314.56 MiB** was device-free at the failure point, a
  deficit of **55.44 MiB** for that allocation. The process was using 23.16 GiB
  of a 23.52 GiB device; PyTorch reported 22.48 GiB allocated and 100.32 MiB
  reserved-but-unallocated. The run already used `expandable_segments:True`,
  CPU parameter offload, gradient checkpointing, FlashAttention 2, and the
  compiled RMSNorm path. Repeating those same toggles is not an evidence-based
  recovery.
- The first epoch's deterministic seed-17 batch placed
  `task_000000_4ad2b6d1` on rank 1: **3,903 input tokens, 2,099 action-label
  tokens**. This is also the long sample named in the earlier attempt02
  SDPA `query.contiguous()` OOM evidence. Protocol193 used FlashAttention 2 and
  failed at a different allocation boundary. Sequence length is therefore a
  plausible memory-pressure cofactor, not an established sole cause.
- A fresh read-only host snapshot after exit showed 8×RTX4090 idle and about
  515.6 GB `MemAvailable`; the Protocol193 child and endpoint root were absent.
  Exact pinned-runtime meta-sizing output is preserved at
  [`qwen3_decoder_layer_meta_sizing.json`](evidence/r3_text_reconstructed_20261002/status/protocol193_20261007/posthoc_readonly_attribution/qwen3_decoder_layer_meta_sizing.json).

## Attribution boundary

The immediate failure is an FSDP pre-forward unshard allocation while the GPU
already had little free headroom. The exact 370 MiB request is consistent with
the current whole-decoder-layer wrap size. The long first-batch row may add
activation pressure. The available evidence cannot apportion how much memory
was consumed by FSDP resident shards, outer/root parameters, checkpointed
activations, allocator segments, or other per-rank runtime buffers because no
pre-forward per-rank CUDA memory trace was recorded. Do not label this
“sequence length alone,” allocator fragmentation, or model-size incompatibility.

## Candidate next-stage execution-only recovery

Protocol194 should retain every scientific field and use a distinct source,
status/run root, authorization, and claim. The most defensible candidate is to
use all eight existing GPUs while keeping the **effective global batch exactly
4**: four data-bearing ranks retain the existing deterministic batch rows;
the other four receive explicit zero-loss padding rows. The existing global
active-token mean can remain invariant by scaling each local summed loss by
`world_size / global_active_tokens` before FSDP's world-size mean reduction.
This needs executable CPU/Gloo equivalence evidence; it is not assumed without
test. A second memory-targeted operational adjustment may wrap Qwen3Attention
and Qwen3MLP as separate FSDP units instead of gathering a complete decoder
layer. The exact model-free sizes (80 and 288 MiB) support reducing the
all-gather unit; the full recipe must be qualified together and reported as a
runtime-topology change, not as byte-identical execution.

Before any new one-shot training claim, require: (1) exact synthetic
4-real-row/8-rank padding and global-token-gradient equivalence; (2) a pinned
8-worker CPU/Gloo rehearsal through the real batch expansion and loss-scaling
path; (3) a meta-device exact-Qwen wrap-tree audit; (4) exact-source tests and
GitHub reverse verification; and (5) a fresh eight-GPU/GPU-memory preflight.
If the model-load-only preflight cannot show a conservative headroom bound for
the observed 370 MiB FSDP request plus the frozen maximum sequence's activation
budget, stop before the training claim. No experiment is retried after a new
claim.

Science remains the bounded selected19 text-reconstructed supervision
diagnostic: exact Qwen3-8B fresh initialization, seed17, 3 epochs/15 updates,
global batch4, 48,087 action-label presentations, AdamW LR 1e-6, the same
action-only global-token-mean loss, no truncation/packing, final-only U15, and
the same frozen 40-key endpoint paired with BASE 22/40. Any eventual result is
single-seed, in-pool, preliminary only.
