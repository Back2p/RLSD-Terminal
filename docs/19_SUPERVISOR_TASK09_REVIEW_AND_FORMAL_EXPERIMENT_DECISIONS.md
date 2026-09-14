# Supervisor Review — Task 09 and Formal Experiment Decisions

Date: 2026-09-14

Reviewed implementation/report commit:

`8c7d47bc0291f0ae413961cc1a5fe2577614ec36`

Primary evidence:

`docs/18_TASK_SCREENING_AND_SHORT_POC_REPORT.md`

## 1. Review verdict

Task 09 is **accepted as an engineering + operating-point pilot**.

The following gates are sufficiently demonstrated on the real Qwen3-8B / Endless / SkyRL stack:

- real multi-turn Endless rollout works;
- runtime GRPO produces mixed-outcome groups and nonzero centered advantages;
- baseline actor gradient is nonzero;
- the real teacher scores exactly the same student response targets;
- `loss_mask` limits RLSD credit to agent action tokens;
- real Terminal-RLSD produces nontrivial `A -> A_hat` changes on nonzero-advantage action tokens;
- baseline and Terminal-RLSD both complete repeated optimizer updates;
- the 8-GPU runtime topology is stable at the reduced successful sequence/turn budget;
- the verifier reward remains the unchanged binary Endless reward.

The Task 09 recommendation `GO_FORMAL_MULTI_SEED` is accepted **only as readiness to prepare the formal experiment**. The pilot does not establish an efficacy advantage for Terminal-RLSD.

## 2. Correct interpretation of the pilot result

The observed three-update means were:

- baseline GRPO rollout success/reward: `0.2083`;
- GRPO + Terminal-RLSD rollout success/reward: `0.2083`.

This equality is neither evidence for nor against the research hypothesis. Three updates, one training seed, and three mixed tasks are far below the level needed for a statistical comparison.

The useful result from Task 09 is mechanistic:

> At a real non-degenerate Qwen3-8B operating point, Terminal-RLSD changes the policy-gradient advantages on action tokens while preserving the rollout/verifier path, and the resulting update is numerically executable.

That is exactly the prerequisite needed before spending compute on a formal comparison.

## 3. Why the three Task-09 mixed tasks cannot be the whole formal benchmark

The three selected tasks were discovered by screening the same base model with four rollouts per task. This is acceptable for locating an informative training operating point, but it creates two limitations if used alone for the final claim:

1. **selection variance** — four Bernoulli rollouts give a noisy estimate of task difficulty;
2. **selection bias** — choosing tasks because the base model happened to show mixed outcomes conditions the experiment on the screen result.

Additionally, Task 09 used only three selected tasks and duplicated one row to keep a four-way training batch populated. That is acceptable for a bounded pilot but is not acceptable as the formal task weighting scheme.

Therefore the formal experiment must first create and freeze a larger task pool.

## 4. Formal experiment scope

The first formal experiment will test the narrow hypothesis:

> Under the same Qwen3-8B checkpoint, binary Endless verifier reward, rollout budget, GRPO grouping, task schedule, and optimizer configuration, action-token Terminal-RLSD credit reweighting improves sample efficiency and/or final held-out task success relative to plain GRPO on medium-difficulty terminal tasks.

This is intentionally narrower than claiming universal terminal-agent improvement.

## 5. Frozen model/runtime decisions

Unless Task 10 finds a reproducibility blocker, the formal run must keep the accepted Task-09 stack:

- model: Qwen3-8B from the existing YWJ checkpoint path;
- SkyRL: `fc591709e31e215c0147db748cb03208bb1c9e8b`;
- Endless: `99f4c74b75faacf21e53d3dc01df170902e924cb`;
- Ray: `2.44.0`;
- Python: `3.12.x` accepted userspace environment;
- PyTorch/vLLM: the Task-09 working pinned runtime;
- user-space Apptainer/fakeroot path already validated;
- GRPO explicitly selected;
- `n_samples_per_prompt=4`;
- binary Endless verifier reward unchanged;
- multi-turn conversation mode enabled;
- formal training sequence budget: use the Task-09 successful reduced budget (`max_input_length=2048`, `max_turns=4`, `max_generate_length=256`) unless Task 10 merely records an exact equivalent resolved config;
- RLSD: `lambda=0.5`, reweight clip `0.2`, same-module no-grad teacher, action-only `loss_mask`.

Do not use the earlier OOM 4096/8/512 training configuration in the formal comparison.

## 6. Formal task-set design

Task 10 must expand screening before training.

### 6.1 Candidate pool

Use a deterministic, recorded sample of additional official Endless tasks that:

- are disjoint from the three Task-09 pilot tasks for held-out selection;
- build successfully in the accepted userspace runtime;
- have a valid unchanged verifier/reference solution path;
- do not have the known exact-permission/umask reference-verifier defect unless that defect is solved without changing verifier semantics.

### 6.2 Discovery screen

Screen enough additional tasks with Qwen3-8B to obtain a useful mixed-signal pool. Recommended initial target:

- at least 24 new valid tasks;
- 4 rollouts/task for discovery;
- same inference/task limits as the accepted screening harness.

### 6.3 Confirmation screen

For mixed candidates, run 4 additional base-model rollouts so selection is based on 8 total rollouts/task where practical.

A preferred confirmed mixed band is empirical base-model success in `[0.125, 0.875]`, with priority to `[0.25, 0.75]`.

### 6.4 Training pool target

Freeze **8 mixed-signal training tasks** if available.

Minimum acceptable formal training pool: **6 tasks**.

If fewer than 6 confirmed mixed tasks are available after the bounded expansion defined in Task 10, stop and report rather than silently broadening criteria after seeing treatment results.

The three Task-09 mixed tasks may be included in the training pool after the confirmation rule is applied, but they must not be the only tasks.

### 6.5 Held-out pool target

Freeze **8 disjoint verifier-valid held-out tasks** before any formal training result is inspected.

The held-out set may be difficulty-stratified using only the frozen base-model screening information. It must never use baseline-vs-RLSD training outcomes for selection.

No `oracle_guideline` is used during held-out evaluation. Evaluation is student-only.

## 7. Balanced training schedule

The formal training dataset must not duplicate one task merely to fill a batch.

Use at least four distinct task prompts per update. With an 8-task training pool, a simple balanced schedule is preferred:

- 4 distinct tasks/update;
- 4 rollouts/task;
- 16 trajectories/update;
- deterministic balanced rotation such that every task receives the same number of prompt exposures over the full run.

The exact schedule is generated and frozen before training and reused across conditions. It may vary by training seed if the seed controls a pre-generated permutation, but the baseline and RLSD member of a seed pair must use the exact same task schedule.

## 8. Formal multi-seed budget

Predeclare **5 training seeds**.

Recommended fixed seed list:

`[11, 23, 37, 53, 71]`

Task 10 may lock a different deterministic list only before formal training starts and must record it in the preregistration artifact.

Use **20 optimizer updates per condition per seed**.

Conditions:

1. plain GRPO baseline;
2. GRPO + Terminal-RLSD.

Total training conditions: `5 seeds × 2 methods = 10 runs`.

Both runs in a seed pair start from the exact same Qwen3-8B checkpoint and differ only in the Terminal-RLSD feature flag / required teacher path.

Do not tune lambda, clip, learning rate, task mix, rollout limits, or optimizer settings per condition.

## 9. Primary and secondary endpoints

The formal protocol must declare metrics before inspecting formal outcomes.

### Primary endpoint

**Final held-out task-averaged success rate after update 20.**

For each training run:

1. evaluate the final student checkpoint on the frozen held-out tasks;
2. use the same fixed evaluation rollout count and evaluation sampling settings for both conditions;
3. compute success rate per task first;
4. average task success rates so each held-out task has equal weight.

Recommended evaluation budget: `8 rollouts × 8 held-out tasks = 64` trajectories per final checkpoint.

### Secondary endpoints

- paired difference in final held-out success by training seed;
- training on-policy binary-reward AUC over updates 1–20;
- mean reward over the final 5 training updates;
- pass@4 / task success during training;
- fraction of homogeneous all-0/all-1 GRPO groups;
- gradient norm and nonzero-gradient update fraction;
- wall-clock time and trajectories consumed;
- RLSD-only diagnostics: delta magnitude, clipped-low/high ratios, reweighted-advantage magnitude, action-token ratio, teacher-forward time;
- optional medium-difficulty held-out stratum if frozen in advance.

Do not promote a secondary metric to the primary metric after outcomes are known.

## 10. Statistical reporting

Because training seeds are paired by initialization/config/task schedule, report the per-seed baseline/RLSD difference.

Required reporting:

- all five per-seed primary scores;
- mean and median paired difference;
- a 95% uncertainty interval from a paired hierarchical/bootstrap analysis over frozen seed/task evaluation cells;
- raw task-level held-out success values;
- no claim of statistical significance solely from a pooled trajectory-level binomial test that ignores seed/task clustering.

With only five seeds, uncertainty may remain wide. That is acceptable for a PoC; report it rather than overstating the result.

## 11. Sample-efficiency fairness

RLSD performs an extra teacher forward and is therefore expected to cost more wall-clock compute per optimizer update.

The primary algorithmic comparison is under **equal environment-trajectory / optimizer-update budget**, not equal wall-clock budget.

Also report wall-clock overhead separately so the tradeoff is visible.

Do not give RLSD more rollout trajectories, more updates, or an easier task schedule than baseline.

## 12. Evaluation isolation

Held-out evaluation must satisfy:

- no optimizer updates;
- no teacher forward needed;
- no oracle guideline in student prompt or metadata path used by generation;
- same checkpoint loading / sampling / container/verifier stack for both methods;
- fixed evaluation seeds/settings declared before formal outcomes are inspected.

## 13. Formal-run integrity rules

After preregistration/freeze:

- infrastructure crash/restart with the same config is allowed and must be logged;
- changing algorithmic hyperparameters invalidates the affected formal runs;
- changing task membership invalidates the formal comparison unless all conditions/seeds are restarted under the new frozen set;
- do not exclude a completed seed because its result is inconvenient;
- do not stop early because the observed effect looks positive or negative;
- no long formal run begins until Task 10 produces a frozen protocol/task manifest and Supervisor accepts it.

## 14. Weight stability safeguard

Task 09 observed large **unclipped** RLSD `weight_mean` on some updates even though the weight used by `A_hat` is clipped.

Formal instrumentation must retain at least:

- unclipped log-weight or safely bounded weight diagnostics;
- clipped-low/high ratios;
- nonfinite count before any `nan_to_num` handling;
- finite transformed-advantage assertion.

Do not change the RLSD formula merely because unclipped diagnostic values are large. Stop only on actual nonfinite/unstable training tensors according to a predeclared rule.

## 15. Next action

Do **not** launch the 5-seed formal training yet.

First execute:

`codex/10_FORMAL_PROTOCOL_AND_TASKSET_FREEZE.md`

Its purpose is to produce a preregistered, immutable task/seed/evaluation manifest and a final cost estimate. After Supervisor review, Task 11 will execute the formal multi-seed comparison.
