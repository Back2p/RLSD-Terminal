# Task114: minimum delta and gates for a future SFT-only run

This document is an execution handoff, **not** authorization to train.

## Minimum code/config delta

1. Use the Task114 SFT wrapper as the launcher, with a new, unique run root that does not exist. The wrapper must bind the isolated overlay before delegating to the existing SFT-only launcher.
2. Bind the exact committed source, Task114 runtime/config/patch, overlay manifest and inventory, frozen Task97 dataset/manifest, M0 tree/receipt/config, seed, and the unchanged SFT-only claim contract into a **new** claim. Never reuse Task112's consumed claim or run root.
3. In the parent and every torchrun worker, verify the actual `transformers.trainer` file path and SHA. Keep `FSDP_VERSION=1`; use the frozen Task110/Task112 scientific configuration without changing data, M0, seed 17, Action-only loss, LoRA r=8/alpha=16, AdamW/LR 5e-5, BF16, world size 8, one epoch, or the expected 34 Trainer updates.
4. Before first model forward on each rank, persist the Task114 diagnostic receipt. A mismatch fails before forward. Keep no-retry/no-resume and `--max-restarts=0` semantics.

## New authorization must independently establish

- Final clean checkout and full commit/runtime/config hashes equal the reviewed branch revision.
- Fixed Python/dependency identities and model/data tree/receipt hashes still match the frozen contracts.
- New claim, run root, and output paths do not exist; no old claim is reused.
- Explicit GPU ownership authorization is truthful and attributable; inspect all eight GPU UUIDs, competing compute PIDs, free memory, host memory, and target filesystem immediately before claim creation. An idle GPU is not proof of ownership.
- FSDP/NCCL runtime, disk, memory, write permissions, and output isolation meet the frozen resource gates.
- Launcher and child process inherit the exact binding; the pre-forward receipt is mandatory and fail-closed.

If any gate fails, stop before creating a claim. If a new claim is created and execution fails, preserve logs/artifacts and mark the attempt consumed; do not retry or resume.

## Remaining technical risk

The CPU evidence does not prove that the real Transformers 4.53.0 + Accelerate 1.8.1 + PyTorch 2.7.0 FSDP-v1 production path retains the prepared wrapper under CUDA/NCCL, nor that Qwen3-8B embedding execution, LoRA injection, optimizer steps, checkpointing, and adapter export succeed. The next real run is the first end-to-end test of those behaviors. Do not describe Task114 as having repaired or verified real FSDP training before that run succeeds.
