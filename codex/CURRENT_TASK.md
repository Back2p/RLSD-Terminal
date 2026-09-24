# CURRENT TASK — Safely Commit Batch-1 Freeze, Then Resume End-to-End Run

> Execution-safety handoff:
> `docs/124_FORMAL_V23_BATCH1_SAFE_FREEZE_COMMIT_HANDOFF.md`
>
> Safety commit:
> `8fe3cc84f5a8b6d404059d662c9c5eabc14cbf75`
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

The only current blocker is that the completed Batch-1 pre-Qwen freeze
artifacts are not yet committed to GitHub main.

## Dirty checkout safety

A local checkout is stale and contains untracked files.

DO NOT:

- pull/merge/rebase there
- clean/delete untracked files
- commit from that checkout
- overwrite local user work

Use a fresh isolated worktree or temporary clone from the latest origin/main.

## Execute now

1. Fetch latest origin/main.
2. Create a clean isolated worktree/clone from the exact latest main SHA.
3. Copy only the already-produced Batch-1 pre-Qwen evidence from the approved
   server output root.
4. Verify byte-for-byte SHA256 equality before/after copy.
5. Verify:
   - 32 selected qualified tasks
   - exclusions exactly 264 and 272
   - 34/34 BUILD_PASS
   - ranks 97..128
   - seeds 70768..71023
   - 256 rollout keys
   - unchanged family/source/SIF identities
   - no Batch-0 overlap
   - no blind overlap
   - Batch-1 model/canonical counters = 0/0
6. Commit only the Batch-1 freeze evidence/manifests/ledgers + compact result
   report.
7. Push to GitHub main.
8. Fetch the committed files back from GitHub and verify hashes against the
   server-sealed copies.
9. Record:
   `BATCH1_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

## Legacy Apptainer starter

Read-only classify it.

Do not kill by PID alone.

If non-conflicting, leave untouched and proceed.
If it demonstrably conflicts with current Batch-1 execution, STOP.

## After verified GitHub push

Immediately run Batch-1 H8 screening:

- 32 tasks x 8
- ranks 97..128
- seeds 70768..71023
- exact frozen Qwen3-8B/H8/runtime08/vLLM-0.9.2 contract

Then continue the master Protocol-123 chain automatically through:

screen expansion -> CORE_MIXED pool -> DEV benchmark -> automatic N selection
-> 12 formal training runs -> blind evaluation -> final figures/report.

Only stop on the hard scientific/runtime/storage gates already frozen.
