# R3 Text-Reconstructed SFT Attempt 02 Closeout

**Status:** `R3_SFT_ATTEMPT02_FORWARD_OOM`; no optimizer update and no paired SFT endpoint.

**Scope:** one allocator-only engineering recovery attempt after SFT attempt01. This is not a negative SFT result.

## Why this remains on the two-week research line

R3 asks whether text-reconstructed, action-only supervision supplies useful task signal relative to the already frozen paired zero-update BASE. The failure happened before an optimizer update, so it does not answer that research question and must not be presented as evidence that SFT helps or hurts.

## Frozen inputs and recovery boundary

- Host/runtime: `lh4090-node031`; Python `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14, PyTorch 2.7.0+cu128, Transformers 4.53.0.
- Model: `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`; model inventory SHA256 `3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d`; config SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`.
- Frozen data: 19 examples; training JSONL SHA256 `ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507`; training manifest SHA256 `e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336`.
- Paired 40-trajectory endpoint manifest SHA256 `4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4`.
- Frozen training contract remained LR `1e-6`, seed 17, 3 epochs, global batch 4, 15 planned optimizer updates, FP32 parameters/optimizer moments, BF16 compute/reduce, full-shard FSDP, CPU parameter offload, gradient checkpointing, no sequence packing/truncation, and final-only U15 export.
- The only runtime change from attempt01 was enabling `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`; the legacy alias `PYTORCH_ALLOC_CONF` was unset. No model/data/objective/budget/config fields changed.
- The model-free allocator smoke and both durable prelaunch checks passed. The immediate audit reconfirmed all 8 GPUs idle before launch, no related trainer process, output root absent, and disk projection above the 1.1 TB guard.
- The one authorized attempt02 launch is consumed. Do not resume it or start attempt03 under this recovery record.

## Attempt02 outcome

At `2026-10-02T12:32:30Z`, the four-rank training run created `RUN_STARTED.json`, loaded the Qwen3-8B checkpoint on the four worker ranks, and attempted the first distributed training forward. Rank 1 (GPU 1) OOMed at `query = query.contiguous()` in the Transformers Qwen3 SDPA attention path:

```text
torch.OutOfMemoryError: Tried to allocate 32.00 MiB
GPU 1 total: 23.52 GiB; free: 2.62 MiB
process use including non-PyTorch: 23.46 GiB
PyTorch allocated: 22.80 GiB
PyTorch reserved but unallocated: 84.85 MiB
```

The failing first batch was deterministically recomputed from the frozen data and seed. It contained example indices `(7, 6, 18, 17)`; rank 1 was task `task_000000_4ad2b6d1`, sequence length 3,903 tokens, including 2,099 action-label tokens. The exact same batch/configuration had caused attempt01's first-forward OOM. Attempt01 failed at Qwen3 RMSNorm while attempt02 failed in attention's contiguous query allocation. This supports a long-sequence, near-capacity activation-pressure hypothesis. It does **not** isolate capacity from allocator fragmentation, nor prove that sequence length alone is causal.

The attempted allocator setting did not make this batch fit. PyTorch documents expandable segments as an experimental allocator option intended to help some varying-allocation fragmentation patterns; it is not a guarantee against genuine capacity pressure ([PyTorch 2.7 CUDA semantics](https://docs.pytorch.org/docs/2.7/notes/cuda.html)).

## CPU-only sequence-length audit

After the stop, a read-only audit recomputed lengths and the frozen deterministic epoch shuffles from `selected19_sft.jsonl` (SHA256 above) and `src/terminal_rlsd/r3_sft.py` (SHA256 `b3132966306b7c40df8b04bb6c0c9460e08931e0e6011c223090f75be49bd329`). Across 19 examples, input lengths are min 1,175, median 1,942, max 5,269 tokens. The failing first update's four lengths are `[1417, 3903, 1942, 1368]`; rank 1 receives the 3,903-token row. The per-update longest row across each four-rank batch is:

| Epoch | Update 1–5 maximum sequence lengths |
| --- | --- |
| 1 | 3903, 2152, 2548, 5269, 3621 |
| 2 | 3903, 3621, 5269, 2152, 1703 |
| 3 | 3644, 2152, 5269, 3903, 2118 |

This shows the frozen run also contains later 5,269-token batches. It is a planning constraint for any newly reviewed memory design, not evidence that those batches were attempted or that sequence length alone caused this OOM.

## Counters and preserved evidence

- SFT optimizer updates: **0/15**; no `update_metrics.jsonl`, U15 checkpoint/export, or `RUN_COMPLETE.json`.
- Generation requests: **0**; critic calls: **0**; teacher forwards: **0**; endpoint trajectories/evaluations: **0**.
- Four model-worker processes loaded the frozen checkpoint and attempted the first distributed minibatch. Rank 1 failed during forward; there is no completed training step. No exact per-rank forward-completion count is persisted, so none is inferred.
- Attempt02 run root contains only its immutable `RUN_STARTED.json` (SHA256 `f915adb3062b87c7e0db58dae2a600f9d171fe403837ba754ebf75705f946eca`). No training/endpoint process remained after the launcher exited; all GPUs returned to 0 MiB used.
- Attempt01 `RUN_STARTED.json` is unchanged (SHA256 `4fff90de9c7bbbdf22bbfab1123fadfcea146fb4c84a8870106ea00c70b2f57a`).
- Preflight artifact SHA256 `5fbd0123a0de1bf64123fe4cf67a144b83d2f46391e7489f258e1f1dae7a62a6`; attempt binding SHA256 `eabb02719837a92dfc8957933307e512b4fa294574b953fe77f8e5971de671f4`; launch audit SHA256 `76af189252a00551fca7d05018a27da368ff187a5519950c2f927f759385b9e6`; allocator smoke SHA256 `62caca7732391c300344b06f947df13c5589281b8e5e5e35f6b9458631e83cb9`.
- These five small server artifacts were copied into `docs/evidence/r3_text_reconstructed_20261002/sft_attempt02/`; local SHA256 values match the remote values above.
- At final audit, `/mnt/data` had 1,314,167,357,440 bytes free; projected free after the 50 GB reserve was 1,264,167,357,440 bytes, above the 1.1 TB guard. Disk was not the failure cause.

## Interpretation and next boundary

The frozen BASE remains 22/40 (55.0%), single seed / N20 / in-pool preliminary. Since R3 produced **no optimizer update and no SFT endpoint**, there is no SFT-vs-BASE result and no causal or capability conclusion. Preserve attempt01 and attempt02 as engineering evidence, not method outcomes.

The allocator-only recovery has been exercised and failed at the first long-sequence forward. This closeout authorizes no further training retry. Any next attempt would require a new, explicit runtime design and authorization; it must preserve the current artifacts and separately demonstrate that all frozen examples/objective remain comparable. Do not change sequence length, truncation, packing, batch, optimizer, or model ad hoc.

## Error-to-asset summary

- **Failure layer:** GPU activation/allocation during the first distributed SFT forward.
- **Diagnostic value:** attempt01 and attempt02 fail on the same deterministic 3,903-token sample, at different Qwen3 layers; the allocator setting was definitely active in attempt02, yet the forward still could not fit.
- **Prevent recurrence:** keep the two attempts immutable, retain the exact batch/stack/memory snapshot, and require a model-free sizing/runtime design before any newly authorized attempt.
- **Research boundary:** infrastructure failure before update 1 is neither SFT failure nor evidence about supervision sufficiency/model capability.
