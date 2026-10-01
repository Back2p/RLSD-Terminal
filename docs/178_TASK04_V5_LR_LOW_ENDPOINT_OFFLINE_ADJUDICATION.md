# Protocol178 — Immutable Protocol175 Endpoint Offline Adjudication

## Scope and history

This is a post-hoc, standard-library-only adjudication of the Git-tracked endpoint artifacts at GitHub `main` commit `1b70f63df4b4023e146373f9494677371fcbe51c`. It does not run an evaluator or model, create a claim, retry, resume, or modify any Protocol175/176 evidence.

Protocol175 remains `TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL175`: its online post-run verifier counted the evaluator-created metadata header as a trajectory. Protocol176 did not reach adjudication or create durable evidence because its execution-time events hash pin disagreed with the authoritative Protocol175 GitHub evidence. Protocol176 is not continued or edited. Protocol178 does not create a P175 or P176 hash erratum.

All activity remains zero: new model calls, generation, endpoint evaluation, optimizer updates, critic calls, and teacher forwards.

## Authoritative inputs and hash gate

Use the exact Git-tracked files from the authoritative commit. Before parsing endpoint payloads, recompute SHA256 and compare each of the Protocol175 artifacts against the committed `POST_RUN_AUDIT_PROTOCOL175.json` `artifact_sha256` object. The four central pins are trajectories `1e7c7ed9179d50df17cd0087f106883585559f26f07505d6daec7cba2a88efba`, summary `87a2f6fd4f8e34d32dcde31f6806f4aa3f0272132be5c919442d96870f815ed6`, events `f27bffa7e9c1122bcf7cb9b39f202d144819daf974b072baa775632176e70a7e`, and assistant outputs `c2d6a52d205878437ee5d463ae6916685a6b2219b5f02b26ed78b4bc494d9dd4`. Dispatch log is `307e755c82d4a4e286675db021d31d34d971264f7fbf82f04ec737b75a52c411`.

Also pin the frozen evaluator `f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476` and evaluation manifest `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`. Any Git-bytes/audit-pin mismatch is fail-closed.

## Frozen evaluator format and trajectory extraction

The frozen evaluator creates `events.jsonl`, `trajectories.jsonl`, and `assistant_outputs.jsonl` with the exact JSON object `{"event":"file_created"}`. It then appends canonical trajectory rows to `trajectories.jsonl`. Therefore require exactly 41 nonempty JSON objects in that file: first the exact one-key marker, followed by exactly 40 canonical rows. No other metadata/event row is permitted. Never rewrite, filter into, or substitute a cleaned trajectory file.

The frozen manifest must contain 40 unique `(task_id, eval_slot)` keys. In manifest order, each trajectory must match `task_id`, `eval_slot`, `condition`, `n20_task_order`, `primary_family`, `eval_seed`, `source_tree_sha256`, `sif_sha256`, and `student_prompt_sha256`. Require 40/40 unique identities, no duplicates/missing/unexpected keys, and exact order. Each reward is integer 0/1; `runtime_failure_count=0`; `1 <= turn_count <= 8`; generation requests equal turn count; parser and timeout counts are nonnegative integers.

## Independent aggregates and ledgers

Independently compute success count/rate, model calls, parser failures, timeouts, runtime failures, and mean turns from the 40 rows. The required result is `18/40 = 0.45`, 260 model calls, 18 parser failures, zero timeouts/runtime failures, and 6.5 mean turns. Compare every aggregate and the frozen status/condition/manifest/training-parquet bindings in `summary.json`; require optimizer, critic, teacher, blind, formal, and Terminal-Bench counters to be zero.

`events.jsonl` must start with the exact marker, contain 40 ordered canonical-result events matching trajectory identity/reward, and exactly one final `run_complete`; its aggregate fields must match the summary. `assistant_outputs.jsonl` must contain exactly 261 nonempty objects: the exact marker plus 260 model-output objects matching the request count. Check consistency/completeness only; do not rescore model text or derive reward from it.

The committed Protocol175 audit must continue to say fail-closed and report its original canonical-validation observation: 41 raw nonempty rows, one exact metadata marker, 40 canonical identities in manifest order, no duplicate/missing/unexpected keys, and failure classification `canonical-output contract violation; not a model-performance conclusion`.

## Implementation and tests

The verifier at `scripts/formal_v23/task04_v5_endpoint_offline_adjudicator_protocol178.py` uses only Python standard-library parsing and hashing. It must not import Torch, Transformers, vLLM, or Ray and must not invoke subprocesses, CUDA, model loading, containers, evaluators, or environment verifiers. Model-free tests cover exact marker acceptance and malformed/missing/duplicate marker, row-count, identity/order, summary, events, and assistant-output mismatch cases, including the actual Protocol175 fixture.

## Terminal status and scientific wording

Only a full PASS may create `OFFLINE_ADJUDICATION_PROTOCOL178.json` with status `TASK04_V5_LR_LOW_ENDPOINT_OFFLINE_ADJUDICATION_PROTOCOL178_PASS` and accept the immutable result `18/40 = 45.0%`. Protocol175 remains historically fail-closed; the valid description is that its evaluator execution completed but its online verifier failed, and Protocol178 later adjudicated the immutable output offline.

Any comparison with BASE `22/40` or historical GRPO `25/40` must say single-seed17, N20, in-pool, preliminary; it is not held-out/generalization evidence, statistical significance, or proof that LR `5e-7` caused a decline. The 18 parser failures are an aggregate across turns and only numerically coincide with the 18 successful trajectories; they are not paired observations.

After tests and full offline adjudication pass, create the result file exclusively, commit and push this protocol, verifier/tests, result, and CURRENT_TASK closeout, reverse-fetch the exact commit and verify changed-file hashes, then stop. No Protocol175/176 record or endpoint artifact is altered.
