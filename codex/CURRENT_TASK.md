# CURRENT TASK — Formal v2 Verifier-Gate Correction + Materialization Resume

> Canonical Supervisor instruction for Codex. Run `git pull origin main`, read this file, and execute exactly as written. Do not broaden scope. Formal-v2 training is still **NOT authorized**.

## Context

Frozen preregistration:
`9be792471075425e4ca64618e8b661465c08754b`

Blocked materialization attempt:
`e7d34a10b315aca651da9850dc4ed49efd7f92d7`

The blocked report recorded:
- 36/36 candidate definitions materialized;
- 26/36 SIF builds succeeded;
- only 4/36 were counted as `initial+final verifier pass`;
- zero model reward screening, zero blind reward, zero optimizer updates.

Supervisor review found that the structural verifier gate was operationalized incorrectly: the saved evidence uses
`verifier_mode = container_initial_state_without_model_action` and treats a candidate as verifier-valid when the final-state tests already pass on the pristine, unsolved container.

For a terminal task whose final verifier checks whether the requested work has been completed, **the final verifier is normally expected to fail before the task is solved**. Therefore `final verifier pass on pristine state` is not evidence of validity; it can instead indicate a trivial/already-solved/leaky task.

This is an engineering clarification of the preregistered `verifier integrity / reference consistency` gate, made before any Formal-v2 model reward screening, blind identity freeze, optimizer update, or evaluation. It does **not** change the 36 candidate definitions, generation salt, task ordering, arms, seeds, success thresholds, or any outcome-dependent scientific choice.

Preserve `docs/47_FORMAL_V2_MATERIALIZATION_AMENDMENT.md` as the append-only record of the blocked attempt. Do not rewrite history.

---

## Goal

Re-evaluate the **same exact 36 frozen candidates** with the correct verifier-integrity lifecycle. If at least 14 candidates pass the corrected structural gate, immediately freeze 12 primary + 2 alternate blind identities **before any model reward rollout**, then resume the remaining preregistered materialization phases. If fewer than 14 pass, stop with a genuine data-gate failure; do not generate an adaptive second batch.

---

## Hard prohibitions

Until the corrected 12+2 blind identity freeze is committed:
- NO base-model reward rollout;
- NO training-candidate qualification;
- NO blind reward/evaluation;
- NO teacher or critic execution;
- NO optimizer update;
- NO guideline generation;
- NO new candidate generation;
- NO task-specific content repair to make a candidate pass.

Throughout this task:
- do not alter Task16/Formal-v1/fourway scientific assets;
- do not switch to rLLM;
- do not delete scientific assets;
- do not touch other users' processes/files.

---

## Phase A — Preflight and identity lock

1. Pull `origin/main` and verify it contains both:
   - preregistration `9be792471075425e4ca64618e8b661465c08754b`
   - blocked materialization `e7d34a10b315aca651da9850dc4ed49efd7f92d7`
2. Read:
   - `docs/46_FORMAL_V2_PREREGISTRATION.md`
   - `docs/47_FORMAL_V2_MATERIALIZATION_AMENDMENT.md`
   - `docs/evidence/formal_v2/formal_v2_candidate_definition_manifest.json`
   - `docs/evidence/formal_v2/formal_v2_structural_verifier_results.json`
3. Verify the exact 36 task identities and task-definition hashes are unchanged from the blocked attempt.
4. Record fresh `df -B1 /mnt/data`.
5. Do not regenerate or replace any candidate.

If candidate identity/hash drift is detected: **STOP / BLOCKED_IDENTITY_DRIFT**.

---

## Phase B — Correct verifier-integrity contract

For every candidate whose SIF was successfully built in the frozen 36-candidate pool, evaluate structural validity in a fresh disposable task instance using this lifecycle.

### B1. Initial-state integrity

Run the task's initial-state verifier/checks on the pristine container.

Expected:
- initial-state/setup invariants required by the task are satisfied;
- required input files/directories/permissions/runtime prerequisites exist as specified.

If initial-state integrity fails for task-specific reasons, classify:
`INITIAL_STATE_INVALID`.

### B2. Unsolved final-state check

Run the final verifier on the same pristine container **before applying any solution**.

Expected for a nontrivial task:
- final success condition is NOT already satisfied.

If final verifier already passes on pristine state, classify:
`FINAL_VERIFIER_LEAKAGE_OR_ALREADY_SOLVED`.

Do **not** count such a task as verifier-valid merely because both initial/final pytest commands returned success.

### B3. Official reference-solution execution

In a fresh disposable instance of the same frozen task artifact, execute the **official frozen reference solution** exactly as stored for that candidate.

Rules:
- no model is involved;
- no student rollout is involved;
- no reward screening is involved;
- do not edit the reference solution;
- do not hand-fix the task after seeing failure;
- record command/script identity and SHA256.

If the official reference cannot execute because the candidate itself is malformed, classify:
`REFERENCE_EXECUTION_INVALID`.

### B4. Solved final-state check

After successful official reference execution, run the frozen final verifier.

Expected:
- final verifier passes.

If it fails, classify:
`REFERENCE_VERIFIER_MISMATCH`.

### B5. Correct definition of verifier-valid

A candidate is `VERIFIER_VALID` iff all are true:
1. SIF/build artifact is valid;
2. initial-state integrity passes;
3. final verifier does **not** already pass on pristine unsolved state;
4. frozen official reference solution executes successfully;
5. final verifier passes after the official reference solution;
6. no task-specific repair or model-derived information was used.

This corrected contract is the authoritative structural gate for this continuation.

---

## Phase C — Handling the 10 build failures

Do not modify candidate content or generate replacements.

For each of the 10 prior build failures, classify the cause as one of:
- `CANDIDATE_DEFINITION_INVALID`
- `UNRESOLVED_EXTERNAL_DEPENDENCY`
- `TASK_SPECIFIC_RUNTIME_INCOMPATIBILITY`
- `GLOBAL_HARNESS_FAILURE`

A retry is allowed **only** if there is clear evidence of a single global harness/infrastructure defect independent of task content, and the correction can be applied uniformly to all affected candidates without changing task semantics.

If such a global correction is necessary:
- document it append-only before rerun;
- apply the same correction deterministically to every affected candidate;
- preserve original artifacts/hashes;
- do not use model rewards to decide repair.

Task-specific repairs are forbidden.

The previous one-off Ubuntu-layer experiment must not become an adaptive per-task repair path.

---

## Phase D — Corrected structural evidence

Create new files; do not overwrite the old blocked evidence:

- `docs/evidence/formal_v2/formal_v2_structural_verifier_results_v2.json`
- `docs/48_FORMAL_V2_VERIFIER_GATE_CORRECTION.md`

For each of the 36 candidates record at least:
- task_id
- frozen identity/order
- prior build status
- current build status
- initial_state_integrity_pass
- pristine_final_verifier_pass
- reference_solution_sha256
- reference_execution_pass
- solved_final_verifier_pass
- corrected classification
- SIF/container hash
- verifier hashes
- no_model_reward_used = true
- no_task_specific_repair = true

Also record aggregate counts by classification.

Important: the four candidates that previously passed final checks on pristine state must be reclassified under this corrected lifecycle. Do not grandfather them as valid.

---

## Phase E — Corrected data gate

After all possible frozen candidates have been evaluated under the corrected contract:

- if `VERIFIER_VALID >= 14`: continue to Phase F;
- if `VERIFIER_VALID < 14`: **STOP / BLOCKED_BY_TRUE_DATA_GATE**.

If blocked:
- no new candidate batch;
- no reward screening;
- no blind identities;
- no training;
- commit only the correction report/evidence and return.

---

## Phase F — Blind identity freeze BEFORE reward

Only if Phase E passes.

Deterministically order corrected `VERIFIER_VALID` identities using the already preregistered rule:
1. frozen source rank;
2. identity hash.

Reserve:
- first 12 => `BLIND_PRIMARY`
- next 2 => `BLIND_ALTERNATE`

Create and commit:
`docs/evidence/formal_v2/formal_v2_blind_identity_freeze.json`

For each of 14 record:
- task_id
- deterministic order index
- primary/alternate role
- task/source hashes
- SIF/container hash
- reference hash
- verifier hash
- provenance hash

Assertions:
- `model_reward_rollouts_before_freeze = 0`
- `blind_model_reward_inspected = false`
- `blind_guideline_created = false`

**Commit/push this blind identity freeze before starting any Phase-G model reward qualification.**

If the commit/push fails: STOP. Do not screen rewards.

---

## Phase G — Resume preregistered training qualification

Only after Phase-F blind freeze is pushed.

Use remaining verifier-valid non-blind candidates only.

Frozen qualification:
- model: original Qwen3-8B
- optimizer: NONE
- teacher: NONE
- critic: NONE
- seed: 42
- 8 rollouts per candidate
- mixed criterion: 2/8 through 6/8 successes inclusive
- screen all remaining eligible candidates
- choose first 6 qualifying identities in frozen order

Forbidden:
- early stop after finding six;
- sorting by reward magnitude;
- generating replacement candidates;
- screening blind primary/alternates.

If fewer than six qualify: `BLOCKED_BY_TRAINING_DATA_GATE`.

Create:
- `docs/evidence/formal_v2/formal_v2_training_qualification.json`
- `docs/evidence/formal_v2/formal_v2_training_identity_freeze.json`

---

## Phase H — Finish remaining materialization

If six training tasks are frozen, resume the remaining requirements from the preregistration/current prior task:

1. exactly one teacher guideline per training task using only allowed non-rollout sources;
2. resolved Hindsight and Hierarchical configs;
3. machine-readable config equivalence diff;
4. exact paired 10-run schedule;
5. final analyzer implementation;
6. synthetic analyzer tests only;
7. storage accounting.

Keep all frozen scientific choices unchanged:
- arms: Hindsight / Hierarchical
- seeds: `[151,163,173,181,191]`
- 10 optimizer updates/run
- 6 training tasks
- 12+2 blind tasks
- eval seeds `[233,239,241,251]`
- primary comparison: Hierarchical - Hindsight
- 10,000 paired hierarchical bootstrap resamples, RNG seed 20260917
- interpretation thresholds from `docs/46_FORMAL_V2_PREREGISTRATION.md`

No optimizer update is authorized in this task.

---

## Phase I — Final append-only materialization record

If all gates pass, create:
- `docs/49_FORMAL_V2_MATERIALIZATION_FINAL.md`
- `docs/evidence/formal_v2/formal_v2_materialized_manifest_v2.json`

The final manifest must distinguish:
- parent protocol design commit;
- frozen preregistration commit;
- blocked materialization commit;
- verifier-correction commit;
- blind-identity-freeze commit;
- final materialization commit.

It must include hashes for:
- exclusion manifest
- frozen candidate manifest
- corrected verifier results
- blind freeze
- training qualification
- training identities
- teacher guidelines
- resolved configs
- config diff
- run schedule
- analyzer source/tests

And assertions:
- blind reward inspected before freeze = false
- training started = false
- optimizer updates = 0
- blind evaluation started = false

---

## Storage gate

Current reference after the blocked attempt:
`539,033,202,688` bytes free.

Emergency low-disk floor remains:
`60,000,000,000` bytes.

Before declaring ready, recompute actual free space and projected Formal-v2 execution peak. Do not rely on future historical-checkpoint cleanup.

---

## Final statuses

Return exactly one:

### `READY_FOR_FORMAL_V2_EXECUTION`
Only if:
- corrected verifier-valid count >= 14;
- 12+2 blind freeze committed before any reward rollout;
- 6 training tasks selected by frozen qualification;
- guidelines sealed;
- config equivalence PASS;
- analyzer tests PASS;
- storage gate PASS;
- optimizer updates = 0.

### `BLOCKED_BY_TRUE_DATA_GATE`
Corrected verifier-valid count < 14.

### `BLOCKED_BY_TRAINING_DATA_GATE`
Blind freeze succeeded, but fewer than 6 non-blind tasks satisfy frozen 2/8..6/8 qualification.

### `BLOCKED_ENGINEERING_GATE`
Identity drift, global runtime defect, config mismatch, analyzer failure, storage failure, or other non-scientific execution blocker.

---

## Completion format

```text
Formal v2 verifier correction/materialization complete.

Commit: <sha>
Overall: READY_FOR_FORMAL_V2_EXECUTION / BLOCKED_BY_TRUE_DATA_GATE / BLOCKED_BY_TRAINING_DATA_GATE / BLOCKED_ENGINEERING_GATE
Frozen candidates reused: 36/36
Build pass: ...
Corrected verifier-valid: .../36
Pristine-final leakage/already-solved: ...
Initial-state invalid: ...
Reference/verifier mismatch: ...
Blind primary frozen: .../12
Blind alternates frozen: .../2
Model reward rollouts before blind freeze: 0
Training candidates screened: ...
Training tasks frozen: .../6
Teacher guidelines: .../6
Config equivalence: PASS/FAIL/NOT_RUN
Analyzer tests: PASS/FAIL/NOT_RUN
Optimizer updates: 0
Blind evaluation trajectories: 0
Free space: ...
Report: docs/48_FORMAL_V2_VERIFIER_GATE_CORRECTION.md (and docs/49... if fully materialized)
```

## Supervisor note

Do **not** start Formal-v2 run 1/10 automatically even if all materialization gates pass. Wait for explicit Supervisor authorization after review.
