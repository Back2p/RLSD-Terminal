# Task114 CPU test results

## Final outcome

`PATCH_INTEGRATION_PASS_CPU_ONLY`

No GPU was used; the tests were run with `CUDA_VISIBLE_DEVICES=""`. No production Qwen3-8B model was loaded, and no claim, training, merge, GRPO, or evaluation was run.

## Test suites

| Suite | Result | Evidence |
|---|---:|---|
| Task114 integration tests | 10/10 PASS (68.172 s) | `evidence/TASK114_CPU_TESTS_FINAL.log` |
| Task86 Recovery-03 actual Trainer-loop regression | 3/3 PASS | `evidence/TASK114_TASK86_TRAINER_LOOP_REGRESSION.log` |
| Task98 regression | 4/4 PASS | `evidence/REGRESSION_TASK98_FINAL.log` |
| Task98-R runner regression | 6/6 PASS | `evidence/REGRESSION_test_task98_runner_FINAL.log` |
| Task98-R production integration regression | 31/31 PASS | `evidence/REGRESSION_test_task98r_production_integration_FINAL.log` |
| Task109 executor regression | 12/12 PASS | `evidence/REGRESSION_test_task109_executors_FINAL.log` |
| Task110 SFT-only regression | 17/17 PASS | `evidence/REGRESSION_test_task110_sft_only_FINAL.log` |
| Task111 distributed initialization regression | 4/4 PASS | `evidence/REGRESSION_TASK111_FINAL.log` |

The inherited Task98–111 regression total is **74/74**. Including Task114 (10) and the Task86 Trainer-loop regression (3), the final validated suites contain **87 passing test cases**; do not interpret this as 87 tests of real GPU/FSDP training.

## What the tests exercise

The Task114 suite verifies the frozen base/patch/patched Trainer hashes and single-line delta; builds the isolated overlay; imports `Trainer` from that overlay in the parent; rejects an unpatched import and wrong FSDP version; rejects an existing run root; rejects dispatch without the Task114 binding before claim creation; verifies the runtime bundle; and checks pre-forward diagnostic persistence and rejection of a stale model reference.

The torchrun case launches two actual CPU ranks with Gloo, confirms the patched Trainer module identity within both processes, executes a collective, and exits cleanly. The Task86 regression calls the real Transformers Trainer training loop with synthetic model and Accelerator objects, not a stand-in training-loop implementation.

## Preserved setup failures

The evidence directory retains the initial Task114 8/8 pass before the two additional fail-closed cases were added, the first inherited regression invocations that lacked frozen-fixture environment variables, and the first Task111 invocation that lacked its baseline-source fixture. The initial overlay inventory mismatch (`trainer.py.orig` was absent from the first copied overlay) was diagnosed from the build output and corrected before the final 10/10 suite, but that failed build output was not captured as a separate retained log. The final reruns use the frozen fixture paths and pass. These were setup/integration corrections, not evidence of production training.

## Not verified

No real FSDP-v1 wrapping, NCCL collective, CUDA visibility in production ranks, Qwen3-8B load/forward/backward, LoRA+FSDP integration, optimizer step, 34-update completion, adapter export, or SFT completion receipt was produced. The mock prepared wrapper is only a CPU test double. A new one-shot training authorization and live resource checks are still required.
