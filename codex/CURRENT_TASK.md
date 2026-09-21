# CURRENT TASK — Formal v2.2 Screening Runner Compatibility Gate + 768-Key Screen

> Supervisor screening authorization:
> `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_AUTHORIZATION.md`
>
> Training-pool amendment:
> `docs/91_FORMAL_V22_ENDLESS_TRAINING_POOL_SELECTION_AMENDMENT.md`
>
> Engineering compatibility amendment:
> `docs/92_FORMAL_V22_SCREENING_RUNNER_MANIFEST_COMPATIBILITY_AMENDMENT.md`
>
> Compatibility-amendment commit:
> `57e86df49ef6ae359f9e4594efb56c3f7e1b6b85`
>
> Reviewed Boundary A commit:
> `13eb0235300abe0e585fdd95314aa41435b6e563`
>
> Current authorization:
> 1. first patch/test/commit the screening-runner compatibility layer while
>    Qwen counters remain zero;
> 2. after that engineering commit passes all gates, automatically continue the
>    already-authorized frozen 768-key Qwen screen.
>
> Do NOT ask for another Supervisor round-trip after a successful compatibility
> commit.
>
> Do NOT modify the frozen Boundary A manifest.

## Immediate blocker

The frozen execution manifest actually uses:

- `status = BOUNDARY_A_FROZEN_MODEL_FREE_768_KEYS`
- `screening_tasks`
- `task["sif"]["path"]`

while the current runner expects:

- `FORMAL_V22_SCREENING_WINDOW_FROZEN`
- `training_screen_tasks`
- `task["sif"]["server_path"]`

Direct execution would fail before inference.

This is an engineering schema/interface mismatch, not a scientific protocol
change.

## Phase E — mandatory model-free engineering compatibility gate

Read and execute exactly:

`docs/92_FORMAL_V22_SCREENING_RUNNER_MANIFEST_COMPATIBILITY_AMENDMENT.md`

Patch only the runner/tests/evidence required to consume the exact frozen
Boundary A manifest.

### Required behavior

Implement a strict runner-ingress normalization/validation layer for the exact
Boundary A manifest:

- schema version must match the frozen execution-manifest schema;
- status must be `BOUNDARY_A_FROZEN_MODEL_FREE_768_KEYS`;
- tasks come from `screening_tasks`;
- SIF server path comes from `sif.path`.

Do NOT rewrite or regenerate the frozen manifest.

Cross-validate `screening_tasks` against all 768 `rollout_keys`, including:

- task identity;
- screen rank;
- ordered index;
- qualified rank;
- task-tree hash;
- SIF path/bytes/hash;
- slot;
- exact seed formula.

Any mismatch must fail before model startup.

### Required evidence

Create:

`docs/evidence/formal_v22/endless_v22_screening_runner_compatibility_amendment.json`

Record:

- frozen manifest SHA256;
- original runner SHA256
  `7ea0d6cf325d5ae3e3c1d74bca6770481022efb29226cdc70b4f58c966426b68`;
- patched runner SHA256;
- changed files;
- tests/results;
- `scientific_protocol_changed = false`;
- `frozen_manifest_changed = false`;
- all scientific/model counters still zero.

Run the newly added compatibility tests plus existing relevant Formal v2.2
regression tests.

### Engineering commit boundary

Before FIRST Qwen request:

- compatibility patch committed and pushed;
- compatibility evidence committed and pushed;
- all model-free tests PASS;
- frozen manifest remains byte-for-byte unchanged;
- Qwen/screening outcomes remain zero.

If this gate fails: STOP.

If this gate passes: continue automatically to Phase S below.

## Phase S — execute the already-authorized screen

After the compatibility commit is pushed, execute the exact frozen screening
defined by docs 90 + 91:

- 96 frozen training-screen tasks;
- 8 slots each;
- 768 canonical outcomes;
- seeds 42000..42767;
- Qwen3-8B;
- Thinking ON;
- G=4096;
- max_input_length=36608;
- horizon=4;
- sampling/parser/stops unchanged.

All 96 tasks must be fully screened.

After all 768 outcomes:

- 0/8 = currently too hard;
- 1–6/8 = eligible training-pool task;
- 7–8/8 = near ceiling.

The eligible pool is ALL 1–6/8 tasks.

Do NOT truncate to 16 or choose final training task count.

## Critical integrity rules

Before environment execution, seal/fsync raw model output and exact token
metadata.

Before output is sealed:
- identical-key retry is allowed only for pure pre-output inference
  infrastructure failure with identical seed/config and separately logged
  aborted request.

After output is sealed:
- NEVER generate another model sample for that canonical key;
- only exact same-trajectory environment/verifier recovery is permitted;
- otherwise STOP.

Parser-invalid trajectories are canonical outcomes and are not resampled.

## Must remain zero throughout screening

- optimizer updates
- RL training trajectories
- Hindsight critic calls
- RLSD teacher forwards
- privileged guideline uses
- blind-primary model calls
- blind-alternate model calls
- formal evaluation trajectories

## Final deliverables

Update/create:

- `docs/evidence/formal_v22/endless_v22_difficulty_rollouts.jsonl`
- `docs/evidence/formal_v22/endless_v22_difficulty_summary.json`
- `docs/evidence/formal_v22/endless_v22_training_pool.json`
- `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_RESULT.md`

Final successful status:

`ENDLESS_TRAIN_POOL_CHARACTERIZED_AWAITING_SUPERVISOR`

Commit/push and STOP.

Do not start training automatically.
