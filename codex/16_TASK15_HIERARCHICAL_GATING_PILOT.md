# Codex Task 16 — Task-15 Hierarchical Combination Gating Pilot

## Status

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/33_TASK15_HIERARCHICAL_COMBINATION_PREREGISTRATION.md`
4. `docs/34_TASK15_HIERARCHICAL_DESIGN_AND_PREFLIGHT_REPORT.md`
5. `docs/35_SUPERVISOR_TASK15_PREFLIGHT_REVIEW.md`

This task is an **outcome-producing bounded gating pilot**, not formal v2.

Do not start any optimizer update until the append-only pilot-freeze amendment, analyzer update, fresh task manifests, teacher-guideline manifest, schedules, and evaluation seeds are committed.

## 1. Scientific question

Answer only:

> Does the existing RLSD privileged-teacher token refinement provide incremental value when applied *inside* promoted hindsight turn credit?

The hierarchy is fixed:

```text
A_episode -> A_turn -> A_token
```

Primary incremental comparison:

```text
Hierarchical − Hindsight
```

Do not introduce NLL-turn or tune beta/lambda/clips.

## 2. Arms

- `baseline`: plain GRPO.
- `hindsight`: frozen Task-14 hindsight-turn credit.
- `hierarchical`: exact same hindsight-turn credit followed by Task-15 RLSD token refinement using `sign(A_turn)`.

Frozen coefficients:

```text
beta = 0.5
turn_clip = 1.0
eps = 1e-6
lambda = 0.5
token_clip = 0.2
```

No post-transform renormalization.

## 3. Fresh seeds

Do not reuse Task-14 seeds `[13,29]`.

Freeze paired training seeds:

```text
[17, 41]
```

Update the committed analyzer to these seeds before training and record the change in an append-only amendment under `docs/task15_amendments/`.

## 4. Fresh data protocol

Use a new deterministic Endless candidate pool and recorded salt. Exclude every task in the existing Task-15 exclusion manifest plus all Task-15 engineering-smoke tasks.

Order is mandatory:

1. collect/build verifier-valid candidate identities;
2. before any base-model reward screening, deterministically reserve **6 blind primary evaluation tasks** by identity;
3. never reward-screen those six tasks before final evaluation;
4. screen only the remaining pool with base Qwen3-8B;
5. confirm mixed candidates and freeze **4 training tasks**;
6. freeze all manifests/hashes before training.

Blind evaluation tasks may be verifier-checked but must not be used for difficulty balancing, estimator debugging, prompt tuning, smoke, or training.

## 5. Teacher-only guidance freeze

For each of the 4 selected training tasks, create/freeze one abstract privileged guideline before training.

Record:

- task_id;
- guideline text;
- source/reference identity and digest;
- guideline SHA256;
- confirmation that it is teacher-only;
- confirmation that no student rollout outcome or successful student command trace was used to revise it.

The baseline and hindsight arms must not receive these guidelines.

## 6. Append-only pilot freeze

Create a new append-only amendment, e.g.:

`docs/task15_amendments/002_pilot_protocol_freeze.md`

Freeze before the first optimizer update:

- exact training/evaluation task IDs and hashes;
- training seeds `[17,41]`;
- exact 5-update paired schedule;
- 4 tasks/update × 4 rollouts/task;
- 4 fixed evaluation seeds;
- all model/runtime/optimizer/rollout settings;
- teacher-guideline manifest hash;
- resolved-config hashes;
- analyzer hash;
- semantic final-export rules;
- deterministic paired execution order.

Do not edit the initial preregistration to absorb this amendment.

## 7. Analyzer hard gate

Before training:

- modify `scripts/analyze_task15_hierarchical_pilot.py` to use the fresh paired seeds and frozen evaluation shape;
- retain the fixed comparisons: Hindsight−GRPO, Hierarchical−Hindsight, Hierarchical−GRPO;
- preflight against an empty Task-15 evaluation directory;
- commit the analyzer before any evaluation trajectory exists.

After evaluation begins, do not change analysis logic based on outcomes.

## 8. Training budget

Six runs:

```text
3 arms × 2 seeds
```

Each run:

```text
5 updates × 4 tasks × 4 rollouts = 80 trajectories
```

Total training trajectories:

```text
480
```

Every run starts from the same original Qwen3-8B initialization.

Apply the same resource/runtime safeguards across scientifically comparable arms where applicable. Engineering-only recoveries must be append-only and must not change estimator semantics, data, seed, schedule, sampling, optimizer, or endpoint after outcomes are visible.

## 9. Mechanism diagnostics

For Hindsight and Hierarchical record all Task-14 turn-credit diagnostics.

For Hierarchical additionally record per update:

- teacher/student target-ID equality;
- teacher delta mean/abs mean;
- raw/clipped token-weight distribution;
- low/high clip fraction;
- effective multiplier mean/std/range;
- fraction of action tokens with `A_token != A_turn`;
- zero-turn preservation;
- `sign_source == A_turn` invariant;
- observation/template zero-credit invariant;
- teacher inference time;
- fallback/invalid ratio;
- complete trajectory→turn→token provenance.

The key mechanism question is whether token refinement is nontrivial *after* meaningful turn credit, without destroying the promoted hindsight signal.

## 10. Semantic final exports

For every successful run produce exactly one:

`update_5_final/`

Metadata must prove:

```text
completed_optimizer_updates = 5
policy_update_steps = 5
```

and include config/init/model/tokenizer/index/shard hashes.

Before evaluation, independently validate every final export through the actual evaluation loader. Do not trust a caller-supplied `loadability_smoke_status=PASS` without real load evidence. Preserve compact loadability evidence and hashes.

## 11. Blind evaluation

Only after all 6 training runs and final-export gates pass:

- evaluate the 6 blind primary tasks;
- use 4 frozen evaluation seeds;
- student only;
- no critic, teacher, oracle, or optimizer;
- 6 tasks × 4 eval seeds × 6 checkpoints = **144 trajectories**.

The first time these six tasks receive model reward rollouts must be this final evaluation.

## 12. Decision rule

No significance claim.

Report per seed and per task.

Allowed decision labels:

- `PROMOTE_HIERARCHICAL`
- `PROMOTE_HINDSIGHT_ONLY`
- `NEED_MORE_DIAGNOSIS`
- `STOP_HIERARCHICAL_PIVOT`

Promote hierarchical only if `Hierarchical − Hindsight` is directionally compatible across the two fresh seeds (both positive, or one positive and the other near-neutral), the token refinement is valid/nontrivial, and no pathological fallback/overhead invalidates the mechanism interpretation.

If seed/task effects strongly conflict, use `NEED_MORE_DIAGNOSIS` even if the overall mean is positive.

## 13. Stop conditions

Stop if:

- primary blind eval tasks are reward-screened before final evaluation;
- a Task-14 seed is substituted after the freeze;
- teacher guidelines are revised from rollout outcomes;
- `sign(A_episode)` enters the token stage;
- provenance/action-mask/teacher-target invariants fail;
- hindsight/teacher information leaks into student rollout/evaluation;
- a scientific setting changes after outcomes are visible;
- semantic `update_5_final` identity/loadability cannot be proven;
- shared-server safety is violated.

## 14. Deliverables

Create:

- append-only pilot-freeze amendment;
- fresh task/eval manifests;
- teacher-guideline manifest;
- updated precommitted analyzer;
- compact run/evaluation evidence;
- `docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md`.

Suggested completion reply:

```text
Task 15 hierarchical gating pilot complete.

Commit: <sha>
Overall: PASS / BLOCKED
Runs: <n>/6
Evaluation: <n>/144
GRPO mean: ...
Hindsight mean: ...
Hierarchical mean: ...
Hierarchical − Hindsight: ...
Decision: PROMOTE_HIERARCHICAL / PROMOTE_HINDSIGHT_ONLY / NEED_MORE_DIAGNOSIS / STOP_HIERARCHICAL_PIVOT
Formal-v2 claim made: NO
Report: docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md
```
