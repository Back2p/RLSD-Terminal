# Codex Task 19 — Execute Frozen Task-16 Training and Blind Evaluation

## Status

This task authorizes execution of the already-frozen Task-16 hierarchical-combination gating pilot after storage readiness PASS.

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/33_TASK15_HIERARCHICAL_COMBINATION_PREREGISTRATION.md`
4. `docs/task15_amendments/002_task16_pilot_freeze.md`
5. `docs/task15_amendments/003_task16_execution_order_freeze.md`
6. `docs/39_TASK16_STORAGE_READINESS_REPORT.md`

Do not modify frozen scientific settings.

## 1. Frozen six-run order

Execute sequentially and exactly:

1. seed 17 — baseline
2. seed 17 — hindsight
3. seed 17 — hierarchical
4. seed 41 — hierarchical
5. seed 41 — hindsight
6. seed 41 — baseline

All runs start from the same original frozen Qwen3-8B initialization.

## 2. Scientific settings

Use only the already-frozen Task-16 resolved configs, training tasks, schedules, teacher-guideline manifest, seeds, estimator coefficients, optimizer settings, and rollout settings.

Arms:

- baseline: GRPO
- hindsight: frozen hindsight-turn credit
- hierarchical: identical hindsight-turn credit followed by RLSD token refinement using `sign(A_turn)`

No tuning or task/seed replacement is allowed after any outcome-producing run starts.

## 3. Pre-run gate for every run

Before launching each run:

- verify no conflicting project Ray/vLLM/training process remains;
- inspect GPU state read-only;
- recheck free space;
- verify the resolved config hash matches amendment 002;
- verify task schedule and guideline hashes match the freeze;
- for baseline/hindsight confirm teacher guideline is not supplied;
- for hierarchical confirm the frozen teacher-only guideline mapping is supplied only to teacher forward.

If a frozen hash differs, stop rather than regenerate silently.

## 4. Training

Per run:

- 5 optimizer updates;
- 4 frozen training tasks/update;
- 4 rollouts/task;
- 80 trajectories/run;
- preserve complete trajectory→turn→token provenance and mechanism diagnostics required by Task 16.

For hierarchical, hard-gate every update on:

- `sign_source == A_turn`;
- teacher target IDs exactly equal student sampled response IDs;
- observation/template tokens receive zero credit;
- finite teacher/student deltas and advantages;
- zero-turn preservation;
- nontrivial token refinement diagnostics where nonzero turn credit exists;
- no teacher/critic information enters student rollout.

Stop a run if a scientific invariant fails.

## 5. Semantic final export

After exactly five successful optimizer updates, create exactly one:

`update_5_final/`

The metadata must prove:

- `completed_optimizer_updates = 5`
- `policy_update_steps = 5`
- condition and seed
- initialization identity
- resolved-config hash
- tokenizer/model/index/shard hashes

Then run the independent real evaluation-loader load/forward/minimal-generation smoke. Preserve machine-readable evidence and hashes. A caller-supplied `PASS` string is not sufficient.

Only after the semantic export and independent loadability gate pass may superseded run-local optimizer/checkpoint scratch be removed if required for storage.

## 6. Blind-evaluation lock

Do not touch the six frozen blind evaluation tasks with any model reward rollout until:

- all 6/6 training runs completed;
- all six semantic `update_5_final` exports exist;
- all six independent loadability gates PASS.

Then evaluate exactly the frozen six blind tasks with evaluation seeds `[211,223,227,229]` for each checkpoint.

Total expected evaluation trajectories: `144`.

Evaluation is student-only:

- no critic;
- no teacher;
- no guideline/oracle;
- no optimizer update;
- unchanged binary verifier reward.

## 7. Analysis

After all 144 evaluation trajectories exist, run the already-committed frozen analyzer without modification.

Report:

- per-seed GRPO/Hindsight/Hierarchical task-averaged success;
- mean scores;
- Hindsight−GRPO;
- **Hierarchical−Hindsight**;
- Hierarchical−GRPO;
- per-task results;
- training/mechanism diagnostics;
- runtime/overhead;
- fallback/invalid ratios.

No statistical-significance claim is allowed.

Decision must be exactly one of:

- `PROMOTE_HIERARCHICAL`
- `PROMOTE_HINDSIGHT_ONLY`
- `NEED_MORE_DIAGNOSIS`
- `STOP_HIERARCHICAL_PIVOT`

Promotion of hierarchical requires directionally compatible `Hierarchical−Hindsight` evidence across the two fresh seeds and valid/nontrivial token refinement.

## 8. Deliverable

Create/update:

`docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md`

Completion reply:

```text
Task 16 hierarchical gating pilot complete.

Commit: <sha>
Overall: PASS / BLOCKED
Runs: <n>/6
Loadability gates: <n>/6
Evaluation: <n>/144
GRPO mean: ...
Hindsight mean: ...
Hierarchical mean: ...
Hierarchical − Hindsight: ...
Decision: PROMOTE_HIERARCHICAL / PROMOTE_HINDSIGHT_ONLY / NEED_MORE_DIAGNOSIS / STOP_HIERARCHICAL_PIVOT
Formal-v2 claim made: NO
Report: docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md
```
