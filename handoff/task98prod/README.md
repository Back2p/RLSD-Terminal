# Task98-PROD handoff

## Final state: Task98-PROD claim budget exhausted; no full result

Attempts 01–03 consumed the complete training-claim allowance. Attempt-03
completed SFT (34/34 updates) but failed before CPU merge staging because the
controller's required eight-GPU visibility conflicted with the merge
executor's empty-visibility precondition. Do not resume, manually merge its
adapter, launch a fourth attempt, or evaluate. Full scientific result:
`NOT EVALUATED` (not 0/40). See
[`TASK98_PROD_FINAL_CLOSEOUT.md`](TASK98_PROD_FINAL_CLOSEOUT.md) and
[`attempt-03 RCA`](evidence/TASK98_PROD_ATTEMPT03_MERGE_ENV_FAILURE_RCA.md).

The production GPU run is stopped. A future run requires a new explicit
Supervisor decision and a source-pinned stage-scoped environment fix.

## Historical attempt-03 prelaunch state (superseded)

Attempt-02 completed its fresh SFT (34/34 optimizer updates) and M2-prime
merge, then stopped during GRPO preflight. The controller environment held an
explicit empty `CUDA_VISIBLE_DEVICES`; SFT had set the frozen eight-GPU UUID
list only in its worker child, so the later GRPO bundle builder rejected the
parent environment after the full-chain claim was consumed. This was an
engineering environment-binding failure, not a GRPO result. Attempt-02 must
not be resumed, and its SFT/M2-prime outputs remain immutable evidence.

Failure receipt SHA256:
`149ef4237fcc6e5a04ee21a9de417c01acdfec2cd17b96e4cf542662b2540859`.
M2-prime merge receipt SHA256:
`940ee58de2cf2943d07f4969b74805ef2c1e2f9e06965e3811fbd027d1eb504f`.
M2-prime tree SHA256:
`1b805ed5df0df8faa4ef0412b8bcfe395bc53b0f738f7cc05985037e9d0ea0d1`.

The narrow attempt-03 candidate now requires the controller to expose exactly
the frozen eight ordered GPU UUIDs during preclaim, before claim-budget checks
or filesystem setup, and records that binding in the preclaim report. A fresh
preclaim after authorization repeats the same validation. The controller must
be launched with the same UUID list used by the SFT worker. No scientific
field, model, dataset, schedule, optimizer, or evaluation setting changes.
Attempt-01 and attempt-02 are consumed; attempt-03 is the last authorized
independent full-chain attempt. No model/rollout/optimizer/evaluation activity
has occurred in attempt-03.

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

## Implementation scope (not execution status)

The components above describe the Task98-only implementation. They are not a
claim that the full chain completed. The authoritative execution outcome is
the final state at the top of this README and in
`TASK98_PROD_FINAL_CLOSEOUT.md`; the three consumed claims remain immutable.
