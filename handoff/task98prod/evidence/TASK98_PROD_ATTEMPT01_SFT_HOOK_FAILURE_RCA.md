# Task98-PROD attempt-01 SFT hook failure RCA

Status: `FAILED / CLAIM_CONSUMED / NO_RETRY_OR_RESUME`.

## Immutable server evidence

- Host: `lh4090-node031`.
- Source commit: `daff16fe22ecba6daea47ec225c06219375e535e`.
- Master claim: `attempts/attempt-01/TASK98_PROD_TRAIN_CLAIM.json`.
- Claim SHA256: `f566db0fa8a7ce7b5185bb2e506217fa25344ce159523bdad165d2f05223bbc2`.
- Failure receipt:
  `attempts/attempt-01/TASK98_TRAIN_CHAIN_FAILURE.json`.
- Failure receipt SHA256:
  `ddc1422ef35773f1fb72411db0da57e0517959a2e5e145ac9696bc074729742d`.
- SFT log:
  `attempts/attempt-01/sft/logs/sft_torchrun.log`.
- SFT log SHA256:
  `eaf04e237b5a334def30ecd99c069c67e00d17b143a7b96407bbe4979a83c77d`.

## Observed failure boundary

All eight rank logs show completed M0 checkpoint-shard loading and then fail
inside the audit callback invoked by Hugging Face `Trainer.on_train_begin`.
The first error is:

```text
AttributeError: 'AcceleratedOptimizer' object has no attribute
'_optimizer_step_post_hooks'
```

The worker exits before the training loop processes a batch. The attempt has
no SFT receipt or event ledger, zero applied optimizer updates, and no merge,
GRPO stage claim, completed GRPO receipt, or eval claim. No forward/backward
training batch is recorded. The runner and all torchrun/rank processes exited;
no resume/retry is allowed for attempt-01.

## Root cause and independent CPU confirmation

Pinned runtime versions: Python 3.12.14, PyTorch 2.7.0+cu128, Accelerate
1.8.1. In this Accelerate version, `AcceleratedOptimizer` exposes a
`register_step_post_hook()` method that assumes PyTorch's internal hook
registry, but the wrapper constructor does not create that registry. Its
`step()` calls the underlying `torch.optim.Optimizer.step()`. A CPU-only test
initialized `Accelerator(cpu=True)`, wrapped a one-parameter SGD optimizer,
registered on the underlying optimizer, and observed exactly one post-step
callback and the expected parameter update; `torch.cuda.is_initialized()`
remained false.

This is a Task98 optimizer-audit instrumentation integration defect, not a
scientific configuration or data error. The actual scientific optimizer was
not applied in attempt-01.

## Narrow repair

The Task98 SFT executor now resolves `AcceleratedOptimizer.optimizer` when
present, otherwise uses the optimizer itself, and registers/removes the hook
on that PyTorch optimizer. It records both the wrapper and actual hook-target
types in the rank-wise evidence. No SFT dataset, model, learning rate,
optimizer, batch, loss, seed, FSDP, GRPO, or evaluation field changes.

The new regression calls the exact helper used by the production Trainer
callback with a real pinned `AcceleratedOptimizer` on CPU. It is skipped only
on development hosts lacking torch/accelerate and must pass in the pinned
server suite before attempt-02 authorization.

## Recovery boundary

Attempt-01 remains untouched and sealed. Any recovery is a new full-chain
attempt with its own source commit, current preclaim, canonical authorization,
fresh M0 initialization, new attempt root, and new claim. No artifacts from
attempt-01 are treated as a model or initialization. Issue #17 allows no more
than three total full-chain claims, so at most attempt-02 and attempt-03
remain. No score-driven rerun is allowed.
