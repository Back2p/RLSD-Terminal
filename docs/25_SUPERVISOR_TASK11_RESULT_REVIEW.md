# Supervisor Review — Task 11 Formal Multi-Seed Terminal-RLSD PoC

Date: 2026-09-16
Reviewed commit: `964877503a84d8dcbe9a5136625a0d3f303abf00`

## Verdict

Task 11 is accepted as a complete, protocol-valid formal PoC execution.

The experiment does **not** support the preregistered directional hypothesis that Terminal-RLSD improves the update-20 held-out task-averaged success rate over plain GRPO under this frozen setting.

Primary result:

- baseline mean: 35.31%
- Terminal-RLSD mean: 30.94%
- paired mean difference (RLSD - baseline): -4.375 percentage points
- paired hierarchical bootstrap 95% CI: [-14.375, +3.438] percentage points

The interval includes zero. Therefore the supported statement is **no positive improvement demonstrated**. The point estimate is negative, but this five-seed PoC does not establish a general harmful effect either.

## Integrity assessment

Accepted:

- 10/10 training runs completed 20/20 updates;
- 640/640 held-out trajectories completed;
- task set, seeds, schedules, primary endpoint and frozen analysis were unchanged;
- inference metadata compatibility recovery preserved weights exactly and passed config-diff, weight-identity, Transformers-equivalence and vLLM synthetic-load gates;
- the monitoring-only partial reward-log exposure did not trigger any scientific decision or protocol change.

The negative result should therefore not be dismissed as an obvious runtime or export artifact.

## Secondary evidence

The secondary metrics do not show a compensating sample-efficiency advantage:

- mean training reward AUC: baseline ~6.55, RLSD ~6.38;
- mean final-five-update reward: baseline ~45.25%, RLSD ~41.75%;
- mean wall-clock: baseline ~3915 s/run, RLSD ~4213 s/run, roughly +7.6% overhead.

Thus the current evidence is not "held-out worse but training clearly faster/better". Both training and final held-out summaries fail to show a consistent benefit.

## Task-level structure of the held-out result

The paired held-out differences are highly concentrated by task.

Across the five seeds, average RLSD-minus-baseline differences are approximately:

- `task_000000_090b53a5`: 0 pp
- `task_000000_0acea65f`: 0 pp
- `task_000000_188c3217`: 0 pp
- `task_000000_285a29d3`: 0 pp
- `task_000000_283f8836`: +2.5 pp
- `task_000000_325e2f23`: -2.5 pp
- `task_000000_3bda8695`: -12.5 pp
- `task_000000_511e8746`: -22.5 pp

The four preregistered harder tasks contribute essentially no method separation. Most of the negative point estimate comes from already-solvable / boundary tasks, especially `3bda8695` and `511e8746`.

This does **not** invalidate the frozen primary endpoint, but it suggests an important mechanistic question: Terminal-RLSD may be failing to create useful credit where tasks are hard, while perturbing behavior on tasks the base / GRPO policy can already solve.

## Current mechanistic hypotheses — not conclusions

### H1. Token-level teacher likelihood gap is not causal action credit

Terminal-RLSD uses a privileged teacher to score the exact student-generated response and converts teacher-vs-student token likelihood differences into action-token reweighting. In a terminal environment, however, success often depends on selecting the right turn-level action after observing environment state. A token likelihood gap may reflect command wording or teacher-conditioned preference rather than the causal contribution of a turn to eventual success.

### H2. The abstract oracle improves teacher knowledge but may not produce calibrated credit

The teacher-only guidelines are close to task-level solution plans. They can make the same policy prefer solution-consistent tokens, but they do not by themselves prove that the resulting per-token likelihood ratio is a calibrated estimator of long-horizon contribution.

### H3. RLSD signal may be weak or saturated after clipping

The formal transform uses lambda=0.5 and clip range=0.2, giving an effective multiplier bounded to [0.9, 1.1]. Prior pilots also observed large *unclipped* weights on some updates. If many tokens saturate, the useful structure of teacher/student delta may collapse into a coarse capped perturbation; if few tokens move materially, the signal may instead be too weak. Formal logs should distinguish these cases.

### H4. Pure token credit may need a turn-level prior

The current extension broadcasts a trajectory-level GRPO advantage over action tokens and then refines it with RLSD. A more natural long-horizon decomposition may be hierarchical:

`trajectory outcome -> turn/action credit -> token refinement`

This is now a stronger research hypothesis than simply repeating the same Terminal-RLSD protocol with more seeds.

### H5. The PoC regime is statistically and task-distribution limited

Only six training tasks, eight held-out tasks and five seeds were used. Four held-out tasks were effectively floor tasks for both conditions. This makes the estimate noisy and reduces endpoint sensitivity. This is a limitation, but it does not explain away the fact that the current point estimate and training AUC both fail to favor RLSD.

## Decision

Do **not** immediately:

- add more seeds to the same v1 protocol;
- tune lambda / clip after seeing the result;
- replace held-out tasks post hoc;
- claim Terminal-RLSD is harmful in general;
- claim success based on mechanism diagnostics alone.

Next step should be a bounded post-hoc mechanistic diagnosis using existing Task 11 artifacts only. No new formal training should start until that diagnosis determines whether a scientifically distinct v2 experiment is justified.

Recommended diagnosis questions:

1. Does teacher/student delta discriminate successful vs failed trajectories / turns?
2. How often do raw weights saturate at the clip bounds, and where in the trajectory?
3. Is reweighting concentrated on semantically meaningful action tokens or mostly command syntax / boilerplate?
4. Does RLSD improve or degrade gradient quality / magnitude conditional on mixed-signal groups?
5. Is the effect different by task difficulty and turn position?
6. Are negative seeds associated with stronger clipping / larger delta / specific tasks?
7. Would a turn-level or hierarchical credit mechanism address the observed failure mode more directly?

The next experiment, if any, should be preregistered as a separate protocol (`formal-poc-v2`) and motivated by this diagnosis rather than by outcome-driven hyperparameter tuning.
