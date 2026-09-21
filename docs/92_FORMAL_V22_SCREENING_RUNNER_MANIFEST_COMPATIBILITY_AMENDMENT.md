# Formal v2.2 Endless Screening Runner / Frozen Manifest Compatibility Amendment

Date: 2026-09-21

## 1. Reason for this amendment

The Boundary A assets are scientifically frozen and MUST NOT be rewritten.

Before the first Qwen screening request, an engineering compatibility mismatch
was discovered:

- frozen execution manifest schema/status:
  - top-level task field: `screening_tasks`
  - status: `BOUNDARY_A_FROZEN_MODEL_FREE_768_KEYS`
  - task SIF path field: `sif.path`
- current screening runner expects:
  - `training_screen_tasks`
  - `FORMAL_V22_SCREENING_WINDOW_FROZEN`
  - `sif.server_path`

Therefore the current runner would fail before model inference.

This is an **engineering interface mismatch only**. It does not authorize any
change to task identities, task order, rollout keys, seeds, difficulty rule,
model configuration, blind split, or frozen Boundary A evidence.

Boundary A commit:

`13eb0235300abe0e585fdd95314aa41435b6e563`

Frozen execution-manifest evidence SHA256:

`0dabbc0a9ad86ec5c4471a1258510caca685fff45b84d1115188c8c812b39180`

Original Boundary A screening-runner SHA256:

`7ea0d6cf325d5ae3e3c1d74bca6770481022efb29226cdc70b4f58c966426b68`

---

## 2. Scientific invariants

The following are immutable:

- 96 training-screen task identities;
- screen ranks 1..96;
- qualified ranks / ordered indices;
- task tree hashes;
- SIF hashes and byte sizes;
- 768 canonical rollout keys;
- seeds 42000..42767;
- Qwen3-8B;
- Thinking ON;
- G=4096;
- max_input_length=36608;
- horizon=4;
- sampling parameters;
- parser and stop strings;
- no early stopping;
- no reward-conditioned resampling;
- blind primary / alternate identities remain unseen;
- full-pool rule from
  `docs/91_FORMAL_V22_ENDLESS_TRAINING_POOL_SELECTION_AMENDMENT.md`.

The frozen manifest itself MUST remain byte-for-byte unchanged.

Do not generate a replacement manifest and do not use
`endless_v22_formal_split.json` as a substitute execution source.

---

## 3. Authorized runner change

Patch only the screening runner and model-free tests/evidence needed to consume
the already-frozen Boundary A manifest.

The runner MUST accept the exact Boundary A execution-manifest contract:

- `schema_version == formal_v22_endless_difficulty_execution_manifest_v1`;
- `status == BOUNDARY_A_FROZEN_MODEL_FREE_768_KEYS`;
- task list from `screening_tasks`;
- SIF path from `task["sif"]["path"]`.

Prefer one strict normalization/validation function at runner ingress. Internal
runner code may then consume a normalized task structure, but that
normalization MUST NOT write a new scientific manifest or change any value.

Do not “fix” the frozen JSON.

---

## 4. Mandatory cross-validation against rollout_keys

The runner must not merely rename fields.

Before model-engine startup, mechanically verify the frozen manifest:

1. exactly 96 `screening_tasks`;
2. every task has `boundary_role == training_screen`;
3. every task has `target_model_screening_allowed == true`;
4. screen ranks are exactly 1..96 with no duplicates;
5. exactly 768 `rollout_keys`;
6. canonical keys are unique and equal to the Cartesian set:
   `screen_rank 1..96 × slot 1..8`;
7. effective seed for every key equals:
   `42000 + (screen_rank - 1) * 8 + (slot - 1)`;
8. for each rollout key, the following must equal the corresponding
   `screening_tasks` entry:
   - task_id;
   - ordered_index;
   - qualified_rank;
   - task_tree_sha256;
   - SIF SHA256;
   - SIF bytes;
   - SIF server path;
9. no blind-primary or blind-alternate task may appear;
10. task SIF on disk must match frozen byte size and SHA256 before that task is
    screened.

Any mismatch is a hard fail before inference.

---

## 5. Frozen-manifest immutability gate

Before and after the engineering patch tests, record the SHA256 of:

`docs/evidence/formal_v22/endless_v22_difficulty_execution_manifest.json`

It must match the Boundary A frozen value/evidence.

If it differs, STOP with:

`BLOCKED_ENDLESS_SCREENING_INTEGRITY`

Do not repair or regenerate the manifest automatically.

---

## 6. Runner-hash supersession semantics

Because the runner source is being patched, its old Boundary A source hash will
necessarily no longer match the executable runner.

This is allowed only as an append-only engineering amendment.

Create:

`docs/evidence/formal_v22/endless_v22_screening_runner_compatibility_amendment.json`

It must record at minimum:

- Boundary A commit;
- frozen manifest SHA256;
- original runner SHA256;
- patched runner SHA256;
- exact files changed;
- reason = `BOUNDARY_A_MANIFEST_RUNNER_SCHEMA_COMPATIBILITY`;
- scientific protocol changed = false;
- frozen manifest changed = false;
- Qwen requests before patch commit = 0;
- target-model outcomes before patch commit = 0;
- test command(s) and results.

The patched runner hash becomes the authorized execution runner for this
screening only. Do not rewrite the old hash inside the Boundary A manifest.

---

## 7. Required model-free tests

Before any Qwen request, add/run tests that prove at least:

- exact frozen manifest is accepted;
- old incorrect field assumptions are no longer required;
- 96 task identities are unchanged;
- 768 canonical keys are unchanged;
- seed range remains 42000..42767;
- `screening_tasks` and `rollout_keys` identity cross-check passes;
- SIF `path` is used without changing SIF identity;
- duplicate/missing key fails closed;
- altered seed fails closed;
- altered task identity/hash/SIF hash fails closed;
- blind-role entry fails closed;
- unsupported manifest status/schema fails closed;
- resume behavior remains append-only;
- raw model output sealing / no-resample integrity behavior remains unchanged.

Run the existing relevant Formal v2.2 tests as regression tests as well.

All tests must pass before model-engine startup.

---

## 8. Mandatory engineering commit boundary

The compatibility patch, tests, and compatibility evidence MUST be committed
and pushed **before the first Qwen request**.

Scientific counters at that commit must still be:

- qwen_screening_requests = 0;
- target_model_screening_rollouts = 0;
- optimizer_updates = 0;
- RL training trajectories = 0;
- critic_calls = 0;
- teacher_forwards = 0;
- blind model calls = 0;
- formal evaluation trajectories = 0.

If the compatibility gates pass and the patch commit is pushed, no additional
Supervisor round-trip is required: the existing authorization in
`docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_AUTHORIZATION.md`, as
amended by `docs/91_FORMAL_V22_ENDLESS_TRAINING_POOL_SELECTION_AMENDMENT.md`,
automatically resumes.

Then execute the same frozen 768-key screen.

---

## 9. No other changes authorized

Forbidden in this amendment:

- changing the frozen execution manifest;
- replacing it with formal_split;
- changing task membership/order;
- changing seeds;
- changing model/scaffold;
- changing parser/stops;
- changing runtime qualification evidence;
- changing eligibility definition `1–6/8`;
- deciding final training task count;
- starting training/critic/teacher/formal evaluation.

This amendment exists only to make the runner consume the scientific asset that
was already frozen.
