# Supervisor Review — Task 15 Design/Preflight

Date: 2026-09-16
Reviewed commit: `f893b0f086fe990fdb39e5ae708850b21eaa698b`

## Verdict

`PASS_WITH_PRE_PILOT_AMENDMENT_REQUIRED`

Task 15 has correctly implemented and smoke-tested the intended hierarchy:

```text
A_episode -> A_turn -> A_token
```

The combined arm uses `sign(A_turn)`, preserves zero-credit turns, keeps observation/template tokens at zero credit, validates teacher target IDs against the student response, and records auditable turn/token provenance. No optimizer update or efficacy evaluation has occurred.

Training is **not yet authorized**. One append-only protocol-freeze amendment must be committed before the first optimizer update.

## Required corrections before training

### 1. Do not reuse Task-14 training seeds

Task 14 revealed that the hindsight gain was seed-dependent: seed 13 was neutral while seed 29 improved strongly. Reusing `[13,29]` after observing that result would contaminate the Task-15 combination gate.

Freeze fresh paired seeds:

```text
[17, 41]
```

The committed analyzer must be updated before any Task-15 training/evaluation artifact so it accepts exactly these seeds. Record this change in the append-only amendment; do not rewrite the initial preregistration.

### 2. Blind primary evaluation must be identity-reserved before reward screening

From a new verifier-valid Endless pool, deterministically reserve the primary evaluation tasks by task identity **before any base-model reward rollout on those tasks**. They may be built and verifier-checked, but may not be used for base-model difficulty screening, training selection, smoke, prompt tuning, or estimator debugging.

Recommended bounded protocol:

- reserve 6 blind primary evaluation tasks;
- use the remaining verifier-valid pool for training-candidate screening;
- choose 4 confirmed mixed training tasks from the non-evaluation subset;
- permanently exclude every Task-15 engineering-smoke task from primary evaluation.

No replacement of a blind evaluation task is allowed because it later appears too hard/easy, except for a pre-outcome objective infrastructure/verifier invalidity documented by append-only amendment.

### 3. Freeze privileged teacher guidance before training

The hierarchical arm adds the RLSD privileged teacher on top of hindsight turn credit. For every selected training task, freeze the teacher-only guideline/oracle artifact before the first optimizer update.

Requirements:

- source must be recorded (e.g. official task/reference solution artifact transformed into an abstract solution guideline);
- no student rollout outcome may be used to revise the guideline;
- no raw successful student command trace may be copied as the guideline;
- task_id, guideline text, source/reference digest, and guideline SHA256 must be committed or preserved in a compact manifest;
- baseline and hindsight arms must never receive this privileged information.

### 4. Freeze bounded pilot budget

Use the same small gate scale unless a resource-only reason is documented before outcomes:

- arms: `baseline`, `hindsight`, `hierarchical`;
- fresh paired seeds: `[17,41]`;
- 5 optimizer updates per run;
- 4 training tasks per update;
- 4 rollouts per task;
- 80 training trajectories/run;
- 6 runs / 480 total training trajectories;
- 6 blind evaluation tasks;
- 4 fixed evaluation seeds, to be frozen before training;
- 6 final checkpoints × 6 tasks × 4 seeds = 144 evaluation trajectories.

The primary incremental comparison is **Hierarchical − Hindsight**. Hindsight − GRPO is a replication/anchor comparison; Hierarchical − GRPO is secondary.

### 5. Analyzer and semantic-final consistency

Before the first optimizer update:

- update and commit `scripts/analyze_task15_hierarchical_pilot.py` for the fresh seeds and frozen evaluation shape;
- preflight it against an empty Task-15 evaluation directory;
- commit exact task manifests, schedules, evaluation seeds, and resolved scientific settings;
- do not modify the analyzer after evaluation begins except through a clearly documented bug-fix amendment that cannot depend on outcomes.

Every completed run must export exactly one scientific final:

```text
update_5_final/
```

The export metadata must prove `completed_optimizer_updates == policy_update_steps == 5` and record config/init/weight/index/shard hashes.

`loadability_smoke_status=PASS` may not be accepted merely because it was passed as a CLI string. Before evaluation, each final export must independently pass the real evaluation loading path (load + forward + minimal generation or equivalent vLLM smoke), and the evidence/hash must be retained. The evaluator should re-check semantic metadata and weight identity before rollout.

## Pilot decision rule

This is still a gating pilot, not formal v2. No significance claim.

Allowed labels:

- `PROMOTE_HIERARCHICAL`
- `PROMOTE_HINDSIGHT_ONLY`
- `NEED_MORE_DIAGNOSIS`
- `STOP_HIERARCHICAL_PIVOT`

`PROMOTE_HIERARCHICAL` requires more than a better mean: the **Hierarchical − Hindsight** direction should be compatible across the two fresh seeds (both positive, or one positive and the other near-neutral), with valid/nontrivial token refinement and no pathological fallback. Strong seed/task conflict requires `NEED_MORE_DIAGNOSIS`.

## Stop conditions

Stop rather than patch-and-continue if any scientific setting must change after training outcomes are observed; if blind evaluation tasks are reward-screened; if teacher guidance is revised from rollout outcomes; if `sign(A_episode)` is used in the hierarchical token stage; if observations receive actor credit; if hindsight/teacher information leaks into student rollout/evaluation; or if semantic-final checkpoint identity cannot be established.
