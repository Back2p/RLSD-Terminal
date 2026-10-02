# R3 Text-Reconstructed N20: Paired BASE and SFT Attempt 01 Closeout

Date: 2026-10-02

Status: **BASE endpoint sealed; the single authorized SFT run stopped at its first training forward with CUDA OOM. R3 is incomplete and has no SFT endpoint.**

This is an append-only outcome record for the R3 diagnostic in
`docs/179_R3_TEXT_RECONSTRUCTED_SFT_DIAGNOSTIC_DRAFT.md`. It does not amend the
frozen R3 scientific configuration, authorize a retry, or reopen Protocol178.

## Research-line placement

R3 tests whether the frozen 19 successful, parser-valid, action-only
demonstrations are learnable under the new text-reconstructed Qwen3-8B SFT
pipeline, compared with a fresh zero-update BASE on the same frozen 40-key
N20 endpoint. The diagnostic is in-pool and single-seed. It is not a held-out
generalization test, significance test, or model-capability bound.

The paired BASE endpoint completed and sealed. The one bounded SFT run then
consumed model resources but failed before its first optimizer update. The
failure is preserved as an execution/runtime result; it is not a negative SFT
learning result. No SFT endpoint exists, so the paired SFT-versus-BASE question
remains unanswered.

## Frozen identities

| Input or implementation | Identity |
|---|---|
| Repository base commit | `ff0b7d9c29677f00e2ee6d634c2b17c5460ed285` |
| R3 execution source commit | `35cd6df836a0ded088a5f9dc01c8762868f8e60a` |
| Paired N20 endpoint manifest SHA256 | `4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4` |
| Selected-19 training JSONL SHA256 | `ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507` |
| Training manifest SHA256 | `e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336` |
| SFT model-free preflight SHA256 | `199c29810b0b2805bbafacb3dbf11db190801bc6b8eb9cec8e90efa20e8a8d3e` |
| Frozen Qwen3-8B model-config SHA256 | `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` |
| Frozen model-inventory SHA256 | `3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d` |
| Pinned runtime | `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14; Torch 2.7.0+cu128; Transformers 4.53.0; vLLM 0.9.2 |

The training design remained seed17, 19 examples, three epochs, effective
global batch four, 15 planned optimizer updates, 16,029 action labels per
epoch / 48,087 presentations total, AdamW LR `1e-6`, action-only causal loss,
BF16 compute, FP32 parameters and optimizer moments, FULL_SHARD FSDP, CPU
parameter offload, gradient checkpointing, no packing/truncation, and final
U15-only export. No scientific field was changed during this execution.

## Paired BASE endpoint

The server seal status is `R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED`.

| Metric | Result |
|---|---:|
| Canonical trajectories | 40 / 40 |
| Successes | 22 / 40 (55.0%) |
| Target-model generation requests | 270 |
| Mean turns | 6.75 |
| Parser failures | 20 |
| Runtime failures / timeouts | 0 / 0 |
| Optimizer updates / critic calls / teacher forwards | 0 / 0 / 0 |
| Blind / formal / Terminal-Bench trajectories | 0 / 0 / 0 |

The JSONL contains one `{ "event": "file_created" }` marker plus 40 canonical
trajectory records. The endpoint validator explicitly excludes that marker;
the seal and summary both bind 40 canonical records. A read-only join against
the frozen selected-19 manifest found 19 demonstrated tasks and one task
without a selected demonstration. The latter had 0/2 BASE successes; the
demonstrated tasks had 22/38. This is descriptive in-pool evidence only, not a
held-out comparison.

### BASE artifact hashes

| File | SHA256 |
|---|---|
| `summary.json` | `e82c11cab3d32e950a4b6b04842764c0c221120c3b483b81dd5b5b865cddefb3` |
| `R3_ENDPOINT_SEAL.json` | `28032839a7fa23d411fa4922cf6513248e0a0b4bdbb69c2efe2a4506a3042c1d` |
| `trajectories.jsonl` | `e81bab8576f086e6e4923d3c86c70a7c2248e03beb621a0daa05fde30c7cb619` |
| `assistant_outputs.jsonl` | `a86a6b996ff593ba99322cc671aa986fd1a6f4021c532793b0555c58bdaeb50c` |
| `events.jsonl` | `fffe81b9c726fb586720c8cd34a8e02026c44e9fdcc0521ace5e315fcd993c0c` |
| `RUN_STARTED.json` | `77d6b200c6ce45f05e11052923e4b469cf1b74851d4a973c7ce32a2841f55803` |

The exact server artifacts are copied under
`docs/evidence/r3_text_reconstructed_20261002/base_endpoint/` and their local
SHA256 values were verified against the server values above.

## SFT attempt 01: exact failure boundary

An initial direct `python scripts/r3_train_sft.py --run` invocation stopped on
missing `LOCAL_RANK` before creating the run root or loading model weights.
No model-consuming behavior occurred in that invocation. After identifying
the script's distributed-launch contract, a fresh immediate model-free launch
audit passed and the planned four-rank `torch.distributed.run` invocation was
used. This corrected invocation created the one bounded run root and loaded
the Qwen3-8B checkpoint shards in four ranks.

On the first distributed batch, rank 1 failed during model forward at the
Qwen3 RMSNorm path (`hidden_states.to(torch.float32)`), before loss completion,
backward, or optimizer step. The captured exception reported:

```text
torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 62.00 MiB.
GPU 1 total capacity: 23.52 GiB; free: 42.62 MiB.
PyTorch allocated: 22.63 GiB; reserved but unallocated: 216.29 MiB.
```

The deterministic first epoch batch was example indices `(7, 6, 18, 17)`;
rank 1 received example index 6, whose reconstructed input length is 3,903
tokens (2,099 action-label tokens). This is consistent with a sequence-dependent
activation peak at the reported allocation boundary, but does not prove that
sequence length alone caused the OOM; allocator fragmentation or other peak
memory effects remain possible.

| SFT attempt metric | Observed |
|---|---:|
| `RUN_STARTED` | present |
| Planned optimizer updates | 15 |
| Completed optimizer updates | 0 / 15 |
| Completed training batches / update-metrics rows | 0 / 0 |
| Generation requests / critic calls / teacher forwards | 0 / 0 / 0 |
| Final export / loadability / paired SFT endpoint | absent / not run / not run |
| Residual trainer or GPU process after exit | none |

The server run root `runs/sft_seed17_3epoch/` is preserved. It contains only
`RUN_STARTED.json`; it has no update metrics, checkpoint, export, or completion
seal. The exact `RUN_STARTED.json` was copied under
`docs/evidence/r3_text_reconstructed_20261002/sft_attempt01/` and its SHA256
matches the server: `4fff90de9c7bbbdf22bbfab1123fadfcea146fb4c84a8870106ea00c70b2f57a`.
The raw OOM traceback was emitted to the execution session, not written as a
separate server log; the figures above are transcribed from that captured
traceback and should not be mistaken for a separately hashed raw log.

The launch-time storage gate passed: free space was 1,314,167,451,648 bytes;
after the configured 50,000,000,000-byte reservation, projected free space was
1,264,167,451,648 bytes, above the 1,100,000,000,000-byte guard. Storage was
not the cause of this failure.

## Attempt boundary and interpretation

The delegated R3 decision allows one bounded paired BASE/SFT diagnostic and
states that an actual model-consuming failure must be preserved and assessed,
not silently retried or replaced. This attempt is therefore not resumed,
overwritten, or automatically retried. No allocator, batch, sequence, dtype,
optimizer, data, model, seed, or training-budget changes were made.

The evidence supports a runtime GPU-memory failure at the first training
forward. It does **not** show that the demonstrations are unlearnable, that
supervision is insufficient, that Qwen3-8B has a capability ceiling, or that
the optimizer diverged. R3 remains incomplete because the final paired SFT
condition and endpoint are missing. R4, extra seeds, external evaluation,
blind evaluation, and Terminal-Bench have not started.

## Reproduced artifacts

- Paired manifest: `manifests/paired_n20_endpoint_manifest.json`
- BASE seal and raw endpoint evidence: `base_endpoint/endpoint_base_seed17_eval40/`
- SFT `RUN_STARTED` snapshot: `sft_attempt01/sft_seed17_3epoch/RUN_STARTED.json`
- Selected training JSONL, manifest, and model-free preflight:
  `training_data/data/`

The server remains the original source of the run roots; this repository copy
is a byte-verified evidence mirror, not a replacement for the preserved
server artifacts.
