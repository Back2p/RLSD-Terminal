# Task98-R handoff

This independent branch contains the Task98-R components plus a **model-free runner control-plane candidate**. It is not yet a complete production SFT→merge→GRPO→DEV40 pipeline and does not authorize training or evaluation.

- `TASK98R_PRODUCTION_INTEGRATION_GATE.md`: findings, evidence boundary, and disposition.
- `runtime/`, `config/`, `tests/`: Task98 candidate components, the dry-run controller, and regression coverage.
- `evidence/`: read-only Task86 entry identity audit, preflight attestations, and raw server test logs. Hashes are listed in `SHA256SUMS.txt`.

The control-plane dry-run is wired into the Task98 preflight entrypoint. It validates the planned stage order and reports missing or unpinned Task98-specific stage executors without importing or launching them. Dispatch is hard-disabled. The post-run receipt validator covers SFT, M2′ merge, GRPO, EVAL_READY, and the 40-slot evaluation completion ledger.

Final CPU regression on `lh4090-node031`'s pinned Python 3.12.14 environment, with `CUDA_VISIBLE_DEVICES=""`: Task98-R integration **31/31**, new runner-control **6/6**, and Task98 base batch regression **4/4** (**41/41 total**). The actual Task98 preflight entrypoint also verified the frozen dataset and M0 files, then reported all four stage executors missing/unpinned. Raw logs are in `evidence/unittest-task98r-runner-integration-20261020.log`, `evidence/unittest-task98r-runner-control-20261020.log`, `evidence/unittest-task98-base-runner-20261020.log`, and `evidence/task98r_runner_actual_preflight_20261020.log`. Some tests use a tiny synthetic CPU model; they do not establish Qwen3-8B, Ray/FSDP/NCCL, vLLM, or production worker behavior.

Production remains **BLOCKED**: Task98-specific SFT, merge, GRPO, and evaluation executors are absent or unpinned; the Task98 GRPO execution config is not present in this package; and the successful Task86 evaluation adapter identity (`3bf806…`) is not the adapter hash currently pinned by Task98-R (`76931f…`). Task86 executors have fixed Task86 paths/claims and cannot be called as Task98 workers without an explicit independent implementation and identity binding. No production model, GPU, training, merge, rollout, optimizer, or evaluation was started; no Task98 claim or run root was created.

The preflight/plan schema is v2. The older `task98r_eval_resource_preflight_20261020_final2.json` is retained as historical evidence and is intentionally not accepted by the v2 validator. See the dated runner-integration addendum in the main gate report for the exact blockers and next decision boundary.
