# CURRENT TASK — Batch-1 Runner Preflight, Screening, and End-to-End Run

> Execution-safety handoff:
> `docs/124_FORMAL_V23_BATCH1_SAFE_FREEZE_COMMIT_HANDOFF.md`
>
> Safety commit:
> `8fe3cc84f5a8b6d404059d662c9c5eabc14cbf75`
>
> Batch-1 freeze result:
> `docs/125_FORMAL_V23_BATCH1_PRE_QWEN_FREEZE_RESULT.md`
>
> Freeze commit:
> `793ab56c412b81ee61deaf5df6455846c7c39d95`
>
> Runner compatibility amendment:
> `docs/126_FORMAL_V23_BATCH1_SCREEN_RUNNER_COMPATIBILITY_AMENDMENT.md`
>
> Master experiment protocol:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`

## Immediate status

Batch-1 qualification is complete:

- 32 RUNTIME_QUALIFIED
- exclusions: ordered_index 264 and 272
- Batch-1 screening = 0 / 256
- Batch-1 target-model calls = 0
- optimizer/critic/teacher/evaluation = 0
- free space ~1.507 TB

The Batch-1 pre-Qwen freeze artifacts are committed and verified on GitHub
main. Freeze status:

`BATCH1_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

Batch-1 Qwen screening remains 0 / 256. A model-free runner compatibility
patch now accepts the exact Batch-1 manifest without changing any frozen
manifest or scientific setting; its focused tests pass. The remaining launch
gate is a real server-side `--validate-only` pass against the frozen source,
SIF, model, runtime08/vLLM 0.9.2, and r2 relay/bundle.

## Dirty checkout safety

A local checkout is stale and contains untracked files.

DO NOT:

- pull/merge/rebase there
- clean/delete untracked files
- commit from that checkout
- overwrite local user work

Use a fresh isolated worktree or temporary clone from the latest origin/main.

## Legacy Apptainer starter

Read-only classify it.

Do not kill by PID alone.

If non-conflicting, leave untouched and proceed.
If it demonstrably conflicts with current Batch-1 execution, STOP.

## Execute now

1. Deploy the committed compatibility runner from a clean isolated checkout
   rooted at the latest `origin/main`; do not modify the dirty/stale checkout
   or the frozen Batch-1 evidence.
2. Run `--validate-only` against the four committed Batch-1 manifests and the
   existing server source/SIF/model/runtime assets. Require
   `MODEL_FREE_PREFLIGHT_PASS`, 32 tasks, ranks 97..128, 256 keys, seeds
   70768..71023, all source/SIF hashes verified, and zero model/training/
   critic/teacher/evaluation calls.
3. If preflight passes, run Batch-1 H8 screening exactly as Protocol 122/123:
   32 frozen tasks, 8 slots/task, ranks 97..128, seeds 70768..71023, same
   Qwen3-8B/H8/runtime08/vLLM-0.9.2 configuration. No task/seed replacement,
   no valid-outcome resampling, and no blind calls.
4. Continue the authorized Protocol-123 chain after the screening gate. Do not
   launch a later phase until its frozen data, timing, budget, storage, and
   scientific-integrity prerequisites are met.

If the server preflight finds any source/SIF/runtime/model/manifest mismatch,
stop before the first Qwen request and preserve the evidence. Do not edit a
frozen manifest to make it pass.

## End-to-end authorized chain after screening

Continue the master Protocol-123 chain automatically through:

screen expansion -> CORE_MIXED pool -> DEV benchmark -> automatic N selection
-> 12 formal training runs -> blind evaluation -> final figures/report.

Only stop on the hard scientific/runtime/storage gates already frozen.
