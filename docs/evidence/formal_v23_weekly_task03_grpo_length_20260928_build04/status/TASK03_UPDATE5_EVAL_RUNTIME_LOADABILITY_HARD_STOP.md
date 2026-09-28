# TASK03 update-5 endpoint evaluation: runtime loadability hard stop

**Status:** `TASK03_EVAL_UPDATE_5_RUNTIME_LOADABILITY_HARD_STOP`

**Classification:** pinned runtime/checkpoint architecture incompatibility; no endpoint trajectory was produced.

**Scope:** the one authorized update-5, 40-trajectory endpoint attempt was consumed. No retry or additional model-call authorization is implied.

## Observed evidence

- The 20-update seed17 GRPO training process exited successfully after 20 finite optimizer updates. It recorded 320 canonical training reward rollouts and 2,063 generation-request attempts. Checkpoint/export pairs for updates 5, 10, and 20 exist.
- The update-5 evaluation runner exited with code 1 during vLLM worker initialization, before the first generation request. `RUN_STARTED.json` records `model_calls=0`, `optimizer_updates=0`, `critic_calls=0`, and `teacher_forwards=0`.
- The evaluation run directory contains only `RUN_STARTED.json` and three placeholder JSONL ledgers (`events.jsonl`, `trajectories.jsonl`, `assistant_outputs.jsonl`), each containing only `{"event":"file_created"}`. Therefore the endpoint has **0 canonical trajectories**; this is not a 0/40 reward result.
- Exact failure from the pinned vLLM 0.9.2 / Transformers 4.53.0 runtime: `ValueError: Cannot find model module. 'FSDPQwen3ForCausalLM' is not a registered model in the Transformers library ... and 'AutoModel' is not present in the model config's 'auto_map'.`
- The base model config declares `model_type=qwen3`, `architectures=["Qwen3ForCausalLM"]` (SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`). The exported update-5/10/20 checkpoint configs declare `architectures=["FSDPQwen3ForCausalLM"]` (shared SHA256 `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8`). The pinned Transformers registry maps `qwen3` to `Qwen3ForCausalLM`; the exported architecture name is not registered in this runtime, and the TASK03 runtime overlay contains no matching class.
- Static/hash and adapter preflights had passed, but did not instantiate vLLM against the exported checkpoint architecture. This is a runtime-loadability gap, not evidence about endpoint capability or GRPO quality.

## Counters and host state at inspection

- Update-5 endpoint: 0/40 canonical trajectories; 0 generation requests; 0 optimizer updates; 0 critic calls; 0 teacher forwards.
- BASE endpoint previously sealed: 40/40 trajectories, 22 successes; 270 generation-request events; optimizer/critic/teacher counters all zero.
- GRPO training: 20/20 optimizer updates; 320 canonical target reward rollouts; 2,063 generation-request attempts.
- No TASK03 runner/evaluation process remained. All eight GPUs were at 0 MiB allocated. `/mnt/data` had 1,642,552,393,728 bytes free at the final read-only check.
- The frozen original `SHA256SUMS` was not modified. The 12 transferred preflight/status/evaluation evidence files were independently checked against remote SHA256 values; see `TASK03_UPDATE5_EVAL_SHA256SUMS`.

## Required disposition

Protocol 159's runtime-mismatch hard stop applies. Preserve this attempt and the existing training/checkpoint artifacts. Do not run update-10 or update-20 endpoint evaluations, retry update-5, alter the export/config/runtime/model, start TASK04, or launch any other model/evaluation workflow under the current authorization. Any remediation and any new model-call attempt require a separate, explicit status/protocol authorization on GitHub `main`, followed by model-free compatibility preflight and hash/reverse verification. Do not infer reward 0 from the empty endpoint ledger.
