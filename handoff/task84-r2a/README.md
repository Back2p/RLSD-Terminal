# Task84-R2a review handoff

This directory contains only the final R2a candidate snapshot and its review
evidence. It excludes R1/R2 intermediate candidates and incremental diffs.

## Review order

1. `TASK84_R2a_CLOSEOUT.md`
2. `TASK84_R2a_TEST_RESULTS.md`
3. `TECHNICAL_NOTE.md`
4. `TASK84_R2a.diff` (complete final-candidate vs frozen-reference diff)

## Contents

- `candidate/skyrl_train/`: complete 15-file final R2a candidate source tree.
- `reference/skyrl_train/`: 14-file frozen baseline source snapshot used by the
  full diff; `reference/SHA256SUMS.txt` records baseline file hashes.
- `tests/`: two final CPU/model-free test files.
- `CANDIDATE_SOURCE_SHA256SUMS.txt` and `TEST_SOURCE_SHA256SUMS.txt`: source
  and test hashes from the accepted R2a review package.
- `PUBLISHED_FILES_SHA256SUMS.txt`: hashes for every published file except
  this manifest itself; the Git commit binds the manifest bytes.

## Acceptance boundary

The accompanying result record reports 64/64 CPU/model-free tests passing.
This is not real Qwen3 tokenizer, GPU, FSDP/NCCL, vLLM, or production-runtime
certification and does not authorize a model call, rollout, training, or
evaluation. Those properties remain UNKNOWN pending separate review and
authorization.

No model weights, SIF images, training caches, credentials, private server
configuration, or raw trajectories are included.
