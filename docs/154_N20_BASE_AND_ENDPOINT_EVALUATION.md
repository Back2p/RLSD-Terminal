# Emergency N20 Untrained BASE and Endpoint Evaluation

Date: 2026-09-27

Status: PROSPECTIVE BEFORE ANY N20 MODEL CALL

## 0. Why BASE is required

GRPO is a reinforcement-learning baseline, but it is not the untrained-model
baseline.

The Monday report must distinguish:

- BASE: original Qwen3-8B, zero optimizer updates;
- GRPO: trajectory/outcome-level RL training;
- PURE_RLSD;
- HINDSIGHT;
- HINDSIGHT_RLSD.

This answers two separate questions:

1. does training improve over the original model at all?
2. among training methods, what does turn/token credit assignment change?

## 1. Freeze an N20 report-evaluation set now

Use the exact frozen N20 common-survivor task set.

Evaluation is intentionally IN-POOL and must be labeled as such; it is not a
held-out or blind generalization result.

Freeze exactly 2 evaluation rollouts per task:

- 20 tasks
- 2 rollout slots/task
- 40 trajectories/checkpoint

Derive rollout seeds deterministically before any N20 model call:

`eval_seed(task_order, slot) = 170000 + task_order * 10 + slot`

where:

- task_order is N20 order 1..20
- slot is 0 or 1

Use the identical 40 evaluation seeds for BASE and every trained final
checkpoint.

Freeze the exact task/seed table and its SHA256.

## 2. Evaluation semantics

For every checkpoint/condition use:

- exact same N20 SIF/source/verifier set;
- H8;
- same student prompt/chat template;
- same generation sampling settings;
- no optimizer;
- no critic;
- no teacher;
- no privileged guideline;
- no checkpoint selection from evaluation outcomes.

Metrics:

- success count / 40;
- success rate;
- task-level success count / 2;
- mean turns;
- timeout/parser/runtime failure counts.

Do not merge evaluation trajectories into training curves.

## 3. BASE condition

Condition:

`BASE_QWEN3_8B_ZERO_UPDATE`

Checkpoint/model:

`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`

Require:

- optimizer updates = 0
- critic calls = 0
- teacher forwards = 0
- no training checkpoint loaded

Run the 40 frozen N20 report-eval trajectories BEFORE the first N20 training
arm if possible.

This is the canonical "模型不经过训练本身的能力" baseline for the report.

## 4. Trained endpoint evaluation

After each arm completes its frozen training budget, evaluate its FINAL
checkpoint on the exact same 40 report-eval trajectories.

Priority before the report:

1. BASE
2. GRPO final
3. HINDSIGHT_RLSD final
4. HINDSIGHT final
5. PURE_RLSD final

This order gives the minimum scientifically interpretable report table as soon
as possible.

## 5. Minimum report table

The minimum valid capability table is:

| Condition | Train updates | Train trajectories | N20 in-pool eval |
| BASE | 0 | 0 | success / 40 |
| GRPO | 5 | 80 | success / 40 |
| HINDSIGHT_RLSD | 5 | 80 | success / 40 |

This table directly answers:

- BASE -> GRPO: does ordinary RL improve over the original Qwen3-8B?
- BASE -> HINDSIGHT_RLSD: does the full method improve over the original model?
- GRPO -> HINDSIGHT_RLSD: does hierarchical credit add signal beyond ordinary RL?

If HINDSIGHT and PURE_RLSD finish, add them to the same table.

## 6. Important interpretation limit

Because the report-eval tasks are the same N20 task identities used for
training, this is an IN-POOL endpoint evaluation.

It may support claims about:

- optimization/training signal on the frozen task pool;
- relative endpoint performance under the same environment.

It must NOT be described as:

- held-out generalization;
- blind evaluation;
- Terminal-Bench transfer;
- statistical significance.

DEV6 / blind / Terminal-Bench remain later validation layers.

## 7. Deadline execution order

Immediately execute:

1. BASE 40-trajectory evaluation;
2. GRPO N20 training 5 updates / 80 trajectories;
3. GRPO final 40-trajectory evaluation;
4. HINDSIGHT_RLSD N20 training 5 updates / 80 trajectories;
5. HINDSIGHT_RLSD final 40-trajectory evaluation;

At this point generate the minimum report table immediately.

Then continue:

6. HINDSIGHT train + final eval;
7. PURE_RLSD train + final eval.

If the clock becomes critical, protect steps 1–5 before the ablations.

## 8. Do not use training reward as a substitute for endpoint evaluation

Training rollout reward may be plotted as the learning curve, but it is not
the canonical BASE-vs-trained capability number.

The report's capability comparison must use the frozen 40-trajectory endpoint
evaluation defined above.
