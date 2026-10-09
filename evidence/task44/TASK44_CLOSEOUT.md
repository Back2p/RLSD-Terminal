# Task44 closeout — GRPO production contract repair and bounded sync diagnostic

Status: **STOPPED — A2 did not close; no GPU/model session was authorized or started.**

## Scope and timing

- Taskbook: `44_GRPO生产合同修复与单次同步诊断授权.md`
- Taskbook SHA256: `cdd380a08da28db9e4ae90c97bd0978c6e09e62c65e43307b9348d802e569e3b`
- Authoritative source base: GitHub main `c4071aa808081a857a6b645006bb60e68add0d0e`
- Task43 evidence branch base: `e27acb868638e9778e2b9453dcd080426535d6f2`
- T0: `2026-10-09T16:18:50Z`
- A2 fail-closed decision: `2026-10-09T16:32:25Z` (13m35s; within Task44 A's 60-minute limit)
- Final server status seal: `2026-10-09T16:41:00Z`
- Inherited hard deadline: `2026-10-10T03:29:20Z`; Task44 wall deadline: `2026-10-09T18:48:50Z`.

## Gate disposition

| Gate | Result | Evidence |
|---|---|---|
| A1 — CPU/Gloo production FSDP2 clipping and independent canonical oracle | **PASS** | `results/TASK44_A1_GLOO_RESULT.json`; `cpu/test_task44_fsdp2_clip_gloo.py` |
| A2 — Task36 row provenance, temperature-matched vLLM fixed-token scoring, receiver sync attestation | **BLOCKED / FAIL-CLOSED** | `results/TASK44_A2_AUDIT_RESULT.json`; exact-hash runtime references under `reference/` |
| A3 — launcher-equivalent READY dry-run | **NOT RUN** | A2 is incomplete; taskbook prohibits READY/model claim until A2 passes |
| B — one production-path 16-row synchronization diagnostic | **NOT RUN** | No READY and no claim; no model/GPU work |

## A1 result

The CPU/Gloo test loaded the exact Task36 FSDP2 clipping helper from `skyrl/skyrl_train/distributed/fsdp_utils.py` (SHA256 `407d13b497c8efcb257d87489136dba085a9a9fb4585f8e377a452a3b5ede288`) in the pinned server Python (`torch 2.7.0+cu128`). Four Gloo ranks tested pure Shard, pure Replicate, both mixed Shard/Replicate dimension orders, 2D multi-axis Shard, and uneven Shard. Returned clipping norms and clipped canonical tensors matched the independent oracle; missing gradients were ignored and Partial was explicitly refused by the diagnostic statistics path. CUDA remained uninitialized.

The first two runs exposed only mistakes in the new test oracle: PyTorch's pinned clipping code uses a `1e-6` denominator epsilon, then the comparison tolerance was narrowed to the Task44 pre-frozen FP32 tolerance (`rtol=1e-5`, `atol=1e-7`). The final run passed. No production loss, reduction, optimizer, clip threshold, or FSDP behavior was changed.

## A2 findings that prevent READY

1. The 16-row frozen artifact (`fde193e8…59115`) is internally consistent: saved prompt and response IDs concatenate to saved sequence IDs; row hashes, binary loss masks, action counts, and old-logprob positions/finite values agree. This proves the stored trainer-side row contract only.
2. Task36's generation output contract persists response text, stop reason, generated-token count, and stop details, not original vLLM sampled response token IDs. The subsequent trainer response IDs are formed from the updated text/tokenizer path. Therefore historical sampler-to-trainer sampled-token identity remains **UNKNOWN**; retokenization cannot recover the missing original IDs. The frozen JSON also does not persist explicit position IDs or attention masks.
3. Pinned vLLM is `0.9.2`. Its prompt-logprob path calls `model.compute_logits(...)` and then `sampler.compute_logprobs(logits)`; the pinned sampler implements this as raw `logits.log_softmax(...)`, with no `temperature` input. Task36 policy scoring is temperature `0.7`. Thus the available prompt-logprob output is not a temperature-matched fixed-token score. The public request path also requires `max_tokens >= 1`; no zero-decode scoring route was qualified.
4. The pinned SkyRL `InferenceEngineOutput` and vLLM wrapper return only `responses` and `stop_reasons`, so prompt-logprob data is discarded by the current transport schema.
5. The sender dispatches `update_weight` after gathering/casting the FSDP tensor, while vLLM calls `model_runner.model.load_weights`. The pinned receiver and sender do not return or verify a receiver-side full-weight digest/version attestation. Successful RPC return alone would not satisfy Task44's actual-weight receipt contract.

These are **contract/evidence gaps**, not proof that GRPO's optimizer or vLLM weight loading is scientifically wrong. No output suggests a change to LR, KL, sampling, or GRPO.

## Resource and activity snapshot

Fresh server snapshot at `2026-10-09T16:32:25Z`:

- `/mnt/data` available: `1,110,787,682,304` bytes.
- Task44 diagnostic reservation: `2,147,483,648` bytes.
- Projected free: `1,108,640,198,656` bytes, above the `1,000,000,000,000`-byte guard by `108,640,198,656` bytes.
- Eight RTX 4090s: `0 MiB` each; utilization snapshot 2% on GPU 5 and 0% on the others; `nvidia-smi --query-compute-apps` returned no compute PID.
- External GPU-enabled containers and the unrelated AgentWorld tmux service existed; they were not entered, stopped, signaled, or modified. No Task44 runner remained.
- Task44 local CPU test processes exited. No Task44 READY, claim, training root, checkpoint, generation, evaluator, or endpoint was created.

Exact Task44 counters:

| Item | Count |
|---|---:|
| Qwen/model loads | 0 |
| model/generation calls | 0 |
| policy/reference forwards | 0 |
| optimizer updates | 0 |
| critic calls | 0 |
| teacher forwards | 0 |
| endpoint/evaluation trajectories | 0 |
| READY attestations / model claims | 0 / 0 |

## Preservation and stop

Task43 remains unchanged and closed as `DIAGNOSTIC_ONLY_NO_TRAIN`. Its one diagnostic update was not reused. Task44 created no authorization/claim; no retry or resume occurred. This closeout is the stop point. Do not create a second Task44 GPU session or Task45 automatically.

The single next recommendation is to redesign only the missing observability contract in a separately reviewed task: a temperature-correct fixed-token scorer that returns scores through the inference RPC, plus a receiver-side actual-weight digest/version receipt and explicit provenance for sampled response IDs. Until then, the actual policy-to-vLLM scoring/synchronization contract remains **UNKNOWN**. Do not infer a GRPO performance cause from this audit.

## Final read-only server confirmation

At `2026-10-09T16:41:00Z`, the final read-only check confirmed:

- `lh4090-node031`; all eight RTX 4090s reported 0 MiB allocated; utilization was 0% except GPU 7 at 2%; `nvidia-smi --query-compute-apps` listed no compute PIDs.
- No Task44/Task04 Python runner was found. The Task44 root contained only its status/T0 records and the uploaded CPU/Gloo test; no READY, claim, run output, or endpoint artifact existed.
- `/mnt/data` had `1,110,786,506,752` bytes free. With the unchanged 2 GiB reservation, projected free was `1,108,639,023,104` bytes, `108,639,023,104` above the guard.
- Docker listed `vllm` and `verl` containers as running. They were not entered, stopped, or modified; no GPU compute PID was present.
- The exact original `ACTIVE` status bytes were preserved at `status/TASK44_SINGLE_INSTANCE_INITIAL.json` (SHA256 `bbc88debd2665c3e152291f9e886c8762f30a64225a4b39c03221ae67cff8c09`); the current status was atomically replaced with `STOPPED_A2_GATE_BLOCKED` at `16:41:00Z`. The server copy of the Task44 evidence checksum manifest passed. No model authorization or claim was created.

This confirmation does not reopen A2 or authorize B. Model-related counters remain zero.
