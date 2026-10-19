# Task98-R review remediation CPU test results

Date: 2026-10-20 (Asia/Shanghai)

## Environment and safety boundary

- Host: `lh4090-node031`
- Python: 3.12.14
- PyTorch: 2.7.0+cu128
- Transformers: 4.53.0
- Runtime: `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`
- `CUDA_VISIBLE_DEVICES=""` was set for both commands.
- Source/test copies were staged under `/tmp/task98r-review-bXaZJ5`; no Task98 run root, claim, checkpoint, or existing experiment asset was changed.
- No production checkpoint/model load, GPU operation, generation, optimizer update, merge, training, or evaluation occurred. Tiny synthetic CPU Trainer tests remain unit/integration fixtures only.

## Results

| Suite | Result | Duration |
|---|---:|---:|
| Task98-R production integration | 21/21 PASS | 17.064 s |
| Original Task98 batch regression | 4/4 PASS | 1.782 s |
| Total | **25/25 PASS** | 18.846 s |

The Task98-R suite ran against the pinned expanded SFT dataset and manifest on the server. The original Task98 batch regression used the same frozen data and runtime.

## New gate coverage

- Lowered `expected_export_bytes` and `reserve_bytes`, including a matching rewritten projection, are rejected; the builder also rejects a reduced budget.
- Missing, non-integer, boolean, non-finite, and future timestamp/budget values fail closed.
- Stale preflight (>1800 seconds) is rejected.
- Current free space below the fixed export + 128 GiB reserve + 64 GiB effective guard is rejected.
- Evaluation-plan construction requires a real absolute file path, current filesystem path, and expected digest; it reopens/validates the file and compares the digest. A caller-supplied mapping or forged digest is rejected.
- Evaluation-plan construction rejects an expired preflight and insufficient live free space.
- `EVAL_READY` revalidates the persisted preflight, its bound file digest, fixed identities/budgets, freshness, and current filesystem free space. Missing path/hash, forged hash, expired file, altered budget/projection, or insufficient current disk is rejected.
- The preflight reader opens a regular file with no-follow semantics and hashes the same bytes it parses.

## Interpretation

This closes the reviewed CPU-level bypasses in the Task98-R DEV40 resource gate. It does not prove the authenticity of a record against an actor who can rewrite both the local preflight and its consuming receipt; SHA256 here is integrity/binding evidence, not a detached signature. It also does not create a production SFT→merge→GRPO→evaluation runner. Task98-R remains component-level, and training/evaluation remain `NO_GO / NOT AUTHORIZED` pending review.

## Tested candidate identities

| File | SHA256 |
|---|---|
| `runtime/task98_eval_adapter.py` | `1a0c9dc72775a0dfc0dc62c2d94838126d644eaab2b4c2c7c6dfa92356dfb07b` |
| `runtime/task98_orchestrator.py` | `678093d3d31e496543690593129f0c256758fe1d1c9ded32eea5af472d8a922a` |
| `tests/test_task98r_production_integration.py` | `61f9d0eaa74d665b548da48de44cb001bf05a2c29409e5ae51a1c354d3b0dd9b` |
