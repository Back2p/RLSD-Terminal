# Task 14 — Turn-Credit Gating Pilot Protocol

Status: frozen before the first pilot optimizer update
Date: 2026-09-16

This is a bounded gating pilot, not a formal v2 experiment. It asks whether
explicit turn-level credit is more useful than broadcasting one GRPO trajectory
advantage to every action turn. Terminal-RLSD token refinement is deliberately
excluded.

## Frozen task and data identity

- Endless revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Candidate selection salt: `turn-credit-pilot-v1`
- Model: local Qwen3-8B checkpoint at the server-approved path
- Candidate pool: 24 deterministic fresh candidates; 17 passed the official
  initial/reference-solution/final verifier gate
- Candidate manifest SHA256:
  `3b108da0f0c64a8d49f205d5c1a7768e71d0524479d1f40459bb39d4701ab411`
- Verifier result SHA256:
  `5eaaeeb418f60e53e88ffcbc4fb7b46cc219d7a9e2fac3c009e4bc90021711ed`

Training tasks, confirmed with eight base-model rollouts each:

| task | successes / 8 |
| --- | ---: |
| `task_000000_16b932f9` | 3 |
| `task_000000_376ab767` | 2 |
| `task_000000_3a4762bc` | 6 |
| `task_000000_5bd12beb` | 4 |

Evaluation tasks are disjoint from training tasks and are frozen before pilot
training:

| task | fresh-screen successes |
| --- | ---: |
| `task_000000_211ac7bf` | 1 / 8 |
| `task_000000_23852d09` | 4 / 4 |
| `task_000000_3b9d29c0` | 4 / 4 |
| `task_000000_3caa6434` | 0 / 4 |

The evaluation set is a gating-pilot fresh set, not a clean formal held-out
set: its base-model screening outcomes were observed during task selection.
No pilot training outcome or method result was used in the selection. The
selection rule was to take four confirmed mixed training candidates in the
stable candidate order, then four disjoint verifier-valid fresh tasks spanning
the observed non-floor/floor screening range. This limitation is retained in
the final report and prevents a formal generalization claim.

Frozen SIF identity and the complete screening/confirmation manifests are kept
under the server-side Task-14 project root; raw task conversations and SIFs
are not committed to Git.

## Conditions and estimator

Three arms use identical data, schedule, model, optimizer, rollout settings,
and seeds:

1. `baseline`: original GRPO episode advantage broadcast unchanged.
2. `nll_turn`: Task-13 student action-NLL criticality proxy.
3. `hindsight`: frozen post-hoc Qwen3-8B critic over completed task, ordered
   actions/observations, and terminal verifier outcome.

Shared frozen parameters:

- `beta = 0.5`
- `criticality_clip = 1.0`
- `eps = 1e-6`
- critic score range `[-1, 1]`
- critic uncertainty range `[0, 1]`

Both turn arms use the same bounded transform:

```text
z_t = clip((score_t - mean(score)) / (std(score) + eps), -1, 1)
A_turn_t = A_episode * (1 + beta * z_t)
```

Invalid hindsight output falls back to the original episode advantage for the
whole affected trajectory and increments an explicit diagnostic. Homogeneous
zero-advantage groups remain zero-signal.

## Training schedule and seeds

- Training seeds: `[13, 29]`
- Updates per run: `5`
- Distinct tasks per update: `4`
- Rollouts per task: `4`
- Trajectories per update: `16`
- Runs: `baseline`, `nll_turn`, `hindsight` × seeds `13`, `29`
- Total training trajectories: `480`
- Schedule file: `data/turn_credit_pilot_schedule.json`
- Schedule SHA256: `319b3a41b2e419cb373baac27887faa41d2c5df39693062bd116692d46a6be5e`

Before any optimizer update, the reusable schedule generator's formal default
of 20 updates was corrected by passing the Task-14-required `--updates 5`.
The corrected schedule is the frozen artifact; no pilot outcome was observed
or used in this correction.

The parquet schedule is not shuffled. Each condition/seed starts from the same
original Qwen3-8B checkpoint. The paired execution order is:

```text
seed 13: baseline, nll_turn, hindsight
seed 29: hindsight, nll_turn, baseline
```

## Evaluation

After all six runs finish, and only then:

- student-only rollout;
- no critic, oracle, or optimizer update;
- four fixed evaluation seeds: `[101, 103, 107, 109]`;
- four frozen evaluation tasks × four rollouts × six final checkpoints;
- total: `96` evaluation trajectories.

Primary endpoint: final-checkpoint task-averaged success rate, paired by seed
against baseline. This two-seed pilot will not claim statistical significance.

## Required diagnostics and decision rule

Every run must retain resolved config, metrics, provenance, final export/hash,
training reward by update, reward AUC, final-two-update reward, pass@4,
within-turn score variation, action-only mask ownership, critic fallback ratio,
nonzero-gradient update count, and wall-clock overhead.

Decision labels are frozen before evaluation: `PROMOTE_HINDSIGHT_TURN`,
`PROMOTE_NLL_TURN`, `NEED_MORE_DIAGNOSIS`, or `STOP_HIERARCHICAL_PIVOT`.
No formal-v2 claim is made by this pilot.

## Engineering-only runtime recovery before valid pilot outcomes

The first baseline/seed-13 launch completed its real rollout and reached the
first backward pass, but failed before completing any optimizer update because
the Qwen3-8B FSDP2 backward pass exhausted GPU memory. It produced no valid
pilot result and is retained as a runtime failure log only.

Before retrying, the shared runtime configuration was amended uniformly for all
six runs to enable policy gradient checkpointing (`trainer.policy` and the
matching trainer flag). This is an engineering-only memory safeguard: model,
tokenizer, optimizer hyperparameters, task schedule, sampling, rewards, seeds,
and all three scientific credit conditions are unchanged. The amended resolved
configs must be regenerated and hash-recorded before the next optimizer update.

The first hindsight/seed-13 launch also reached real rollout generation but
failed before an optimizer update because the separate critic vLLM engine at
`gpu_memory_utilization=0.35` could not allocate KV-cache blocks. This is
retained as a pre-update runtime failure. The retry uses `0.45` for the
critic-only engine; student rollout settings and all scientific parameters are
unchanged.

The retry at `0.45` confirmed that keeping the student and critic vLLM engines
alive concurrently is the limiting topology: the critic still failed during
KV-cache initialization before any optimizer update. Before labeling Arm C
runtime-blocked, the implementation was changed to a sequential lifecycle:

```text
student rollout -> destroy student actors/placement group
-> create frozen critic -> score completed rows
-> destroy critic actors/placement group
-> recreate student actors/placement group -> policy update
```

This is an engineering-only resource-lifetime change. The critic checkpoint,
prompt, strict JSON parser, score transform, beta, task IDs, seed, schedule,
sampling settings, and optimizer are unchanged. The sequential topology must
first pass a bounded mixed-group smoke with zero optimizer updates; only then
may hindsight seed 13/29 be retried from the original Qwen3-8B checkpoint.

The first sequential smoke successfully exercised student teardown, critic
allocation, critic teardown, and student recreation, but stopped before any
optimizer update because the completed-trajectory critic prompt tokenized to
2437 tokens while the temporary critic model limit was 2176. The critic-only
input budget is therefore raised to 4096, producing an effective critic
`max_model_len` of 4224 in the pinned runtime. This is a critic input-capacity
runtime correction (`2176 -> 4224`) before the first Arm-C optimizer update;
prompt content, checkpoint, score transform, beta, task, seed, schedule,
sampling setting, and optimizer setting are unchanged.

Before any Arm-C optimizer update, one final bounded recovery is permitted for
the critic output contract. It is recorded as
`PRE_ARM_C_STRUCTURED_OUTPUT_ENGINEERING_RECOVERY`. The critic retains the
same frozen Qwen3-8B checkpoint, completed trajectory input, prompt semantics,
score definition, beta, normalization, clip, sampling temperature, task pool,
seed, schedule, and optimizer settings. The only change is vLLM 0.9.2 guided
JSON-schema decoding using the already-frozen strict wire schema: an array with
exactly one object per turn and exactly the keys `turn_index`, `credit_score`,
and `uncertainty`, with the previously defined bounds. Requests are grouped by
turn count so the schema's exact array length remains a parser-equivalent
contract rather than a new scoring rule.

The recovery is gated by one zero-optimizer sequential smoke on another
predeclared mixed training candidate. It must simultaneously show the
student-destroyed/critic/student-recreated lifecycle, mixed raw reward and
nonzero GRPO advantage, `critic_valid_count=4`, and nontrivial within-turn
critic-score variation. If guided decoding still produces missing, malformed,
non-finite, out-of-range, or otherwise semantically invalid turn records, Arm C
is classified as `critic-contract blocked`; no further decoder or prompt
experimentation is permitted. Formal evaluation remains at `0/96` until the
three-arm pilot decision is complete.

### Structured-output recovery smoke record

Before any Arm-C optimizer update, the bounded recovery smoke ran on the
separate predeclared training candidate `task_000000_3a4762bc`. It passed all
four required gates with zero optimizer updates: sequential lifecycle
completed; raw rewards were `[1.0, 1.0, 0.0, 0.0]` (therefore mixed with a
nonzero GRPO advantage); the strict parser accepted all four critic records;
and within-trajectory score ranges were `[2.0, 2.0, 0.0, 0.0]`, making the
turn credit nontrivial. The machine-readable manifest is
`/mnt/data/ywj/turn_credit_pilot_v1/manifests/sequential_critic_lifecycle_smoke_guided_3a4762bc.json`
(SHA256 `b1a8d971ad48f390d4f4ac4dd5f3f8f11ad4e4a97988e4fb793ce5f84c734951`),
and the project-local log is
`/mnt/data/ywj/turn_credit_pilot_v1/runs/sequential_smoke/logs/sequential_guided_3a4762bc.log`
(SHA256 `749b4c8c0f2888dedecc5e63f2bb58317c1166447c6e17eae397d3e81d289d85`).
The code used was `scripts/turn_credit_pilot_train.py`
(SHA256 `b536197eca7b42588c8c323bf19b4a2a118cd9f6aa1644fac1ee924d37be0831`)
and `scripts/turn_credit_sequential_critic_smoke.py`
(SHA256 `a3b79f713782fe1ec3d9bce1843b4d38e33e40389d28e27df12c14bc509009c3`).

The first full Arm-C/seed-13 attempt then completed its real rollout and
guided-critic pass but exited before optimizer update 1 when the policy-side
weight-sync reinitialization attempted to recreate SkyRL's static `skyrl`
process-group name after the sequential lifecycle had destroyed the old
inference workers. No checkpoint or optimizer update was produced. This is
recorded as a pre-update communication-lifecycle recovery. The Arm-C policy
worker overlay now uses a fresh, run-local process-group name for each
student-engine recreation; it does not alter model weights, rollout inputs,
critic scoring, advantages, optimizer settings, or task/seed schedule.
