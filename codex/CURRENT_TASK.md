# CURRENT TASK — Formal v2.1 Pinned Hugging Face Source Staging + Dev Replay Audit

> Canonical Supervisor instruction for Codex. Run `git pull origin main`, read this file, and execute exactly as written. Do not broaden scope. **No Formal-v2.1 training or target-model reward screening is authorized.**

## Context

Latest source-recovery audit:
`8fc667a24e02a91441381e463a0d0d75e735ebfa`

Report:
`docs/50_FORMAL_V21_DATA_SOURCE_RECOVERY_AUDIT.md`

That audit ended `BLOCKED_BY_SOURCE_ACCESS_OR_RUNTIME` because:
- pinned GitHub Endless checkout had source code but no task payload directories;
- all 80 locally inventoried historical copies were excluded;
- no upstream dataset snapshot was actually staged;
- therefore fresh accessible task count was 0, but the audit explicitly did **not** establish that the upstream dataset itself was exhausted.

Supervisor independently verified that the Hugging Face dataset
`obiwan96/endless-terminals` is publicly available, is roughly 406 MB / ~2500 synthetic environments, and contains task directories with assets such as:
- `environment/task.json`
- `environment/container.def` / `Dockerfile`
- `environment/test_initial_state.py`
- `solution/o3_summary.json`
- `solution/solve.sh`
- `tests/test_final_state.py`

The dataset revision already frozen in our prior protocol is:
`26ecf78458e7f756e4d06780d5fbf3dd78e91815`

Therefore the next action is **source staging and engineering replay validation**, not generator repair and not training.

The original Formal-v2 preregistration remains closed as `DATA_GATE_FAILED`. Formal v2.1 does not yet have a new preregistration.

---

## Goal

1. Materialize the exact pinned Hugging Face dataset snapshot at revision `26ecf784...` into project-owned storage.
2. Build a complete metadata inventory and apply the sealed historical exclusion boundary.
3. Determine how many **fresh metadata-complete witness-backed tasks** remain.
4. Validate the actual upstream task contract on a deterministic **engineering development subset** using the full lifecycle:

```text
build
-> pristine initial PASS
-> pristine final FAIL
-> frozen upstream solution/solve.sh replay
-> final PASS
```

5. Permanently mark every task touched by this engineering replay audit as **DEV_CONSUMED / excluded from any future Formal-v2.1 confirmatory blind or training pool**.
6. Decide whether the upstream source is ready for a new Formal-v2.1 preregistration.

This task does **not** choose Formal-v2.1 blind identities and does **not** run Qwen3-8B reward screening.

---

## Hard prohibitions

Throughout this task:
- NO target Qwen3-8B policy rollout;
- NO target-model reward screening;
- NO Formal-v2.1 blind identity freeze;
- NO Formal-v2.1 training;
- NO optimizer update;
- NO blind evaluation;
- NO Hindsight critic;
- NO RLSD teacher forward;
- NO teacher guideline generation;
- NO adaptive task generation;
- NO editing or repairing individual upstream tasks;
- NO using dev replay outcomes to choose future confirmatory task identities;
- NO deletion/modification of Task16, Formal-v1, Formal-v2, or fourway scientific assets;
- NO touching other users' files/processes.

A task's upstream `solution/solve.sh` may be executed only as a frozen engineering witness for structural replay validation.

---

## Phase 0 — Preflight

1. Pull `origin/main` and verify it contains commit `8fc667a24e02a91441381e463a0d0d75e735ebfa`.
2. Read:
   - `docs/50_FORMAL_V21_DATA_SOURCE_RECOVERY_AUDIT.md`
   - `docs/evidence/formal_v21/formal_v21_exclusion_manifest.json`
   - `docs/evidence/formal_v21/formal_v21_data_source_audit_manifest.json`
3. Record `df -B1 /mnt/data`.
4. Current free-space reference: `539032662016` bytes.
5. Emergency free-space floor remains `60000000000` bytes.
6. Confirm no project-owned model training/eval process is left from previous tasks.

---

## Phase 1 — Stage the exact Hugging Face dataset snapshot

Dataset identity:
- repo id: `obiwan96/endless-terminals`
- repo type: `dataset`
- revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`

Use a pinned/revision-aware Hugging Face mechanism, e.g. `huggingface_hub.snapshot_download` or `hf download` with the exact revision.

Requirements:
- all cache/data writes must remain in user/project-owned `/mnt/data/ywj/...` paths;
- do not use sudo/global install;
- do not silently fall back to dataset `main` if the exact revision cannot be resolved;
- do not use GitHub source checkout as a substitute for the dataset payload;
- verify the resolved dataset revision/commit identity after download;
- record exact local snapshot path and bytes.

Suggested project root:
`/mnt/data/ywj/formal_v21_source/endless_hf_26ecf78/`

If exact revision access fails: stop with `BLOCKED_SOURCE_STAGING`.

Create small evidence:
`docs/evidence/formal_v21/hf_snapshot_stage_manifest.json`

Record:
- repo/revision
- resolved revision
- local path
- total bytes
- top-level task-directory count
- staging tool/version
- timestamp
- no target-model execution assertion

Do not commit the dataset payload itself to GitHub.

---

## Phase 2 — Full metadata inventory, no builds yet

Enumerate every top-level `task_*` directory in the staged pinned snapshot.

For each task record existence + SHA256 (for small text assets) of:
- `environment/task.json`
- `environment/container.def` if present
- `environment/Dockerfile` if present
- `environment/test_initial_state.py`
- `tests/test_final_state.py`
- `tests/test.sh` if present
- `solution/solve.sh`
- `solution/o3_summary.json`
- any task metadata / instruction file needed by the canonical source contract

Parse `solution/o3_summary.json` only to establish the canonical boolean eligibility condition already used upstream, e.g. whether recorded `pass_at_k["16"] > 0` where that field exists.

Do **not** rank tasks by pass@k magnitude and do not use magnitude for selection.

Define metadata classes:

### `SOURCE_METADATA_ELIGIBLE`
Requires at minimum:
- task spec exists;
- initial verifier exists;
- final verifier exists;
- container definition/build recipe exists;
- non-empty upstream `solution/solve.sh` exists;
- solution witness identity can be hashed;
- canonical archived-solution eligibility condition passes where required by upstream preparation.

### Other explicit failure classes
Examples:
- `MISSING_SOLVE_SH`
- `MISSING_INITIAL_VERIFIER`
- `MISSING_FINAL_VERIFIER`
- `MISSING_CONTAINER_RECIPE`
- `UPSTREAM_SOLUTION_INELIGIBLE`
- `MALFORMED_METADATA`

Create:
`docs/evidence/formal_v21/formal_v21_hf_full_inventory.json`

Report exact counts.

---

## Phase 3 — Apply unified exclusion boundary

Use the sealed exclusion boundary from `docs/50`:
- 138 excluded task IDs;
- 915 excluded artifact hashes;

Re-check exact current manifest rather than trusting only these headline numbers.

For every staged task, determine whether it collides by:
- task ID;
- task JSON hash;
- container/build recipe hash;
- initial/final verifier hash;
- solution/witness hash where available;
- other sealed source/artifact hashes.

Do not treat a renamed duplicate as fresh.

Produce:
`docs/evidence/formal_v21/formal_v21_hf_fresh_inventory.json`

Required headline counts:
- total staged task dirs;
- source-metadata-eligible;
- excluded historical collisions;
- **fresh metadata-eligible after exclusion**.

No target-model reward is allowed.

---

## Phase 4 — Freeze a DEV-ONLY engineering replay subset

We need to validate that the upstream assets actually replay under our current user-space Apptainer runtime **without consuming future confirmatory identities**.

Order all fresh `SOURCE_METADATA_ELIGIBLE` tasks deterministically by:
1. task ID ascending;
2. identity hash as tie-breaker.

Freeze the first **24** as `DEV_REPLAY_BATCH_1` before any build/replay result is known.

Immediately create and commit/push:
`docs/evidence/formal_v21/formal_v21_dev_replay_freeze.json`

For all 24 record:
- task ID
- order index
- hashes
- role = `DEV_ONLY_PERMANENTLY_EXCLUDED`

After this commit, all 24 are permanently excluded from any future Formal-v2.1 confirmatory blind/training pool regardless of replay success/failure.

If fewer than 24 fresh metadata-eligible tasks exist: stop `UPSTREAM_POOL_INSUFFICIENT`.

No Qwen reward screening is involved.

---

## Phase 5 — Replay DEV batch 1 using the upstream lifecycle

For each frozen dev task, sequentially and independently:

1. Build/materialize its environment using the frozen upstream build recipe.
2. Start a fresh disposable instance.
3. Run the frozen initial-state verifier.
   - expected: PASS.
4. Run the frozen final verifier on pristine state.
   - expected: FAIL / unsolved.
5. Start a separate fresh instance if needed to avoid verifier side effects.
6. Execute the exact frozen upstream `solution/solve.sh` without editing it.
7. Run the frozen final verifier.
   - expected: PASS.

A task is `STRUCTURALLY_REPLAYABLE` iff all lifecycle gates pass.

Classify failures explicitly:
- `BUILD_FAILURE`
- `INITIAL_STATE_INVALID`
- `PRISTINE_FINAL_LEAKAGE`
- `WITNESS_EXECUTION_FAILURE`
- `WITNESS_VERIFIER_MISMATCH`
- `GLOBAL_RUNTIME_HARNESS_FAILURE`
- other evidence-backed class

Task-specific repairs are forbidden.

A single **global harness correction** is allowed only when clearly independent of task content and applied uniformly; document append-only before rerun.

Record per-task logs/hashes and create:
`docs/evidence/formal_v21/formal_v21_dev_replay_results.json`

Do not upload SIF binaries to GitHub.

---

## Phase 6 — Predeclared second DEV batch only if needed

This is an engineering source-validation audit, not confirmatory task selection.

After all 24 Batch-1 tasks have been attempted:

- if `STRUCTURALLY_REPLAYABLE >= 16`, do **not** consume more tasks; proceed to Phase 7;
- if `<16`, freeze the **next 24** fresh metadata-eligible tasks in the same deterministic order as `DEV_REPLAY_BATCH_2`, commit/push their identities before replay, and permanently exclude them as dev-only;
- replay all Batch-2 tasks using the identical lifecycle;
- no third batch is allowed in this task.

This stopping rule is predeclared here. It cannot be changed after seeing Batch-1 outcomes.

If Batch 2 is used, create:
`docs/evidence/formal_v21/formal_v21_dev_replay_freeze_batch2.json`

All Batch-2 tasks are permanently excluded from future confirmatory pools.

---

## Phase 7 — Source viability gate

Compute:
- dev tasks attempted: 24 or 48;
- structurally replayable dev tasks;
- replayability fraction;
- fresh metadata-eligible tasks remaining **after historical exclusions and after removing all dev-consumed IDs**.

Return `READY_FOR_V21_PREREGISTRATION` only if all are true:

1. exact HF revision was successfully staged;
2. lifecycle has been demonstrated on at least **16 structurally replayable dev tasks**;
3. at least **100 untouched fresh metadata-eligible tasks** remain after dev consumption;
4. no target-model reward rollout occurred;
5. no confirmatory blind/training identity was selected;
6. no task-specific repair was used.

The `100` threshold is a source-capacity planning gate, not a claim that all 100 are replayable. The purpose is to ensure a large untouched reservoir remains for a separately preregistered confirmatory selection procedure.

If lifecycle success <16 after 48 dev tasks:
`BLOCKED_UPSTREAM_RUNTIME_OR_REPLAYABILITY`.

If untouched fresh metadata-eligible remainder <100:
`BLOCKED_UPSTREAM_POOL_CAPACITY`.

---

## Phase 8 — Update the permanent exclusion ledger

Append every DEV batch task identity/artifact hash to the Formal-v2.1 exclusion ledger with reason:
`ENGINEERING_DEV_CONSUMED_NOT_CONFIRMATORY_ELIGIBLE`.

Do not delete prior exclusion entries.

Create/update an append-only dev-consumption manifest:
`docs/evidence/formal_v21/formal_v21_dev_consumed_manifest.json`

This ensures future Formal-v2.1 preregistration cannot accidentally use tasks whose verifier/reference behavior we already inspected.

---

## Phase 9 — Report

Create:
`docs/51_FORMAL_V21_HF_SOURCE_STAGING_AND_DEV_REPLAY.md`

It must answer:

1. Was exact HF revision `26ecf784...` staged successfully?
2. How many task directories are in that snapshot?
3. How many satisfy source metadata eligibility?
4. How many collide with historical exclusion?
5. How many fresh metadata-eligible remain?
6. How many dev tasks were consumed: 24 or 48?
7. How many dev tasks are structurally replayable?
8. Main replay failure modes?
9. How many untouched fresh metadata-eligible tasks remain after dev exclusion?
10. Is the source ready for a **new Formal-v2.1 preregistration**?

Important wording:
- do not call untouched metadata-eligible tasks `verifier-valid` unless replayed;
- do not claim Formal-v2.1 is ready to train;
- do not claim statistical evidence from the dev audit;
- dev replay exists only to validate source/runtime contract.

Also create:
`docs/evidence/formal_v21/formal_v21_hf_source_stage_summary.json`

---

## Storage / process safety

Current free-space reference:
`539032662016` bytes.

The HF snapshot itself should be small relative to model checkpoints. Build dev SIFs sequentially; do not build 24/48 concurrently.

Where safe, keep only what is necessary to preserve reproducibility of the dev audit. **Do not delete anything from prior scientific experiments.** If dev-generated SIF cleanup is desired, first seal path/hash/bytes and only clean artifacts created by this task; report exact deletion. If uncertain, keep them.

Stop if free space approaches the 60 GB emergency floor or shared storage becomes abnormally degraded.

Release all task-owned build/test processes at completion. Do not touch unrelated processes.

---

## Git output

Commit/push small manifests/reports only. Do not upload dataset payload or SIF binaries.

Suggested final commit:
`formal-v21: stage pinned HF Endless source and validate dev replay`

---

## Completion format

```text
Formal v2.1 HF source staging/dev replay complete.

Commit: <sha>
Overall: READY_FOR_V21_PREREGISTRATION / BLOCKED_SOURCE_STAGING / UPSTREAM_POOL_INSUFFICIENT / BLOCKED_UPSTREAM_RUNTIME_OR_REPLAYABILITY / BLOCKED_UPSTREAM_POOL_CAPACITY / BLOCKED_ENGINEERING_GATE
HF revision staged: YES/NO
Resolved revision: ...
Dataset bytes: ...
Task directories: ...
Source metadata eligible: ...
Historical collisions: ...
Fresh metadata eligible before dev consumption: ...
DEV batches: 1 or 2
DEV tasks consumed: 24 or 48
Structurally replayable DEV: ...
Replayability fraction: ...
Untouched fresh metadata eligible remaining: ...
Target-model reward rollouts: 0
Optimizer updates: 0
Blind evaluation trajectories: 0
Confirmatory identities selected: NO
Files deleted from prior experiments: NONE
Free space: ...
Report: docs/51_FORMAL_V21_HF_SOURCE_STAGING_AND_DEV_REPLAY.md
```

## Supervisor note

Even if this returns `READY_FOR_V21_PREREGISTRATION`, do **not** select blind tasks, run Qwen3-8B reward screening, or start training. Wait for a new Supervisor-authored Formal-v2.1 preregistration task.
