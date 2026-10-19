# Task98-R M0 evaluation model-identity remediation

Date: 2026-10-20 (Asia/Shanghai)

## Scope and decision boundary

This change addresses only the missing disk-backed identity check for evaluation plans whose model role is `M0`. It does not add a production runner or authorize training, merge, GRPO, model inference, or DEV40 evaluation. No claim, run root, checkpoint, export, or evaluation output was created.

## Implementation

`validate_evaluation_model_binding()` now requires the actual absolute/canonical M0 directory, its frozen merge-recovery receipt file, and the `config.json` inside that directory. It calls the existing `verify_m0_tree()` and additionally requires the receipt's `final_path` to equal the evaluated model root. This verifies the frozen receipt SHA, 14-file inventory, each file's size and SHA256, frozen tree SHA, and config SHA. Merely supplying the three expected hash strings is no longer sufficient.

`build_evaluation_plan()` stores the resolved receipt and config paths in the plan. `validate_evaluation_plan()` reopens those paths and reruns the M0 tree check, so `EVAL_READY` cannot rely on an earlier caller assertion. M2-prime and GRPO-final identity branches retain their existing receipt-based path and reject M0-only path parameters.

## Frozen M0 artifact checked on the server

- Model root: `/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17`
- Receipt: `/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/TASK83_MERGE_RECOVERY_RECEIPT_V2.json`
- Config: `<model root>/config.json`
- Verified inventory: 14 files; tree SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`
- Receipt SHA256: `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`
- Config SHA256: `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`
- The receipt's `final_path` equals the model root above.

These checks read and hash files only; they do not deserialize or load model weights.

## Tests

Execution host: `lh4090-node031`. Runtime: `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14, PyTorch 2.7.0+cu128, Transformers 4.53.0. Both commands set `CUDA_VISIBLE_DEVICES=` and used the isolated candidate under `/tmp/task98r-review-fs-grpo-20261020` with the frozen Task98 data fixture.

| Suite | Result | Duration |
|---|---:|---:|
| Task98-R production-integration CPU suite | 29/29 PASS | 42.630 s |
| Original Task98 batch regression | 4/4 PASS | 1.772 s |
| Total | **33/33 PASS** | **44.402 s** |

Complete verbose stdout from the final rerun is preserved in [`unittest-task98r-final-m0-20261020.log`](unittest-task98r-final-m0-20261020.log) and [`unittest-task98-base-final-m0-20261020.log`](unittest-task98-base-final-m0-20261020.log). The older `unittest-overlay-final.log` remains a historical 16-test snapshot and is not the latest run.

New M0 coverage verifies: a valid synthetic M0 and plan survive plan validation and `EVAL_READY`; plan validation rechecks its stored root; missing model directory is rejected; modified weight bytes are rejected; a config path outside the frozen tree is rejected; a mismatched receipt is rejected; and the real frozen server M0 passes the 14-file identity check.

One early test-assembly run errored because synthetic M0 constants remained patched while a synthetic GRPO receipt was being built. The test setup was narrowed to isolate GRPO receipt validation for that M0 path-propagation test. The final full rerun reported 29/29 and 4/4 passing. The setup error occurred before any production model or GPU path.

## Activity counters and limits

- `CUDA_VISIBLE_DEVICES`: empty for both suites.
- Production model loads/forwards: 0.
- Generation/rollouts: 0.
- Production optimizer updates/training: 0.
- Merge and endpoint evaluation: 0.
- Claim and Task98 run root: not created.
- Synthetic CPU model forward/backward from preexisting component tests may run; this is not production training evidence.

The result is limited to CPU-level identity and integration contracts. The overall Task98-R state remains `COMPONENT_LEVEL_ONLY / TRAINING_AND_EVALUATION_NO_GO`.
