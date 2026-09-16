# Supervisor Review — Task 14 and Task 15 Design

Date: 2026-09-16

## Task 14 disposition

Task 14 is accepted as a successful **mechanism-gating pilot**, not as a formal efficacy result.

- Hindsight-turn: promoted for the next mechanism test.
- NLL-turn: not promoted.
- Formal v2: not started.
- Task 14 evaluation is not treated as a clean formal held-out result because the evaluation pool was screened during selection and only two training seeds were used.

The next question is narrower:

> Once outcome-aware hindsight turn credit exists, does RLSD-style privileged-teacher token refinement add value *within a turn*?

This is the missing hierarchical test:

```text
trajectory outcome -> turn credit -> token refinement
```

rather than Formal v1's direct:

```text
trajectory outcome -> token refinement
```

## Task 15 scientific arms

Task 15 will eventually compare exactly three arms:

1. `GRPO`
2. `Hindsight-turn`
3. `Hindsight-turn + RLSD-token`

No NLL-turn arm is carried forward.

## Frozen hierarchical semantics

Let the original GRPO episode/group-relative advantage be `A_episode(i)`.

For rollout `i`, turn `k`, the frozen hindsight critic produces a bounded score `s_{i,k}`. Using the already promoted Task-14 turn transform:

```text
z_{i,k} = clip((s_{i,k} - mean_group(s)) / (std_group(s) + eps), -c_turn, c_turn)
A_turn(i,k) = A_episode(i) * (1 + beta * z_{i,k})
```

Freeze the Task-14 turn parameters unless a pre-training invariant proves they are mechanically unusable:

```text
beta = 0.5
c_turn = 1.0
eps = 1e-6
```

For the combined arm only, RLSD token refinement is then applied *inside the action span belonging to that turn*.

For token `j` in turn `k`:

```text
Delta(i,k,j) = stop_grad(log P_teacher(y_{i,k,j}) - log P_student(y_{i,k,j}))
raw_weight(i,k,j) = exp(sign(A_turn(i,k)) * Delta(i,k,j))
r_token(i,k,j) = (1 - lambda) + lambda * clip(raw_weight(i,k,j), 1-epsilon_w, 1+epsilon_w)
A_token(i,k,j) = A_turn(i,k) * r_token(i,k,j)
```

Freeze the Formal-v1 RLSD parameters for the first hierarchical gate:

```text
lambda = 0.5
epsilon_w = 0.2
```

This is deliberate. Task 15 is not a lambda/clip retuning experiment. It asks whether *placing the same token mechanism under a better turn-level credit variable* changes its usefulness.

### Critical semantic rules

- `sign(A_turn)` is used for the RLSD token direction, **not** `sign(A_episode)`.
- If `A_turn == 0`, token advantage remains zero; token refinement may not invent outcome signal.
- Observation/template tokens remain `loss_mask=0` and receive no actor credit.
- Teacher target IDs for each action span must exactly match the student's sampled action-token IDs.
- The teacher receives privileged training-only information; the student rollout and evaluation do not.
- Hindsight critic output is produced only after the completed trajectory and is never exposed to the student rollout.
- The combined arm is a composition of two bounded transforms. No additional renormalization, clipping, or adaptive coefficient may be introduced after outcomes are visible.

## Experimental governance to freeze before training

Task 15 must correct three procedural debts from Task 14.

### 1. Initial preregistration and amendments are separate artifacts

Create an immutable initial preregistration commit before the first outcome-producing optimizer update.

Any later engineering-only recovery must be a new append-only amendment file such as:

```text
docs/task15_amendments/AMENDMENT_01_<name>.md
```

Never rewrite the original preregistration to incorporate later events.

Each amendment must state:

- timestamp;
- failure point;
- whether an optimizer update or evaluation trajectory had occurred;
- exact engineering change;
- why scientific semantics are unchanged;
- files/config hashes before and after.

### 2. Analysis code before evaluation

The deterministic final analysis script must be committed before the first Task-15 evaluation trajectory is generated.

It must freeze:

- primary endpoint;
- paired comparisons;
- task-level reporting;
- training AUC/final-update summaries;
- mechanism diagnostics;
- decision labels.

No result file may be opened before that commit for the purpose of deciding analysis logic.

### 3. Explicit `update_N_final` checkpoint semantics

Every run must produce one canonical final inference export with a semantic label independent of SkyRL directory counters:

```text
update_<N>_final/
```

The corresponding metadata must record at minimum:

```text
completed_optimizer_updates: N
source_checkpoint_path: ...
policy_update_steps: N
training_seed: ...
condition: ...
model_init_hash_or_identity: ...
config_hash: ...
weights_index_hash: ...
per_shard_sha256: ...
created_after_update_timestamp: ...
```

The evaluation harness must consume only this semantic final export. Directory names such as `global_step_5` or `global_step_6` are not accepted as the scientific definition of the final checkpoint.

## Fresh-data isolation

Task 15 must use a new deterministic Endless candidate pool and a new recorded selection salt.

Exclude by exact task ID:

- Formal-v1 training tasks;
- Formal-v1 held-out tasks;
- Task-13 smoke task;
- all Task-14 training tasks;
- all Task-14 evaluation tasks;
- any Task-15 engineering smoke task from the eventual primary evaluation set.

The final Task-15 primary evaluation set must be **blind after freeze**: task validity may be checked, but base-model reward screening outcomes for the selected primary evaluation tasks must not be inspected or used for difficulty balancing.

If a difficulty-balanced development/evaluation set is useful for engineering, keep it separate from the blind primary evaluation set.

## Required Task-15 pre-training gates

Before any optimizer update:

1. provenance/action-span round-trip PASS;
2. baseline path numerically identical to plain GRPO;
3. hindsight-only path numerically identical to promoted Task-14 semantics;
4. hierarchical path proves `A_episode -> A_turn -> A_token` with nontrivial variation at both levels on a bounded mixed-reward smoke;
5. teacher/student target-ID equality PASS for every action span;
6. observations/templates remain zero-credit;
7. all finite-value / fallback invariants PASS;
8. fresh task/exclusion manifests frozen;
9. initial preregistration committed;
10. no outcome-producing training started.

## Decision after the design phase

Task 15 should not start training merely because implementation compiles.

After the design/preflight task finishes, Supervisor review decides whether to proceed with a small hierarchical-combination gating pilot or stop/revise the design.

No formal-v2 claim is authorized at this stage.
