# Formal v2.2 Endless Fresh Pool Scale-Up and Difficulty Calibration Freeze

Date: 2026-09-20

## 1. Supervisor decision

Parent evidence:
- Fresh materialization result: `10a0aa4834cb1df5dc4dfb9a6cb00afdf2a4ea10`
- Status: `PARTIAL_READINESS_CONTINUE_ENDLESS`
- Public Endless inventory observed: 2,492 tasks
- 10/10 SIF build/materialization PASS
- 9/10 runtime-qualified
- one task-specific verifier-contract failure:
  `task_000000_0363c096`

Decision:

> Continue Endless as the primary fresh-task source for Formal v2.2.

The project-owned dependency relay and `umask 022` are accepted as the frozen runtime strategy for this line, provided official task/verifier files remain byte-identical.

The failed task is permanently excluded from the current Formal v2.2 source universe unless an upstream correction is separately reviewed. Do not patch it locally.

This stage does NOT authorize training.

---

## 2. Scientific goal

Construct a fresh Terminal RL task pool that is:

1. runtime-valid;
2. untouched by prior pilot/model outcomes;
3. sufficiently large;
4. calibrated for Qwen3-8B reward variance;
5. split so that formal blind tasks are never used for difficulty screening.

The immediate question is:

> Does the fresh public Endless distribution contain enough tasks with non-degenerate success probability to support a formal Hindsight-vs-Hierarchical credit experiment?

---

## 3. Why the old 4-rollout early-discard design is NOT used

Do not permanently classify `0/4` as impossible.

For a genuinely learnable task with moderate success probability, four failures can still occur by chance. The project has sufficient local compute, so experimental reliability takes priority over saving rollout tokens.

Therefore:

> **Difficulty qualification uses exactly 8 independent Qwen rollouts per training-screen task.**

There is no 1–2 rollout screen and no 4-rollout early discard.

---

## 4. Frozen source and exclusions

Use exactly:

- Endless upstream repo commit:
  `99f4c74b75faacf21e53d3dc01df170902e924cb`
- Hugging Face dataset:
  `obiwan96/endless-terminals`
- dataset revision:
  `26ecf78458e7f756e4d06780d5fbf3dd78e91815`

Exclude before ordering:

1. all historical 24 Endless pilot tasks;
2. all tasks previously used as DEV/canary/runtime-audit identities;
3. the 10 tasks from the fresh materialization audit;
4. `task_000000_0363c096`;
5. any identity previously exposed to target-model screening or formal evaluation.

Produce an explicit exclusion manifest with reason per task.

---

## 5. Deterministic ordering

Before any new model call, freeze a deterministic order over the remaining source universe.

Use:

`order_key = SHA256("formal-v22-endless-credit-v1\n" + dataset_revision + "\n" + task_id + "\n" + task_tree_sha256)`

Sort ascending by `order_key`, then by `task_id`.

No task name, apparent difficulty, language/runtime family, human preference, model outcome, or verifier reward may influence ordering.

Commit the ordered-universe SHA before materialization/model screening.

---

## 6. Runtime qualification target

Process the deterministic order model-free until **120 runtime-qualified fresh tasks** are obtained.

Runtime qualification must use the accepted frozen Endless contract:

- project-owned Apptainer 1.5.3;
- `umask 022`;
- project-owned dependency relay;
- official `tests/test.sh`, reference solution, and verifier unchanged;
- state persistence;
- reset isolation;
- student-phase verifier isolation;
- pristine verifier runnable with reward 0;
- official reference solution executes successfully;
- final verifier returns reward 1;
- clean teardown with zero owned instance residue.

A task failing because of a task-specific verifier/reference contract is excluded with evidence and the runner continues down the deterministic order until 120 qualified tasks are collected.

Generic infrastructure failure must STOP the task rather than silently skip candidates.

No Qwen calls during this phase.

---

## 7. Freeze formal splits BEFORE Qwen difficulty screening

After exactly 120 runtime-qualified fresh tasks are collected, assign by their frozen qualified order:

- ranks 1–16: **blind primary**;
- ranks 17–24: **blind alternates**;
- ranks 25–120: **training-screen window** (96 tasks).

The 24 blind/alternate tasks:

- receive NO Qwen difficulty screening;
- receive NO teacher/critic calls;
- receive NO training;
- remain outcome-unseen until formal evaluation protocol is separately frozen.

Commit the split manifest before the first Qwen screening request.

The 9 successful canary/runtime-audit tasks remain DEV/runtime evidence only and are not part of these 120 tasks.

---

## 8. Frozen Qwen difficulty-screen scaffold

Training-screen tasks only: 96.

Use the validated Stage 0A.1 scaffold:

- model: Qwen3-8B;
- thinking mode: **Thinking ON**;
- generation budget: `G=4096`;
- effective context limit: `40960`;
- `max_input_length = 36608`;
- horizon: 4 turns;
- stop strings: `["</command>", "</action>"]`;
- include stop string in output;
- canonical parser unchanged;
- sampling:
  - temperature 0.7
  - top_p 0.95
  - min_p 0
  - top_k -1.

Reason for Thinking ON:
- both Stage 0A.1 branches passed;
- ON was the native/default scaffold;
- ON had 43/48 fully parser-valid vs OFF 42/48;
- reward was tied 2/48 and is not used to choose the scaffold.

Do not run G=8192.

---

## 9. Difficulty screening protocol

For each of the 96 training-screen tasks:

- exactly **8 independent rollouts**;
- fresh episode per rollout;
- total canonical screening outcomes = **768**;
- no early stopping;
- no reward-conditioned retry;
- parser-invalid output is a valid model outcome, not a reason to resample.

Freeze a deterministic seed formula before the first call:

`seed = 42000 + (screen_rank - 1) * 8 + (slot - 1)`

where:
- `screen_rank` is 1..96 within the training-screen window;
- `slot` is 1..8.

All 768 canonical keys must be processed unless an integrity/infra gate stops execution.

---

## 10. RL-friendly qualification rule

After ALL 768 outcomes are complete, define per-task successes out of 8.

Categories:

- `0/8`: currently too hard / no observed positive reward;
- `1–6/8`: **RL-friendly qualifier**;
- `7–8/8`: near-ceiling / low-failure-variance.

Primary training-pool gate:

> At least **16** tasks must satisfy `1–6/8`.

If qualifier count >=16:
- select the first 16 qualifiers by frozen screen order;
- do not optimize selection for task family, reward rate, or human preference.

If qualifier count <16:
- status = `BLOCKED_ENDLESS_TRAIN_POOL`;
- do not extend the same window;
- do not relax the threshold;
- do not mix in historical tasks.

The 16-task target is a deliberate scale-up from the previous 6-task formal plan and provides greater task diversity while remaining feasible for the later two-arm controlled experiment.

---

## 11. What to record

For every rollout preserve:

- task ID and source hash;
- screen rank;
- slot and effective seed;
- raw assistant outputs;
- exact generated-token counts;
- parser classifications;
- commands/observations;
- turn count;
- structured stop causes;
- verifier reward;
- timeout/lifecycle events;
- canonical trajectory hash.

For every task summarize:

- successes/8;
- fully parser-valid rollout count;
- parser-invalid turn fraction;
- near-cap fraction;
- average turns;
- timeout rate;
- failure taxonomy.

Reward is used ONLY to classify training difficulty, not to change model/scaffold or retry trajectories.

---

## 12. Integrity and recovery

Before every environment action:
- raw model output and exact token metadata must be append/flush/fsync sealed.

Keep separate:
- Qwen requests started;
- canonical rollout outcomes;
- aborted infra requests;
- approved same-slot recovery requests.

If model output already exists and is sealed, do not resample because of a later verifier/lifecycle issue; recover the same trajectory if exact recovery is possible, otherwise STOP for Supervisor review.

No automatic same-slot model replay is authorized after an integrity failure unless explicitly covered by a pre-existing recovery rule.

---

## 13. Resource policy

The user has 8×4090 available.

Use the 8 GPUs where the pinned SkyRL/vLLM topology can do so safely and reproducibly. Do not artificially constrain the job to 4 GPUs merely to save resources.

However:
- do not change model-parallel/sampling semantics merely to maximize utilization;
- record the actual GPU topology before model calls;
- all mutable server writes stay under `/mnt/data/ywj`;
- emergency free-space floor = 60 GB;
- no sudo/global changes/broad prune;
- do not affect other users.

---

## 14. Scientific counters that must remain zero

This stage authorizes Qwen difficulty screening only.

Must remain zero:

- optimizer updates;
- RL training trajectories;
- hindsight critic calls;
- RLSD teacher forwards;
- privileged guideline generation/use;
- blind primary/alternate model calls;
- formal evaluation trajectories.

---

## 15. Deliverables

Create:

- `docs/87_FORMAL_V22_ENDLESS_SCALE_AND_DIFFICULTY_RESULT.md`
- `docs/evidence/formal_v22/endless_v22_source_exclusions.json`
- `docs/evidence/formal_v22/endless_v22_ordered_universe.json`
- `docs/evidence/formal_v22/endless_v22_runtime_qualified_120.json`
- `docs/evidence/formal_v22/endless_v22_formal_split.json`
- `docs/evidence/formal_v22/endless_v22_difficulty_rollouts.jsonl`
- `docs/evidence/formal_v22/endless_v22_difficulty_summary.json`
- `docs/evidence/formal_v22/endless_v22_training_pool.json`

Do NOT create a final Hindsight/Hierarchical training config yet.

---

## 16. Execution boundaries

There are two mandatory commit boundaries.

### Boundary A — before any new Qwen call

Commit/push:

- exclusions;
- deterministic ordered universe;
- 120-task runtime qualification manifest;
- formal split;
- screening runner/config;
- seed formula;
- 8-rollout rule;
- qualifier rule;
- integrity/recovery contract.

Only after this commit may Qwen screening begin.

### Boundary B — after all screening

Commit/push all rollout/result evidence.

Then STOP for Supervisor review.

Do not automatically launch one-step optimizer preflight or formal training.

---

## 17. Allowed final statuses

- `ENDLESS_TRAIN_POOL_READY_FOR_SUPERVISOR`
- `BLOCKED_ENDLESS_TRAIN_POOL`
- `BLOCKED_ENDLESS_RUNTIME_SCALE`
- `BLOCKED_ENDLESS_INFRA`
- `BLOCKED_ENDLESS_INTEGRITY`
- `BLOCKED_ENDLESS_STORAGE`

