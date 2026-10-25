# Step3 DEV40 execution report

**Status: `DEV40_FAILED_CLAIM_CONSUMED_NO_RETRY`**  
**Evaluation result: `NOT_RUN` — 0/40 slots; no success score.**

The authorized one-shot run passed its fresh preclaim, atomically consumed its Claim, and then failed before `core.run_base()` or `RUN_STARTED`. Do not retry or resume this run. This is an evaluator-launch failure, not a Step3 model result.

## What ran

- The final server CPU entry check passed on Python 3.12.14 at commit `42d29cdcca436b764d21dec361df995a9b554591`. It confirmed the pinned runtime imports, 40 frozen slots, tokenizer/prompt compatibility, no CUDA initialization, no model load, no environment instantiation, and no Claim.
- The unique `--run-once` invocation then passed the fresh production preclaim: Step3 weight SHA matched; all 10 SIFs and 10 task-source trees matched; the 40-slot manifest and pinned evaluator identities matched; RAM, disk, and selected-GPU gates passed.
- The Claim was created at `status/DEV40_CLAIM.json` with SHA256 `067b8ad3d669f1ac6c4e1f1c464c7b5fa1051a2dd4790ad1e57608b2e4f4701b`.
- Immediately after Claim creation, `_configure_core()` raised `AttributeError`: it read `core.EXPECTED_TRAIN_PARQUET_SHA256`, but the pinned evaluator module exposes `EXPECTED_PARQUET_SHA256`. This happened before `core.run_base()`.

## What did not run

- `RUN_STARTED.json` was not created; the evaluator run directory was not created.
- Model/vLLM loading, GPU inference, environment execution, and model calls: **0**.
- Completed trajectories: **0/40**. `trajectories.jsonl`, `summary.json`, and slot/task summaries do not exist. No DEV40 success rate is available.
- The evaluator process exited with code `1`. After exit, all four authorized GPUs reported 0 MiB used and no compute processes. The remaining four GPUs were not used or altered.

The failure does not change the frozen v12 training outcome (`TRAINING_FAILED / ONE_SHOT_CONSUMED`) and does not establish anything about Step3 capability. `INIT_IDENTITY_UNPROVEN` remains in force; historical 28/40 is context only, not a causal comparison.

## Evidence

Original server receipts and the full launcher log are preserved under [`evidence/raw`](evidence/raw/). See [`EVAL_IDENTITY_AND_HASHES.md`](EVAL_IDENTITY_AND_HASHES.md), [`EXIT_AND_RESOURCE_RECEIPT.md`](EXIT_AND_RESOURCE_RECEIPT.md), and [`EVIDENCE_INDEX.md`](EVIDENCE_INDEX.md).
