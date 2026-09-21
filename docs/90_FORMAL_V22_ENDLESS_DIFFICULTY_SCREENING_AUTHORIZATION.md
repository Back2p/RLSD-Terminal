# Formal v2.2 Endless Difficulty Screening Authorization

Date: 2026-09-21

## 1. Supervisor review result

Reviewed Boundary A commit:

`13eb0235300abe0e585fdd95314aa41435b6e563`

Boundary A status:

`BOUNDARY_A_FROZEN_AWAITING_SUPERVISOR`

Supervisor audit result:

> **PASS — authorize the frozen 768-key Qwen3-8B difficulty screening only.**

Verified from committed evidence:

- 120/120 runtime-qualified tasks;
- ordered indices 1..128 reconciled;
- leakage gate = `PASS_ZERO_OVERLAP`;
- split = 16 blind primary / 8 blind alternates / 96 training-screen;
- 768 unique screening keys;
- seed range 42000..42767;
- runner integrity checks all PASS;
- 24 model-free tests PASS;
- screening runner SHA256:
  `7ea0d6cf325d5ae3e3c1d74bca6770481022efb29226cdc70b4f58c966426b68`;
- execution manifest SHA256:
  `0dabbc0a9ad86ec5c4471a1258510caca685fff45b84d1115188c8c812b39180`;
- blind-task screening count = 0;
- all scientific training/critic/teacher/evaluation counters = 0;
- resource preflight PASS;
- intended topology = 2 inference engines × TP=4 on 8×4090.

This authorization does NOT authorize optimizer training, critic calls, teacher
forwards, privileged-guideline use, blind evaluation, or any formal method
comparison.

---

## 2. Frozen screening population

Screen exactly the 96 tasks in:

`docs/evidence/formal_v22/endless_v22_difficulty_execution_manifest.json`

Only entries with role:

`training_screen`

are eligible.

Never send target-model requests for:

- blind primary tasks;
- blind alternate tasks;
- historical pilot tasks;
- DEV/canary tasks;
- excluded tasks.

No task may be added, removed, replaced, reordered, or selected adaptively.

---

## 3. Frozen model/scaffold

Use exactly the Boundary A manifest:

- model: Qwen3-8B;
- thinking mode: native Thinking ON;
- generation budget: G=4096;
- effective context limit: 40960;
- max_input_length: 36608;
- horizon: 4 turns;
- stop strings:
  - `</command>`
  - `</action>`
- include stop strings in output;
- parser unchanged;
- temperature: 0.7;
- top_p: 0.95;
- min_p: 0;
- top_k: -1.

Do not run G=8192.

Do not switch to Thinking OFF.

Do not modify prompts, chat template, parser, stops, horizon, sampling, or task
instructions after execution begins.

---

## 4. Canonical rollout contract

Execute all 768 frozen canonical keys:

`96 tasks × 8 slots = 768 outcomes`

Seed formula remains:

`seed = 42000 + (screen_rank - 1) * 8 + (slot - 1)`

No early stopping at the task level.

No adaptive replacement.

No reward-conditioned retry.

Parser-invalid trajectories are valid observations and remain in the dataset.

A task must receive all 8 canonical slots unless execution stops because of an
integrity/infrastructure blocker defined below.

---

## 5. Request and evidence integrity

For every canonical key, maintain separate states:

1. `NOT_STARTED`
2. `MODEL_REQUEST_STARTED`
3. `MODEL_OUTPUT_SEALED`
4. `ENV_EXECUTION_STARTED`
5. `CANONICAL_OUTCOME_FINALIZED`

Before any environment action, persist and fsync:

- canonical key;
- task ID;
- screen rank;
- slot;
- seed;
- raw model output;
- exact generated token IDs/count;
- finish reason;
- request/engine metadata;
- model/tokenizer/chat-template/config hashes.

### Before model output is sealed

If an inference engine/request fails before a usable model output exists:

- the same canonical key may be retried;
- seed and all generation configuration must remain identical;
- record the aborted request separately;
- do not advance to a different key as a substitute.

### After model output is sealed

Once raw model output is sealed:

> **No new model generation is allowed for that canonical key.**

If a later environment/verifier/lifecycle problem occurs:

- preserve the exact sealed model output;
- recover/replay only the environment/verifier stage if exact same-trajectory
  recovery is possible;
- otherwise STOP with `BLOCKED_ENDLESS_SCREENING_INTEGRITY`.

Never obtain a second model sample to replace a sealed sample.

---

## 6. Known external verifier dependency recovery during screening

The materialization recovery policy does not itself authorize model resampling.

For a sealed screening trajectory, if the final verifier alone encounters the
known external dependency transport timeout and all of the following hold:

- student trajectory is already sealed;
- task/source/SIF/verifier/runtime identity is unchanged;
- live episode state or an exact deterministic state replay is available;
- no student command is changed or regenerated;

then exactly **one verifier-only bounded recovery** is allowed.

Record:

- original verifier timeout;
- unchanged identity hashes;
- recovery attempt count = 1;
- recovery command/result.

If recovery succeeds:
- finalize the original canonical trajectory.

If recovery fails:
- STOP for Supervisor review.

Do not patch task/verifier/dependencies and do not request a new Qwen sample.

---

## 7. Resource execution policy

Use the pre-frozen topology when operationally valid:

- 8 × RTX 4090;
- 2 inference engines;
- TP=4 per engine.

Do not reduce to 4 GPUs merely to save resources.

A topology change that could alter model-generation semantics requires STOP and
Supervisor review.

All mutable writes stay under:

`/mnt/data/ywj`

Free-space gate:

- emergency floor = 60 GiB;
- before launch and periodically during screening, check free space;
- if projected completion would cross the floor, STOP with
  `BLOCKED_ENDLESS_STORAGE`.

No sudo/global configuration changes and no interference with other users.

---

## 8. Difficulty labels — compute only after all 768 canonical outcomes

After all 768 outcomes are finalized, compute success count per task:

- 0/8 = no observed positive reward / currently too hard;
- 1–6/8 = RL-friendly qualifier;
- 7–8/8 = near-ceiling / low-failure-variance.

Do not use partial results to:

- stop early;
- reorder tasks;
- alter generation configuration;
- change screening budget;
- expand the candidate window.

Primary gate:

> at least 16 tasks must be in 1–6/8.

If >=16:
- select the first 16 qualifiers by frozen screen rank;
- status:
  `ENDLESS_TRAIN_POOL_READY_FOR_SUPERVISOR`.

If <16:
- status:
  `BLOCKED_ENDLESS_TRAIN_POOL`.

Do not extend the window, relax thresholds, or reintroduce historical tasks.

---

## 9. Required screening evidence

Create/update:

- `docs/evidence/formal_v22/endless_v22_difficulty_rollouts.jsonl`
- `docs/evidence/formal_v22/endless_v22_difficulty_summary.json`
- `docs/evidence/formal_v22/endless_v22_training_pool.json`
  - only if the >=16 qualifier gate passes
- `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_RESULT.md`

The result report must include:

- 768/768 completion accounting;
- requests started vs canonical outcomes finalized;
- aborted pre-output infra requests;
- verifier-only recovery counts;
- parser-valid/invalid statistics;
- finish-reason and near-cap statistics;
- reward distribution 0/8..8/8;
- number of 1–6/8 qualifiers;
- selected first 16 qualifiers if gate passes;
- blind model calls = 0;
- storage/GPU/runtime incident summary.

---

## 10. Counters that must remain zero

Throughout this authorization:

- optimizer updates = 0;
- RL training trajectories = 0;
- Hindsight critic calls = 0;
- RLSD teacher forwards = 0;
- privileged guideline uses = 0;
- blind primary model calls = 0;
- blind alternate model calls = 0;
- formal evaluation trajectories = 0.

Only training-screen Qwen difficulty-screening requests are authorized.

---

## 11. Completion and mandatory STOP

After the 768-key screen and result aggregation:

1. commit/push all evidence;
2. report the final status;
3. STOP.

Do NOT automatically start:

- one-step optimizer preflight;
- Hindsight training;
- Hierarchical training;
- critic inference;
- teacher scoring;
- blind evaluation.

Allowed final statuses:

- `ENDLESS_TRAIN_POOL_READY_FOR_SUPERVISOR`
- `BLOCKED_ENDLESS_TRAIN_POOL`
- `BLOCKED_ENDLESS_SCREENING_INFRA`
- `BLOCKED_ENDLESS_SCREENING_INTEGRITY`
- `BLOCKED_ENDLESS_STORAGE`
