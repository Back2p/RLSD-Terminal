# R3 SFT Attempt03: First-Forward CUDA OOM Closeout

- Date: 2026-10-02 (UTC)
- Project/context: R3 text-reconstructed N20 paired SFT versus zero-update BASE diagnostic
- Status: stopped under Protocol185; no retry authorized
- Affected layer: GPU training forward / activation memory after model load
- Impact: attempt03 did not complete an optimizer update; no U15 export or SFT endpoint exists

## Executive summary

The Protocol185-corrected launcher passed its final model-free gate, used the pinned `/venv/bin/python -m torch.distributed.run` path, and loaded the exact Qwen3-8B on all four ranks with the bound FlashAttention-2 implementation. Rank1 then exhausted its 24-GiB GPU during the first training forward in Qwen3 `post_attention_layernorm`, failing a 32-MiB allocation with about 640 KiB free. The run produced zero optimizer updates and no checkpoint or endpoint; the other ranks were terminated by torch elastic. Protocol185 says a failure after model load/forward ends this recovery, so the run is preserved and not resumed or retried.

## Expected versus actual

- Expected: 15 optimizer updates over the frozen 19-example, seed17, three-epoch SFT budget, then a final-only U15 export and the already-frozen paired 40-key endpoint.
- Actual: all four rank model-load attestations passed; the first training forward failed on rank1 before any optimizer update.
- Launch entrypoint: `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python -m torch.distributed.run --standalone --nnodes=1 --nproc_per_node=4 --max_restarts=0 .../r3_sft_attempt03_flashattn_executor.py train-run`.
- Frozen scientific inputs remained bound to the existing Qwen3-8B, seed17, LR `1e-6`, 19 examples, and the existing 15-update plan. No config or source change was made for this dispatch.

## Evidence

- Final model-free interpreter probe: `../recheck1/interpreter_probe_protocol185.log`, SHA256 `9b017925888d47bb05704ea4dbd20f3a57c7c210ec1450e0c8ae8e2ca9203858`; ranks 0–3 reported the exact pinned Python executable, Python 3.12.14, world size 4, no worker torch import, and zero model/training counters.
- Fresh live prelaunch audit: `../recheck1/immediate_launch_audit_protocol185.json`, SHA256 `0a34626a2279f5926ed7dab04d156110efbc4fe531fc8a80741da5ded9f2196a`; host `lh4090-node031`, no related process, all 8 GPUs idle, train/endpoint roots absent, and model/training/evaluation counters zero.
- Immutable run marker: `RUN_STARTED.json`, SHA256 `b0452434bd685c07e92c203d591e73e6f0dbf06be3bb4603aa01c03a1c6de0a7`.
- Four successful model-load attestations are in `model_load_attestations/`; each binds model type `qwen3`, backend `flash_attention_2`, the frozen config SHA, and zero updates.
- Full launcher output: `training_launcher_module.log`, SHA256 `7d5786e5ac0996b5941b8d6dc3ffddf1b560f02b74ac49ab38d5c92069f81941`.
- Root error: `torch.OutOfMemoryError: Tried to allocate 32.00 MiB`; GPU1 had 640 KiB free, with 22.80 GiB allocated by PyTorch and 84.15 MiB reserved but unallocated. Stack terminates at `scripts/r3_train_sft.py:594` on the first `fsdp_model(...)` call, then Qwen3 `post_attention_layernorm`.
- The run directory contains only `RUN_STARTED.json`; no update metrics, U15 checkpoint, `RUN_COMPLETE`, export, or endpoint output was found. After exit, all GPUs were at 0 MiB and no related process remained.
- Post-run counters: successful optimizer updates 0/15; generation requests 0; critic 0; teacher 0; endpoint trajectories 0/40. A model forward was entered and failed; it must not be represented as a successful forward or as zero model activity.

## Causal chain

```text
frozen 19-example batch
  -> exact Qwen3-8B loaded on four ranks (FlashAttention-2 attested)
  -> first FSDP training forward on rank1
  -> Qwen3 post_attention_layernorm requests 32 MiB with ~640 KiB free
  -> CUDA OOM; torch elastic terminates remaining ranks
  -> no optimizer update, export, or endpoint
```

The confirmed failure layer is GPU memory during the first training forward. The exact tensor/activation contribution that exhausted memory is not isolated by this run. The FlashAttention-2 dtype/CPU-initialization messages are preserved in the log as load-time warnings; they are not by themselves established as the OOM cause.

## Post-stop CPU-only first-batch reconstruction

After preserving the run, the frozen JSONL and manifest hashes were rechecked (`ad0f284b...f707507` and `e3bd0a7d...3b4336`). The pinned `deterministic_epoch_batches(19, seed=17, epoch_index=0, global_batch_size=4)` function yields first-batch indices `[7, 6, 18, 17]`. The per-rank sequence/action-token lengths are:

| Rank | Frozen row index | Input tokens | Action-label tokens |
|---:|---:|---:|---:|
| 0 | 7 | 1,417 | 428 |
| 1 | 6 | 3,903 | 2,099 |
| 2 | 18 | 1,942 | 787 |
| 3 | 17 | 1,368 | 292 |

Manifest row 6 binds to `task_000000_4ad2b6d1`, N20 order 8, GRPO source update 2/sample 0, seven turns. Rank1 therefore received the longest sequence in this first global batch. This is the same task/3,903-token sample identified in the prior attempt02 SDPA OOM record; attempt02 failed in `query.contiguous()`, while attempt03 (with the attested FlashAttention-2 backend) failed later at `post_attention_layernorm`. The frozen dataset's overall maximum is 5,269 tokens, so the failed row is not the dataset maximum.

This deterministic CPU reconstruction strengthens the association between the first-batch long row and rank1's memory failure, but it does **not** prove that sequence length alone caused either OOM, identify exact activation allocations, or justify changing sequence, batch, precision, or checkpointing. No model/runtime package was imported for this reconstruction, and no training/evaluation action was performed.

## Attempts and verification

| Attempt | Hypothesis / intervention | Result |
|---|---|---|
| Attempt01 | Frozen initial full-parameter SFT profile | OOM; zero updates; immutable evidence retained separately |
| Attempt02 | Allocator-only recovery | OOM in SDPA `query.contiguous()`; zero updates; immutable evidence retained separately |
| Attempt03 | Same frozen scientific profile, only the already-authorized FlashAttention-2 runtime path and corrected Python module launcher | Model loads passed on all ranks; first training forward OOM; zero updates; Protocol185 recovery exhausted |

- Model-free focused tests: 52/52 passed before dispatch.
- Four-process interpreter-identity probe: PASS.
- Frozen data/model/source hashes and preserved attempt01/02 markers were rechecked before dispatch.
- No retry, resume, alternate attention backend, reduced sequence, batch, or parameter change was attempted.

## Boundary and next action

This is an engineering/resource failure, not an SFT quality result and not a zero-success evaluation. BASE remains the only completed endpoint for this paired SFT diagnostic; SFT endpoint is **NOT RUN**. Protocol185 is closed for this attempt. Any further training requires a separately reviewed recovery plan and authorization; do not resume or reuse this run directory as a fresh attempt.

## Transferable engineering lesson

1. Treat interpreter identity, model-load identity, and first-forward capacity as separate gates; passing earlier gates does not establish the next one.
2. Preserve the first failing stack and per-rank attestations before changing any runtime setting.
3. A forward OOM after model initialization consumes the one-shot run even if the optimizer never steps; do not relabel it as a harmless launch failure.
