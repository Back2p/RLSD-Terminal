# Task 15 — Hierarchical Combination Pilot Preregistration Skeleton

Status: design skeleton only; not an authorization to train
Date created: 2026-09-16

This file is the initial preregistration artifact. Once approved and committed,
it must not be rewritten to absorb later engineering events. Any runtime-only
change must be recorded as a new append-only file under
`docs/task15_amendments/`.

## Scientific question

Does applying the existing privileged-teacher token mechanism inside an
outcome-aware hindsight turn credit improve the policy beyond hindsight-turn
credit alone?

The hierarchy is fixed as:

```text
A_episode -> A_turn -> A_token
```

The key incremental comparison is `Hindsight-turn + RLSD-token −
Hindsight-turn`, not only comparison against GRPO.

## Arms

1. `baseline`: plain GRPO episode/group-relative advantage.
2. `hindsight`: Task-14 promoted post-hoc hindsight turn credit.
3. `hierarchical`: the same hindsight turn credit followed by RLSD token
   refinement within each turn's action-token span.

NLL-turn is not carried forward. Formal-v1, Task-13, and Task-14 tasks are
excluded by the committed Task-15 exclusion manifest.

## Frozen estimator semantics

Hindsight turn credit uses the Task-14 transform:

```text
z_turn = clip((score - mean_group(score)) / (std_group(score) + 1e-6), -1, 1)
A_turn = A_episode * (1 + 0.5 * z_turn)
```

For the hierarchical arm, for token `j` in turn `k`:

```text
Delta[k,j] = stop_grad(log P_teacher - log P_student)
raw_weight[k,j] = exp(sign(A_turn[k]) * Delta[k,j])
r[k,j] = 0.5 + 0.5 * clip(raw_weight[k,j], 0.8, 1.2)
A_token[k,j] = A_turn[k] * r[k,j]
```

The direction variable is exactly `sign(A_turn)`, never `sign(A_episode)`.
If `A_turn == 0`, all token advantages in that turn remain zero. No
renormalization is applied after either bounded transform. Observation/template
spans remain zero-credit and `loss_mask` remains the actor-loss boundary.

Fixed coefficients:

- Hindsight: `beta=0.5`, `turn_clip=1.0`, `eps=1e-6`;
- RLSD token: `lambda=0.5`, `epsilon_w=0.2`.

## Runtime and model

- Model: Qwen3-8B, exact server-approved initialization identity to be recorded
  in the final resolved config;
- pinned runtime: Ray 2.44 and vLLM 0.9.2;
- real rollout/teacher forward/evaluation: server only, under the YWJ path;
- no teacher/oracle information in student rollout or evaluation;
- hindsight critic is post-hoc and frozen for the pilot.

Exact source revision, Apptainer identity, Python identity, and resolved config
hashes are placeholders until the supervisor approves the pilot protocol.

## Fresh data and isolation

Selection salt: `task15-hierarchical-combination-v1`.

The committed manifest is
`docs/evidence/task15/task_exclusion_manifest.json`. It excludes every known
Formal-v1 training/held-out task, the Task-13 smoke task, and all Task-14
training/evaluation tasks. The development/smoke subset and primary evaluation
subset are intentionally empty in this skeleton.

The later primary evaluation set must be frozen by verifier-valid identity
without inspecting base-model reward or using difficulty balancing. Any task
used for engineering smoke is permanently excluded from primary evaluation.

## Schedule placeholders

The following must be frozen in a supervisor-approved amendment before the
first optimizer update:

- training seeds: `TO_BE_FROZEN`;
- optimizer updates per arm/seed: `TO_BE_FROZEN`;
- tasks per update and rollouts per task: `TO_BE_FROZEN`;
- evaluation seeds: `TO_BE_FROZEN`;
- exact development/smoke task IDs: `TO_BE_FROZEN`;
- exact blind primary evaluation task IDs: `TO_BE_FROZEN`.

No task, seed, schedule, or endpoint may be selected after observing any
outcome-producing training result.

## Endpoint and comparisons

Primary endpoint: final semantic `update_<N>_final` checkpoint task-averaged
success rate on the blind primary evaluation set.

The committed analyzer fixes the comparison order:

1. Hindsight − GRPO;
2. **Hierarchical − Hindsight**;
3. Hierarchical − GRPO.

The pilot will not claim statistical significance. Decision labels are fixed:

- `PROMOTE_HIERARCHICAL`;
- `PROMOTE_HINDSIGHT_ONLY`;
- `NEED_MORE_DIAGNOSIS`;
- `STOP_HIERARCHICAL_PIVOT`.

## Checkpoint semantics

Each completed run must export exactly one semantic final directory:

```text
update_<N>_final/
```

Its `update_final_metadata.json` must record completed optimizer updates,
source path, condition, seed, initialization identity, resolved config hash,
model/tokenizer hashes, safetensors index hash, per-shard SHA256, creation
timestamp, and loadability-smoke status. The future evaluator must reject any
export whose metadata count differs from the preregistered `N`; SkyRL names
such as `global_step_5` or `global_step_6` are not scientific semantics.

## Stop conditions

Stop before training if any preflight gate fails:

- formula/sign invariant fails;
- action/observation ownership or teacher-target alignment fails;
- finite/fallback contract fails;
- fresh exclusion manifest is incomplete;
- analyzer was not committed before evaluation;
- semantic final-export metadata cannot be produced;
- any required operation would cross the YWJ-only or no-sudo boundary.

This skeleton ends before outcome-producing training and makes no efficacy or
formal-v2 claim.
