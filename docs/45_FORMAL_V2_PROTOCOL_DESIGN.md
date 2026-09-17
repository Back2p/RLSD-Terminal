# Formal v2 Protocol Design Before GPU Runs

Status: `DESIGN_ONLY — NOT AUTHORIZED TO TRAIN OR EVALUATE`

This document is a protocol proposal. It does not freeze a runnable experiment,
create tasks, reserve a server, or authorize an optimizer update. A later
append-only amendment must freeze the exact task identities, hashes, runtime
revision, resolved configs, analyzer, and launch order before the first
outcome-producing update.

## 1. Scientific question

Task16 supplied a two-seed gating signal for the hierarchical composition:

```text
A_episode -> A_turn -> A_token
```

The next experiment must answer the incremental question directly:

> Given outcome-aware hindsight turn credit, does the privileged-teacher RLSD
> token refinement add a stable benefit within the turn?

The primary comparison is therefore:

```text
Hindsight-turn + RLSD-token  -  Hindsight-turn
```

GRPO remains scientifically useful as a reference, but it is not allowed to
replace the primary incremental comparison.

Task16 does not establish a formal-v2 result. Its final values were GRPO
`37.50%`, Hindsight `43.75%`, and Hierarchical `47.92%`, with a paired
Hierarchical-minus-Hindsight difference of `+4.17 pp` over only two seeds.
Those values motivate replication; they do not justify pooling Task16 with a
new confirmatory estimate.

## 2. Arm and seed decision

### Recommended protocol: two arms, five fresh paired seeds

The recommended confirmatory design is:

| Arm | Meaning | Seeds |
|---|---|---:|
| `hindsight` | frozen Task14 outcome-aware turn credit | 5 |
| `hierarchical` | the same turn credit plus frozen RLSD token refinement | 5 |

Recommended fresh training seeds are:

```text
[151, 163, 173, 181, 191]
```

These are proposed only after the repository audit found prior training seeds
`[11, 13, 17, 23, 29, 37, 41, 53, 71]` and prior evaluation seeds including
`[101, 103, 107, 109, 113, 127, 131, 137, 211, 223, 227, 229]`. The eventual
amendment must still verify the complete archived exclusion manifest before
hashing the seed list. A seed must not be selected or removed after seeing a
training or evaluation outcome.

Why this is the primary recommendation:

- it gives five paired observations for the actual research question;
- it avoids spending disk and compute on a fresh GRPO arm that is not the
  incremental hypothesis;
- it fits the current storage budget with a large safety margin;
- Task16 GRPO is retained as a descriptive historical anchor, never pooled as
  if it were a concurrent arm.

### Alternative: three arms, three fresh seeds

If a fresh GRPO comparison is required for a paper or review, use:

```text
GRPO / Hindsight / Hindsight+RLSD, three fresh paired seeds per arm
```

This is scientifically cleaner than mixing Task16 results into a new trial and
fits the current disk. It has lower precision for the primary five-seed-style
comparison and is therefore a secondary option, not the default.

Three arms × five seeds is not a safe launch on the current filesystem. Its
minimum planning requirement is above the measured free space; it must not be
started merely because the nominal final-weight estimate is close.

## 3. Fresh task identity and isolation

The future amendment must create and commit a new exclusion manifest before
any reward screening. The manifest must exclude every task identity used by
Formal v1, Task13, Task14, Task15, and Task16, including engineering-smoke
tasks. It must record task JSON, container, reference, verifier, and source
hashes.

The recommended fresh pool is:

1. Reserve `12` primary blind evaluation task identities, plus `2` sealed
   alternates, before any student reward rollout.
2. Do not run base-model reward screening on those 12 primary identities.
3. Define a fixed pool of `36` training candidate definitions with one frozen
   generation recipe and salt.
4. Verify every candidate that reaches screening; screen the complete fixed
   pool with the same bounded recipe, with no early stopping.
5. Confirm candidates using exactly eight base-model rollouts. A confirmed
   mixed candidate has `2/8` through `6/8` successes, inclusive.
6. Select the first six confirmed candidates in the predeclared identity order.
   If fewer than six are confirmed, the gate fails; no second adaptive
   extension is permitted in this protocol.

The six training tasks are used to reduce the task-specific variance seen in
Task16's four-task pilot. The 12 blind tasks are not difficulty-balanced by
base-model reward. Floor/ceiling and learnable-stratum analyses are reported
afterward, but cannot be used to replace the primary blind set.

The proposed fixed evaluation seeds are:

```text
[233, 239, 241, 251]
```

They must be checked against the complete seed ledger and committed before the
first evaluation trajectory. Evaluation seeds are shared by all arms and
training seeds are paired across the two recommended arms.

## 4. Training horizon and workload

The recommended primary horizon is `10` completed optimizer updates per
arm/seed:

```text
6 training tasks × 4 rollouts/task/update × 10 updates = 240 trajectories/run
```

For the recommended two-arm/five-seed design this is `2,400` training
trajectories. The primary endpoint is evaluated only at semantic
`update_10_final`, giving `12 tasks × 4 evaluation seeds × 10 models = 480`
blind evaluation trajectories.

Five updates remains a mechanism-gating budget, as in Task16, and is too short
for the next confirmatory question. Twenty updates is deferred: it doubles
runtime and failure exposure before we know whether the incremental effect
survives a clean five-seed replication. No update budget may be changed after
the first optimizer update.

The run order must be frozen before launch. Runs execute sequentially, one
active training run at a time, with the same task order and rollout recipe for
both arms. The proposed run order alternates condition by seed to avoid making
condition identical to wall-clock order; the exact order belongs in the
append-only amendment.

## 5. Frozen estimator semantics

The Hindsight arm uses the already reviewed Task14 transform with
`beta=0.5`, `turn_clip=1.0`, and `eps=1e-6`:

```text
z_turn  = clip((score - mean_group(score)) / (std_group(score) + 1e-6), -1, 1)
A_turn  = A_episode * (1 + 0.5 * z_turn)
```

The Hierarchical arm uses the same `A_turn` and the existing RLSD bounds:

```text
Delta[k,j]       = stop_grad(log P_teacher - log P_student)
raw_weight[k,j]  = exp(sign(A_turn[k]) * Delta[k,j])
r[k,j]           = 0.5 + 0.5 * clip(raw_weight[k,j], 0.8, 1.2)
A_token[k,j]     = A_turn[k] * r[k,j]
```

Thus `sign(A_turn)`, never `sign(A_episode)`, controls token refinement.
`lambda=0.5` and `epsilon_w=0.2` remain unchanged. Teacher delta is detached;
only action-token spans receive credit; observation/template spans remain zero;
zero-credit turns remain zero; no hidden renormalization is introduced.

The post-hoc critic is loaded only after the student rollout engine is released
and is released before policy update. Student rollout and student evaluation
never receive the guideline, teacher logits, critic output, or verifier
reference.

## 6. Metrics and analysis lock

The analyzer must be committed before the first blind evaluation trajectory and
must reject missing, duplicate, or out-of-manifest rows. It must read semantic
`update_10_final` metadata, not infer the endpoint from `global_step_*` names.

### Primary endpoint

For each training seed `s`, compute the task-averaged success rate over the same
12 blind tasks and four evaluation seeds for both arms. The primary statistic is

```text
Delta_s = SR_hierarchical,s - SR_hindsight,s
mean_Delta = mean_s(Delta_s)
```

The primary claim is about `mean_Delta`, with training seed as the paired outer
unit. Task and trajectory rows are nested observations, not independent seed
replicates.

### Required secondary outputs

- absolute success rate and paired delta for every training seed;
- per-task and per-evaluation-seed results;
- 95% uncertainty interval for the paired delta;
- floor, ceiling, and learnable strata declared from the blind outcomes only
  by a fixed analysis rule;
- training reward trajectory, clearly labeled non-primary;
- changed action-token fraction and effective multiplier distribution;
- turn-credit variation and teacher/student log-probability delta;
- critic validity/fallback ratio, finite-tensor checks, gradient norm, and
  optimizer-update count;
- loadability, config hash, model/index hash, and per-shard hash evidence.

`training reward` cannot substitute for blind success. A positive training curve
with a null or negative blind endpoint is not a positive result.

### Statistical rule

Use a paired, hierarchical analysis:

1. The five seed-level deltas are the primary paired units.
2. Within each seed, resample tasks and then evaluation trajectories only for
   a measurement-uncertainty component; do not call those rows independent
   training replicates.
3. Report a seed-level paired bootstrap interval together with an exact paired
   sign-flip/randomization result. With only five seeds, the interval is
   descriptive and low-powered; the report must not inflate `n` to 5 × 12 × 4.
4. Report task-stratum sensitivity without changing the primary endpoint.

The decision labels are frozen before evaluation:

- `POSITIVE_INCREMENTAL_SUPPORT`: mean delta is positive, its predeclared 95%
  interval excludes zero, and at least four of five seed deltas are nonnegative;
- `INCONCLUSIVE`: the interval includes zero and the negative rule below is not
  met;
- `NEGATIVE_INCREMENTAL_SUPPORT`: the interval is wholly below zero, or the
  mean delta is at most `-5 pp` with at least four of five seed deltas negative.

If a robustness stratum is all floor or all ceiling, retain it in the primary
endpoint and report the limitation; do not silently remove it.

## 7. Storage budget and retention policy

The current free-space input is the latest server audit value:

```text
free_bytes = 540,981,354,496
```

Task16 measured six final exports totaling `196,673,435,856` bytes, or
`32,778,905,976` bytes per final export on average. The planning model below
retains only one verified semantic final export per run and assumes sequential
runs. Intermediate optimizer/trainer checkpoints are deleted only after the
final export, independent loadability smoke, hashes, and compact evidence are
all recorded.

The conservative shared reserve is:

| Component | Bytes |
|---|---:|
| 20 task environments (6 train + 12 blind + 2 sealed alternates), linear estimate | 4,193,394,688 |
| one-run scratch reserve | 8,000,000,000 |
| evaluation/log reserve | 4,000,000,000 |
| safety headroom | 40,000,000,000 |
| total reserve | 56,193,394,688 |

The task-environment number is an estimate derived from the Task16 measured
average, not a server measurement. The launch gate must replace it with a
read-only measured inventory after the fresh tasks are frozen.

| Scenario | Runs | Final exports | Minimum free including reserve | Margin vs current free |
|---|---:|---:|---:|---:|
| Recommended: Hindsight + Hierarchical × 5 | 10 | 327,789,059,760 B | 383,982,454,448 B | +156,998,900,048 B |
| Alternative: GRPO + Hindsight + Hierarchical × 3 | 9 | 295,010,153,784 B | 351,203,548,472 B | +189,777,806,024 B |
| Not safe: GRPO + Hindsight + Hierarchical × 5 | 15 | 491,683,589,640 B | 547,876,984,328 B | −6,895,629,832 B |

The two-arm design fits on paper with approximately `157.0 GB` margin. It is
still a conditional plan, not permission to start: before launch, measure task
environments and verify the remaining-free-space gate for the remaining runs.
The three-arm/five-seed design is rejected under the current quota even before
unknown variance in task images or runtime scratch.

Retention rules:

- keep exactly one `update_10_final` export per completed run;
- independently load and minimally generate before advancing to the next run;
- retain resolved config, protocol hashes, final metadata, metrics, logs,
  analyzer inputs/outputs, provenance summaries, and all SHA256 evidence;
- delete superseded optimizer/intermediate checkpoints only after the above
  gate and only within the YWJ project tree;
- do not delete the original Qwen3-8B, frozen task environments, blind
  manifests, or canonical evidence during the experiment;
- if the dynamic free-space gate fails, stop before opening the next run; do not
  reclaim storage by deleting a scientific final export.

## 8. Runtime scope and rLLM decision

Formal v2 should continue with the already validated SkyRL/Ray/vLLM stack so
that the scientific variable is credit assignment, not a framework migration.
The current scope is Ray `2.44` and vLLM `0.9.2`, with Qwen3-8B and the
existing sequential critic lifecycle.

rLLM is not included in Formal v2. It is a later portability/cross-framework
validation question and must use a separately frozen equivalence protocol if
undertaken. Introducing it now would add a runtime confound and another set of
model/export/storage requirements.

## 9. Pre-launch gates and non-adaptive failure policy

The append-only launch amendment must contain hashes for:

- complete task exclusion and identity manifests;
- six selected training tasks and 12 blind tasks;
- all task/container/reference/verifier artifacts;
- seed lists, schedule, estimator parameters, teacher guideline, and analyzer;
- SkyRL/Ray/vLLM/Python/Apptainer identities and resolved configs;
- launcher and checkpoint/export helper;
- measured storage inventory and current free bytes.

Before the first optimizer update, require zero-update checks for formula,
teacher-target alignment, action ownership, critic JSON contract, finite
tensors, and semantic export metadata. Before evaluation, require all runs at
`update_10_final` and independent loadability PASS. No blind reward may be
read early.

Engineering recovery may be append-only and resource-only. It may not select
tasks, seeds, hyperparameters, update budget, critic prompt, teacher guideline,
or endpoint based on observed reward. A failed or invalid run restarts from the
original Qwen3-8B initialization with the same frozen seed/config unless a
complete checkpoint proves exact recovery. If the fixed 36-candidate training
pool yields fewer than six confirmed mixed tasks, the protocol fails rather
than expanding adaptively.

## 10. Decision summary

The recommended next protocol is a fresh, blind, paired five-seed comparison
of Hindsight-turn against Hindsight-turn plus RLSD token refinement, at 10
updates with six training tasks and 12 blind evaluation tasks. It is the
smallest design that directly tests the incremental scientific claim while
remaining safe under the measured 540.98 GB free-space limit. It does not yet
authorize any GPU action; the next required artifact is an append-only freeze
amendment after fresh identity staging and a measured storage gate.
