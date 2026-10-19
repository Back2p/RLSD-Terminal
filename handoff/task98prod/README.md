# Task98-PROD handoff

This package implements a Task98-only production chain for the frozen
`M0 -> expanded SFT -> M2-prime merge -> GRPO5U -> DEV40` experiment.

This package is implementation plus evidence, not by itself an execution
receipt. The first full-chain attempt (attempt-01) consumed its independent
claim, loaded the frozen M0 on eight ranks, and failed in SFT Trainer startup
before the first training batch because the optimizer-audit hook targeted the
Accelerate wrapper instead of its underlying PyTorch optimizer. It produced no
SFT update, merge, GRPO, or DEV40 result. See
`evidence/TASK98_PROD_ATTEMPT01_SFT_HOOK_FAILURE_RCA.md` and the latest
`TASK98_PROD_AUTONOMOUS_HANDOFF.md` for immutable hashes and the bounded
replacement path. A consumed attempt is never resumed or retried.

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
`TASK98_PROD_AUTONOMOUS_HANDOFF.md`. The SFT hook repair is undergoing
model-free and pinned-runtime regression verification before the next fresh
preclaim and independent attempt-02 authorization. Attempt-01 remains sealed;
no replacement training, merge, GRPO, or DEV40 has started. Production
authorization is consumed only by explicit `execute` after reverse-verified
authorization bytes and a fresh repeated preclaim.
