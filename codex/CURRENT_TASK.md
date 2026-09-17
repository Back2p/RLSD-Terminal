# CURRENT TASK — Formal v2 Materialization Amendment

> Canonical Supervisor instruction for Codex. Read this file after `git pull origin main` and execute exactly as written. Do not broaden scope.

## Context

Parent protocol design commit:
`6b8a4c1f2f32afb3f402d10c8dff1d996719150f`

Frozen preregistration commit:
`9be792471075425e4ca64618e8b661465c08754b`

Current protocol status:
`FROZEN_PROTOCOL — TASK_IDENTITIES_PENDING_MATERIALIZATION`

Formal v2 primary question:

> After hindsight turn-level credit is already available, does RLSD privileged-teacher token refinement add stable incremental blind-task success-rate benefit?

Primary comparison:
`Hierarchical - Hindsight`

Frozen high-level protocol:
- Arms: Hindsight / Hierarchical
- Paired training seeds: `[151, 163, 173, 181, 191]`
- Fresh training tasks: 6
- Blind primary tasks: 12
- Blind alternates: 2
- Optimizer updates: 10/run
- Training rollouts/task/update: 4
- Evaluation seeds: `[233,239,241,251]`
- Final blind evaluation trajectories: 480
- Framework: SkyRL
- Fresh GRPO: NO
- rLLM in Formal v2: NO

Current `/mnt/data` free-space reference:
`540,981,354,496` bytes

Emergency low-disk threshold:
`60,000,000,000` bytes

This task is **materialization only**. Formal-v2 training is still NOT authorized.

---

## Goal

Before any optimizer update, materialize and freeze:

1. historical-task exclusion manifest;
2. exactly 36 candidate definitions;
3. 12 primary + 2 alternate blind identities before any model reward screening;
4. frozen qualification of the remaining training candidates;
5. 6 training-task identities;
6. 6 teacher-only guidelines;
7. resolved Hindsight / Hierarchical configs and equivalence diff;
8. exact run schedule;
9. final analyzer implementation + synthetic tests;
10. append-only materialization amendment + machine-readable manifest;
11. storage accounting.

Allowed:
- task generation/build;
- structural/verifier validation;
- after blind identities are committed and frozen, preregistered reward qualification on non-blind training candidates only.

Forbidden:
- Formal-v2 training;
- any optimizer update;
- blind reward rollout;
- blind model prompt debugging;
- blind guideline generation;
- blind difficulty/learnability screening;
- blind final evaluation;
- outcome-driven protocol changes;
- switching to rLLM;
- deleting Task16/Formal-v1/fourway scientific assets.

---

## Phase 0 — Preflight

1. `git pull origin main`.
2. Verify `origin/main` contains frozen preregistration commit `9be792471075425e4ca64618e8b661465c08754b`.
3. Read:
   - `docs/46_FORMAL_V2_PREREGISTRATION.md`
   - `docs/evidence/formal_v2/formal_v2_frozen_manifest.json`
4. Do not change frozen scientific choices.
5. Record `df -B1 /mnt/data` before materialization.
6. Explicitly distinguish in all new evidence:
   - `parent_protocol_design_commit = 6b8a4c1f2f32afb3f402d10c8dff1d996719150f`
   - `frozen_preregistration_commit = 9be792471075425e4ca64618e8b661465c08754b`

Do not rewrite historical files merely to replace the parent commit field; the amendment should clarify both identities.

---

## Phase 1 — Historical task exclusion manifest

Build a complete exclusion manifest from prior experiment evidence for:
- Formal-v1 / Task11
- Task13
- Task14
- Task15
- Task16

Include, where available:
- training tasks
- heldout/blind tasks
- alternates
- screening tasks
- engineering-smoke tasks

Output:
`docs/evidence/formal_v2/formal_v2_task_exclusion_manifest.json`

Each entry should record as much as available:
- task_id
- source identity
- task JSON SHA256
- container/SIF SHA256
- reference SHA256
- verifier SHA256
- origin experiment

Collision checks must use identity/artifact/source hashes where available, not only directory names.

If the exclusion boundary cannot be established reliably: **STOP / BLOCKED**.

---

## Phase 2 — Exactly 36 candidate definitions

Use exactly the preregistered recipe:

- dataset: `obiwan96/endless-terminals`
- dataset revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- generation salt: `formal-v2-hierarchical-v1`
- candidate definition count: `36`

Keep dataset revision distinct from runtime Endless code commit `99f4c74b75faacf21e53d3dc01df170902e924cb`.

Do not:
- generate extra adaptive batches;
- change salt;
- change generation prompt/temperature/source-rank logic after generation begins;
- select candidates based on reward.

Create an immutable candidate-definition manifest for all 36 with:
- source rank
- source record identity
- generated task identity
- task definition hash
- generation recipe hash

---

## Phase 3 — Structural build / verifier validation

For all 36 candidates, structural operations are allowed:
- build
- SIF/container integrity check
- task structural validation
- verifier integrity check
- reference/verifier consistency check

Model reward rollouts are forbidden in this phase.

Classify each candidate only as one of:
- VALID
- STRUCTURAL_INVALID
- BUILD_FAILED
- VERIFIER_INVALID

Do not use apparent difficulty as an invalidity reason.

Record:
- task JSON hash
- container definition hash
- built SIF hash
- reference hash
- initial/final verifier hash
- provenance hash

---

## Phase 4 — Blind identity reservation (critical gate)

**Before any model reward screening**, deterministically order verifier-valid identities by:
1. frozen source rank;
2. identity hash.

Reserve:
- first 12 => `BLIND_PRIMARY`
- next 2 => `BLIND_ALTERNATE`

Immediately create and commit:
`docs/evidence/formal_v2/formal_v2_blind_identity_freeze.json`

For all 14 record:
- task_id
- deterministic order index
- primary/alternate role
- source/task hashes
- container/SIF hash
- reference hash
- verifier hash
- provenance hash

Assertions must include:
- `reward_rollouts_before_freeze = 0`
- `blind_model_reward_inspected = false`
- `blind_guideline_created = false`

If fewer than 14 verifier-valid candidates exist: **STOP / DATA_GATE_FAILED**.

Alternate replacement is allowed only for preregistered structural/build/verifier-integrity failure and strictly in frozen order. Difficulty/reward/task length/learnability are forbidden replacement reasons.

---

## Phase 5 — Training candidate qualification

Only after Phase 4 blind identities are committed/frozen may the remaining candidates receive model reward qualification.

Frozen qualification:
- model: original Qwen3-8B
- optimizer: NONE
- teacher: NONE
- critic: NONE
- seed: `42`
- rollouts per candidate: `8`
- qualifying mixed-success range: `2/8` through `6/8`, inclusive
- selection: first six qualifying candidates in frozen identity order

Requirements:
- screen **all remaining candidates**; do not stop after finding six;
- do not sort qualifying candidates by reward magnitude;
- if fewer than six qualify, **STOP / FORMAL_V2_DATA_GATE_FAILED**;
- do not generate a second adaptive candidate batch.

Outputs:
- `docs/evidence/formal_v2/formal_v2_training_qualification.json`
- `docs/evidence/formal_v2/formal_v2_training_identity_freeze.json`

Training identity freeze must include:
- exact 6 task IDs and order
- all relevant hashes
- success count out of 8
- qualification model identity
- seed
- explicit no-optimizer/no-teacher/no-critic assertion

---

## Phase 6 — Teacher guidelines

Create exactly one guideline for each of the 6 frozen training tasks.

Allowed sources only:
- task prompt
- structured task definition
- official reference solution/reference identity
- verifier specification
- task metadata

Forbidden guideline inputs:
- qualification trajectories
- qualification commands
- reward outcomes as content
- student failed traces
- successful student trajectories
- critic outputs

Keep guideline generation isolated from qualification artifacts.

Output:
`docs/evidence/formal_v2/formal_v2_teacher_guidelines.json`

Per task record:
- task_id
- guideline text
- guideline SHA256
- allowed-source hashes
- generator/code revision
- assertion that no rollout-derived input was used

Blind 14 tasks must receive **NO guideline**.

---

## Phase 7 — Resolved configs and equivalence gate

Materialize complete resolved configs for:
- Hindsight
- Hierarchical

They must be identical except for the RLSD teacher/token-refinement mechanism required by the scientific arm definition.

Freeze/hash:
- model/init
- SkyRL/runtime
- optimizer
- FSDP
- vLLM
- Hindsight critic
- task schedule
- 10 updates
- generation settings
- checkpoint/storage policy

Produce:
- canonical resolved Hindsight config
- canonical resolved Hierarchical config
- SHA256 for both
- machine-readable config diff

Expected scientific arm difference only:
- Hindsight: no teacher/token refinement
- Hierarchical: RLSD teacher/token refinement enabled

Any other arm-specific scientific difference => **BLOCKED**.

---

## Phase 8 — Exact run schedule

Freeze this exact order:

- seed 151: hindsight -> hierarchical
- seed 163: hierarchical -> hindsight
- seed 173: hindsight -> hierarchical
- seed 181: hierarchical -> hindsight
- seed 191: hindsight -> hierarchical

Create:
`docs/evidence/formal_v2/formal_v2_run_schedule.json`

Each entry records:
- ordinal
- arm
- seed
- ordered training task IDs
- resolved config hash
- init model identity/path
- target optimizer updates = 10
- canonical final name = `update_10_final`

Do not change the order.

---

## Phase 9 — Analyzer materialization

Implement and commit the final analyzer **before any blind evaluation trajectory exists**.

Primary estimator:
1. for each training seed, compute equal-task mean blind success rate for Hindsight;
2. same for Hierarchical;
3. `Delta_s = SR_hierarchical,s - SR_hindsight,s`;
4. primary estimate = mean of 5 paired seed deltas.

Bootstrap:
- exactly 10,000 resamples
- RNG seed `20260917`
- paired hierarchical percentile bootstrap
- resampling order:
  1. paired training seed
  2. task
  3. paired evaluation-seed cell
- preserve Hindsight/Hierarchical pairing at every level
- 95% percentile CI

Also implement:
- per-seed delta
- per-task delta
- per-eval-seed breakdown
- exact `2^5` paired sign-flip diagnostic
- floor/ceiling/learnable secondary strata

Frozen interpretation:

`POSITIVE_INCREMENTAL_SUPPORT` iff:
- mean delta >= +5 pp
- bootstrap lower bound > 0
- at least 4/5 seed deltas nonnegative

`NEGATIVE_INCREMENTAL_SUPPORT` iff:
- bootstrap upper bound < 0
  OR
- mean delta <= -5 pp AND at least 4/5 seed deltas negative

Else:
`INCONCLUSIVE`

Do not use pooled 480 trajectories as IID headline significance evidence.

---

## Phase 10 — Analyzer synthetic tests only

No Formal-v2 blind outcomes may be used.

Synthetic tests must cover at least:
1. all equal => delta 0 => INCONCLUSIVE
2. uniformly better Hierarchical
3. uniformly worse Hierarchical
4. mixed seed signs
5. task-order permutations
6. duplicate trajectory rejection
7. wrong task identity rejection
8. missing eval seed rejection
9. wrong training seed rejection
10. wrong arm pairing rejection
11. alternate identity rule validation
12. pooled-trajectory metric cannot replace the equal-task primary estimator

All tests must PASS.
Record analyzer source SHA256.

---

## Phase 11 — Materialization amendment

Create:
- `docs/47_FORMAL_V2_MATERIALIZATION_AMENDMENT.md`
- `docs/evidence/formal_v2/formal_v2_materialized_manifest.json`

Manifest must include at least:

```json
{
  "parent_protocol_design_commit": "6b8a4c1f2f32afb3f402d10c8dff1d996719150f",
  "frozen_preregistration_commit": "9be792471075425e4ca64618e8b661465c08754b",
  "exclusion_manifest_sha256": "...",
  "candidate_count": 36,
  "candidate_recipe_sha256": "...",
  "blind_primary_task_ids": [],
  "blind_alternate_task_ids": [],
  "blind_identity_freeze_commit": "...",
  "blind_reward_inspected": false,
  "training_task_ids": [],
  "training_qualification_sha256": "...",
  "teacher_guideline_manifest_sha256": "...",
  "hindsight_config_sha256": "...",
  "hierarchical_config_sha256": "...",
  "config_equivalence_gate": "PASS",
  "run_schedule_sha256": "...",
  "analyzer_sha256": "...",
  "analyzer_tests": "PASS",
  "training_started": false,
  "blind_evaluation_started": false
}
```

---

## Phase 12 — Storage accounting

Record:
- free before materialization
- task artifacts bytes
- free after materialization
- projected Formal-v2 execution storage

Gate:

`remaining_free >= remaining_planned_peak_storage + 60GB emergency reserve`

If not satisfied: **STOP**. Do not delete scientific assets to force the gate.

---

## Phase 13 — Git freeze

Commit/push all small evidence/config/analyzer/test/amendment files.

Do not upload large SIF/model files; store only path/hash/provenance.

Suggested commit message:
`formal-v2: materialize frozen tasks configs and analyzer`

---

## Final execution gate

Return `READY_FOR_FORMAL_V2_EXECUTION` only if all are true:
- exclusion PASS
- exactly 36 candidate recipe frozen
- 12+2 blind identities frozen before reward
- blind reward inspected = false
- exactly 6 training tasks selected by frozen rule
- 6/6 teacher guidelines sealed
- config equivalence PASS
- analyzer committed + synthetic tests PASS
- storage gate PASS
- no optimizer update occurred

Otherwise return `BLOCKED` with the exact failed gate.

Completion format:

```text
Formal v2 materialization complete.

Commit: <sha>
Overall: READY_FOR_FORMAL_V2_EXECUTION / BLOCKED
Candidates materialized: 36/36
Structurally valid: ...
Blind primary frozen: 12
Blind alternates frozen: 2
Blind reward inspected before freeze: NO
Training qualification candidates: ...
Training tasks frozen: 6
Teacher guidelines sealed: 6/6
Config equivalence: PASS/FAIL
Analyzer tests: PASS/FAIL
Analyzer SHA256: ...
Free before: ...
Free after: ...
Projected execution storage: ...
Training started: NO
Blind evaluation started: NO
Report: docs/47_FORMAL_V2_MATERIALIZATION_AMENDMENT.md
```

## Supervisor note

Do not start run 1/10 automatically after materialization. Wait for explicit Supervisor authorization after the materialization evidence is reviewed.
