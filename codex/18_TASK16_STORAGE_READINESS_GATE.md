# Codex Task 18 — Task 16 storage readiness gate

## Goal

Make the already-frozen Task-16 pilot operationally safe to launch **without changing any scientific setting**.

This task is storage-only. Do not start training or evaluation.

## Frozen scientific state

Do not change:

- arms: GRPO / Hindsight / Hierarchical;
- training seeds `[17,41]`;
- selected training tasks;
- six blind evaluation identities;
- training/evaluation schedules;
- estimator coefficients or semantics;
- teacher guidelines;
- analyzer;
- resolved configs;
- primary endpoint or decision rule.

Optimizer updates must remain `0`; evaluation must remain `0/144`.

## Hard storage gate

Frozen full reservation is:

`212,673,888,256` bytes.

Require at least **40,000,000,000 bytes additional residual headroom** before launch:

`free_bytes >= 252,673,888,256`.

If this cannot be achieved safely inside `/mnt/data/ywj`, stop and report `STORAGE_BLOCKED`.

## Procedure

1. Inspect GPU/process state read-only; do not disturb other users or unrelated project processes.
2. Produce a recursive size inventory under `/mnt/data/ywj` sufficient to identify the largest project-owned paths.
3. Classify candidate reclaim paths into:
   - reproducible caches/temp;
   - failed-run scratch;
   - superseded duplicate/intermediate checkpoints/exports;
   - generated SIF/build cache no longer required;
   - canonical evidence / frozen data / current model init / active artifacts (must retain).
4. Before deletion, write a compact deletion plan with exact paths, sizes, rationale, and whether a hash/compact evidence artifact already preserves the scientific record.
5. Delete only project-owned reproducible/redundant artifacts. Never delete blind Task-16 tasks, frozen Task-16 manifests/configs/guidelines/schedules, the original Qwen3-8B initialization, current source/runtime, or canonical compact evidence needed to audit Formal v1, Task 14, Task 15, and Task 16.
6. Recompute free bytes after cleanup.
7. Verify no GPU/task16 process remains and no unexpected file outside `/mnt/data/ywj` changed.
8. Commit only the compact storage-readiness report/manifest; do not commit large artifacts.

## Deliverable

Create `docs/39_TASK16_STORAGE_READINESS_REPORT.md` containing:

- pre-cleanup free bytes;
- exact deleted paths and reclaimed sizes;
- post-cleanup free bytes;
- required threshold `252,673,888,256` bytes;
- PASS/BLOCKED decision;
- confirmation optimizer updates remain `0`;
- confirmation evaluation remains `0/144`;
- confirmation blind tasks untouched;
- confirmation scientific freeze unchanged.

If PASS, the completion label is `READY_FOR_TASK16_TRAINING_LAUNCH`.
If not, use `STORAGE_BLOCKED`.
