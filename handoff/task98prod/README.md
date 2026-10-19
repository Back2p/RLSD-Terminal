# Task98-PROD handoff

This package implements a Task98-only production chain for the frozen
`M0 -> expanded SFT -> M2-prime merge -> GRPO5U -> DEV40` experiment.

It is not an execution receipt. The code has not yet been run on the pinned
server and no Task98 claim, model load, generation, optimizer update, merge, or
evaluation has occurred.

## Runtime components

- `runtime/task98_sft_executor.py`: frozen-data validation, actual HF Trainer
  worker, rank-wise batch audit, optimizer-step hook, parameter digests, and
  adapter receipt. Model construction is reachable only after the master
  training claim is consumed.
- `runtime/task98_merge_executor.py`: verifies the genuine SFT receipt and M0
  identity, merges the PEFT adapter into a new attempt-specific M2-prime tree,
  validates shards and CPU loadability, then seals a merge receipt.
- `runtime/task98_grpo_config.py`, `task98_grpo_preflight.py`, and
  `task98_grpo_runner.py`: derive the per-attempt resolved config from the
  byte-pinned Task86 GRPO recipe, verify TRAIN10/M2-prime/runtime identities,
  exercise actual CPU Ray-child boundaries before the GRPO stage claim, and
  dispatch the real trainer once.
- `runtime/task98_eval_executor.py`: Task98-only adapter over the pinned
  successful Task86 evaluator semantics; it binds a complete GRPO receipt,
  frozen DEV40 manifest, target filesystem, and a separate eval claim.
- `runtime/task98_prod_runner.py`: controls the stage order, validates
  receipts, and seals terminal success/failure without retrying a consumed
  claim.

The frozen scientific values live in `config/task98_prod_science.json` and
`config/task86_frozen_grpo_base.json`. Per-attempt filesystem paths are the
only intended GRPO config changes. The Task86 evaluator reference and N20
evaluator core remain SHA-pinned; Task98 uses a distinct adapter rather than
silently changing the old evaluator identity.

## Current status

See `TASK98_PROD_PRECLAIM_GATE.md`, `TEST_RESULTS.md`, and
`TASK98_PROD_AUTONOMOUS_HANDOFF.md`. All local tests are model-free and do not
establish Qwen3-8B/FSDP/NCCL/vLLM production success. Production authorization
is consumed only by the explicit `execute` mode after an independently
reverse-verified authorization file and a fresh repeated preclaim.
