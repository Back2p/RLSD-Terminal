# Task41 closeout — fail-closed before diagnostic forward

**Final status:** `TASK41_DIAGNOSTIC_FAIL_CLOSED_MODEL_INIT_OOM`  
**Decision:** the single GPU diagnostic claim was consumed. No retry, resume, second root, or parameter/config change was made. Conditional GRPO training and endpoint evaluation were not authorized after this gate failed.

## Scope and timeline

- Task41 T0: `2026-10-09T12:57:21Z` (Shanghai `20:57:21`).
- Remote root: `/mnt/data/ywj/formal_v23_task41_grpo_contract_20261009T125721Z`.
- GitHub `main` baseline at execution: `ff0b7d9c29677f00e2ee6d634c2b17c5460ed285` (Protocol178 closeout). Task41 is a separate later user-authorized GRPO diagnostic; it did not resume Protocol175/176 or Task40.
- One diagnostic claim: created `2026-10-09T13:11:35.663395Z`; launcher exit recorded `2026-10-09T13:12:58.414175Z`, return code 1.

## What passed before the claim

- Pinned Ray 2.44.0 CPU-only bootstrap passed. The actual socket paths were 88 and 82 bytes, below the Linux 107-byte limit; its own Ray session shut down.
- Model-free helper tests passed 5/5; frozen Task40 prompt-identity regression passed 7 assertions; Task41 mapping qualification passed 16 assertions.
- Fresh READY source/config/input/CPU-evidence hashes and frozen model-tree verification matched. The exclusive prelaunch audit passed and recorded zero model activity before claim.
- At launch, all eight RTX4090s reported 0 MiB and no NVIDIA compute-app PID. Two external Docker containers (`vllm`, `verl`) remained running with `--gpus all` access requests, but no GPU compute process was present; neither container nor its processes were touched.
- `/mnt/data` free before the diagnostic reservation: `1,110,790,471,680` bytes; after the 2,000,000,000-byte reservation: `1,108,790,471,680`, above the fixed `1,000,000,000,000`-byte guard.

## Failure evidence and interpretation

The diagnostic reached Ray and began Qwen3-8B inference-engine and FSDP policy/reference model loading. It failed during `trainer.build_models()` → `TurnCreditPolicyWorker.init_model()` → `fsdp2_load_full_state_dict()`: allocation of 2.32 GiB on GPU 0 failed with only 1.87 GiB free. The traceback is preserved in `worker.log`; the claim and EXIT record are immutable.

This is a **model-initialization memory failure**, not a long-sequence PPO update failure and not evidence that GRPO or the probability/gradient/synchronization contracts passed or failed. The diagnostic did not reach the first planned forward, weight-sync audit, or optimizer step. Partial model loading was attempted; a fully initialized model stack was not achieved.

## Activity counters

| Activity | Count / status |
|---|---:|
| Model initialization | Attempted; failed before full stack initialization |
| Policy/reference forward rows | 0 |
| Inference scoring rows | 0 |
| Generation requests / rollout rows | 0 / 0 |
| Diagnostic optimizer updates | 0 |
| Critic calls | 0 |
| Teacher forwards | 0 |
| Endpoint evaluations | 0 |
| Task41 retries/resumes | 0 |

There is no endpoint score; report it as **NOT AVAILABLE**, not 0/40. No GRPO training result was produced. The Task40 claim/exit and all prior evidence remain unchanged.

## Post-failure host state

At `2026-10-09T13:14:02Z`, the eight GPUs were back to 0 MiB (GPU 7 showed a transient 1% utilization sample), NVIDIA compute-app listing was empty, no Task41/Ray process remained, and `/mnt/data` had `1,110,790,377,472` bytes free. External Docker containers were left running and untouched. No cleanup was performed.

**Stop:** Task41 ends here. Any further GPU diagnostic, training, or endpoint work requires a separately scoped authorization; this closeout does not authorize one.
