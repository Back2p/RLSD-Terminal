# Protocol193 training dispatch closeout — 2026-10-07

Status: **CLOSED / HARD STOP after the single authorized training claim.** The
child loaded the frozen Qwen3-8B weights on four ranks and then encountered a
CUDA out-of-memory error in the first training batch while FSDP attempted to
allocate an unsharded flat parameter. The claim is consumed. Do not retry,
resume, use an alternate output root, or evaluate under Protocol193.

## What happened

- Host: `lh4090-node031`; job: `r3_sft_protocol193_training_seed17`.
- Claim SHA256:
  `43cc337b5b2fc1239b43324feeb8d9ab0f2a02bed7657b0a4e02b76c1a6e0295`.
- `RUN_STARTED` SHA256:
  `f8465682159a1fe0b810db319d35388416510eeed8d8afee2ca2b6a454b05c04`.
- Child exit: code 1 after 170.343329 seconds, at
  `2026-10-06T16:54:18.198779+00:00` UTC.
- All four rank attestations report successful model loading and the expected
  Qwen3 structure (36 layers, 145 named RMSNorm modules; FlashAttention 2;
  frozen model-config hash).
- Failure site: `selective_action_token_loss` called the policy model; FSDP
  `_pre_forward_unshard` then failed in `_alloc_padded_unsharded_flat_param` /
  `_alloc_storage`. Rank 1 tried to allocate 370.00 MiB with 314.56 MiB free on
  a 23.52 GiB GPU. The log reports 23.16 GiB in use by the process, including
  22.48 GiB PyTorch-allocated and 100.32 MiB reserved-but-unallocated.
- This was after model loading, not an initial load failure. The forward call
  did not complete; no loss was produced, no backward completed, and
  `optimizer.step()` was not reached. The optimizer object had been constructed
  but **optimizer updates = 0**.

## Counters and result boundary

| Measure | Protocol193 attempt |
| --- | ---: |
| Training examples in frozen dataset | 19 configured |
| Completed optimizer updates | 0 / 15 |
| Training schedule | 19 examples × 3 epochs = 57 presentations configured; first batch forward attempted but did not complete |
| Generation requests | 0 |
| Critic calls | 0 |
| Teacher forwards | 0 |
| Endpoint trajectories / evaluations | 0 |
| U15 checkpoint/export | absent |

Four rank-local model loads completed. The first training forward was attempted
but failed before producing output; therefore this is an **engineering/runtime
hard stop**, not an SFT result. The endpoint remains **NOT AVAILABLE**, not
0/40. No claim about learnability, success rate, or paired BASE difference can
be drawn from this attempt.

After the child exited, the endpoint root remained absent, no related trainer
process remained, and all eight RTX4090 devices reported 0 MiB allocated. The
failure log SHA256 is
`90939c610f3757efd70ed8b7872dbb1363f70c388bfa5034973f535620234a95`.

## Evidence preservation and next boundary

The immutable attempt directory is
`docs/evidence/r3_text_reconstructed_20261002/status/protocol193_20261007/training_dispatch_attempt01/`.
It preserves the claim/attestation, dispatch and child lifecycle records,
`RUN_STARTED`, all four rank model-load attestations, preflight/audit records,
and raw stdout/stderr. Protocol193 source, authorization, and run root must not
be overwritten or cleaned.

Any future attempt must use a distinct protocol, authorization, status/run
roots, and exact-source identity after a CPU-only diagnosis and independent
qualification. Preserve the scientific configuration and inputs unless a
separately justified scientific amendment is approved. No new claim is created
by this closeout.
