# CURRENT TASK — Recover Deleted Frozen SIFs Before Any Further Training

> Recovery protocol:
> docs/151_N36_ACCIDENTAL_SIF_DELETION_RECOVERY.md
>
> Recovery protocol commit:
> 6d3647458b94e82542d08e3a0877188d9ec09ae7

## Immediate state

A storage cleanup removed 14 TRAIN36 SIFs still referenced by the frozen N36 manifest.

Current counters:

- GRPO seed17: 9/9 updates complete
- PURE_RLSD seed17: 9/9 updates complete; final export/loadability PASS
- HINDSIGHT failed before any completed rollout because a required SIF was missing
- HINDSIGHT completed rollouts: 0
- HINDSIGHT critic calls: 0
- HINDSIGHT optimizer updates: 0
- HINDSIGHT_RLSD: NOT_STARTED
- DEV6/blind/Terminal-Bench: 0

NO MORE STORAGE DELETION IS AUTHORIZED.

Do not train or evaluate until recovery branch resolves.

## A. Freeze incident evidence

1. Preserve the corrected cleanup/recovery ledger.
2. Preserve the old server cleanup ledger separately.
3. Produce a machine-readable list of all 14 missing TRAIN36 tasks with:
   - task_id
   - pilot task order
   - source path/tree SHA256
   - frozen SIF path
   - frozen SIF bytes
   - frozen SIF SHA256
4. Verify 22 surviving TRAIN36 SIFs and all 4 DEV4 SIFs against frozen hashes.
5. Commit/push incident evidence.

## B. Exact-file recovery and deterministic rebuild probe in parallel

Time-box active exact recovery work to 60 minutes.

### Exact recovery

Read-only inspect:

- full filesystem exact-SHA matches
- old relay/archive/build roots
- user-accessible backups/snapshots
- deleted-open file descriptors
- filesystem type/mount identity
- configured external backup locations

If an admin-accessible snapshot can be restored quickly, recover ONLY the 14 missing SIFs and verify exact frozen hashes.

### Deterministic rebuild probe

Independently reconstruct the original build/import provenance for:
task_000000_c2722f4e

Frozen identity:

- bytes = 110669824
- SIF SHA256 = 33599abea92806b1d08059174f102f48c803ec4ce7cbea04922864465a1c251d
- source-tree SHA256 = 178e82300acfd0f0b9a16d6d152f8fc6706d6a3fdc70ba27bfb2c58c5da2703a

Build ONE probe into a new recovery directory.
Do not overwrite the canonical missing path.

If the probe matches BOTH bytes and SHA256 exactly, rebuild the other 13 with the identical process.

## C. Exact recovery PASS path

If all 14 original hashes are restored/reproduced:

1. restore canonical paths/symlink chain
2. verify 36/36 TRAIN36 + 4/4 DEV4 SIF hashes
3. model-free requalify all 14:
   - reset
   - pristine verifier reward=0
   - frozen reference solution succeeds
   - final verifier reward=1
   - teardown/reset PASS
4. record:
   N36_ORIGINAL_SIF_14_OF_14_EXACT_RECOVERY_PASS
   or
   N36_SIF_14_OF_14_BYTE_IDENTICAL_REBUILD_PASS
5. restart HINDSIGHT from exact Qwen3-8B fresh initialization
6. keep prior GRPO/PURE_RLSD seed17 results

Do not wait for Supervisor after exact recovery PASS.

## D. If rebuilt probe hash differs

If probe cannot reproduce the frozen SIF SHA:

1. record:
   N36_SIF_BYTE_IDENTICAL_RECOVERY_FAILED
2. DO NOT rewrite old manifest hashes
3. DO NOT launch HINDSIGHT on new-hash SIFs while retaining old GRPO/PURE as a controlled four-arm comparison
4. report:
   - exact probe bytes/hash
   - recovered original build provenance
   - remaining wall-clock estimate
   - family/order distribution of the 22 surviving TRAIN36 tasks

Then use the preauthorized deadline fallback:
- docs/152_DEADLINE_N20_COMMON_SURVIVOR_FALLBACK.md
- commit 8c6b88785a6029b277f22bbf998ceb9200643f14

Unless exact recovery is restored immediately, choose the N20 common-survivor design rather than attempting a full N36 four-arm rerun that is unlikely to fit the deadline.

Freeze exactly 20 of the 22 surviving original-SIF tasks using Protocol 152's deterministic family-coverage / imbalance / original-order rule, then rerun ALL FOUR arms from exact Qwen3-8B initialization with 5 updates / 80 trajectories per method.

Do not silently choose a mixed-environment shortcut and do not wait for another Supervisor round-trip once the N20 preflight passes.

## E. Absolute prohibitions

- no further rm/delete/cache prune
- no replacement task substitution
- no hash editing to match rebuilt files
- no old/new SIF mixed four-arm primary comparison
- no blind/Terminal-Bench
- no reuse of failed HINDSIGHT partial state
- no unrelated process changes
