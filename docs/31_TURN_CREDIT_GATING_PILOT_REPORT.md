# Task 14 — Turn-Credit Gating Pilot Report

Status: complete; bounded gating pilot only
Date: 2026-09-16

## Outcome

All six training runs completed five optimizer updates, and all six final
checkpoints completed the frozen student-only evaluation: `96/96` trajectories
across four fresh evaluation tasks and four fixed evaluation seeds. No critic,
oracle, or optimizer update was used during evaluation.

Decision: `PROMOTE_HINDSIGHT_TURN`

This is a mechanism-gating decision, not a statistically significant result
and not a formal-v2 claim.

## Frozen protocol and data identity

- Protocol freeze commit: `cc3802aecd9f6de314577aa3248b353e5b1dbf7f`
- Endless revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Schedule SHA256: `319b3a41b2e419cb373baac27887faa41d2c5df39693062bd116692d46a6be5e`
- Candidate manifest SHA256: `3b108da0f0c64a8d49f205d5c1a7768e71d0524479d1f40459bb39d4701ab411`
- Verifier-result SHA256: `5eaaeeb418f60e53e88ffcbc4fb7b46cc219d7a9e2fac3c009e4bc90021711ed`
- Training tasks: `16b932f9`, `376ab767`, `3a4762bc`, `5bd12beb`
- Evaluation tasks: `211ac7bf`, `23852d09`, `3b9d29c0`, `3caa6434`
- Evaluation seeds: `[101, 103, 107, 109]`

The evaluation task set was screened during task selection. It is therefore a
fresh gating set, not a clean blind held-out set.

## Arms

Candidate A (`GRPO`) is the unchanged episode-level baseline: one normalized
GRPO advantage is broadcast to every action turn. NLL-turn and Hindsight-turn
apply the frozen bounded turn transform from the protocol; Terminal-RLSD token
refinement is not included in this pilot.

## Training runs and mechanism validity

| arm | seed 13 | seed 29 | reward AUC mean | final-two-update reward mean |
|---|---:|---:|---:|---:|
| GRPO | 5/5 updates | 5/5 updates | 1.21875 | 0.25000 |
| NLL-turn | 5/5 updates | 5/5 updates | 0.78125 | 0.21875 |
| Hindsight-turn | 5/5 updates | 5/5 updates | 1.21875 | 0.31250 |

All runs passed action-span ownership. Hindsight had zero critic fallbacks and
zero invalid-ratio on all ten updates, with nontrivial turn variation on every
update. Its mean changed-action-token fraction was approximately `0.655`
(seed 13: `0.645`; seed 29: `0.664`). NLL-turn showed nontrivial variation as
well; one seed-29 update had zero gradient because its group was homogeneous.
The successful runs had five optimizer updates and nonzero gradient on every
update except that one NLL seed-29 zero-signal update.

## Primary evaluation endpoint

Final-checkpoint task-averaged success rate, paired by training seed:

| training seed | GRPO | NLL-turn | Hindsight-turn |
|---:|---:|---:|---:|
| 13 | 43.75% | 37.50% | 43.75% |
| 29 | 12.50% | 25.00% | 31.25% |
| mean | 28.125% | 31.250% | 37.500% |

Paired mean delta versus GRPO:

- NLL-turn: `+3.125 pp` (`−6.25 pp`, `+12.50 pp` by seed)
- Hindsight-turn: `+9.375 pp` (`0.00 pp`, `+18.75 pp` by seed)

The Hindsight direction is compatible across seeds: one seed is neutral and
the other improves. NLL-turn has conflicting seed directions. Task-averaged
success over the two seeds was:

| task | GRPO | NLL-turn | Hindsight-turn |
|---|---:|---:|---:|
| `211ac7bf` | 12.5% | 12.5% | 0.0% |
| `23852d09` | 25.0% | 25.0% | 50.0% |
| `3b9d29c0` | 75.0% | 87.5% | 100.0% |
| `3caa6434` | 0.0% | 0.0% | 0.0% |

The task-level pattern is mixed and the evaluation set is small; it does not
support a generalization or superiority claim.

## Evaluation integrity

All six result JSONs report `PASS`, `16` trajectories, fixed evaluation seeds,
`optimizer_updates=0`, `critic_used=false`, and `oracle_used=false`. Every
evaluation compatibility view reported config-diff-only-architecture and
weight-identity PASS. The shared canonical/evaluation config hashes were:

- canonical config: `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8`
- evaluation config: `ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393`

The early baseline/seed-13 and NLL/seed-13 evaluations used their
`global_step_6` final-save exports; the other four evaluations used
`global_step_5`. Training logs confirm five completed policy updates for all
six runs. The step-6 exports are retained as final-save artifacts, but the
corresponding lightweight checkpoint metadata for those two cleaned runs is no
longer available for an independent post-hoc inspection.

## Engineering recoveries and limitations

The pilot retained the following pre-outcome engineering recoveries: uniform
FSDP2 gradient checkpointing after a pre-update backward OOM; sequential
student/critic vLLM lifetime after concurrent KV-cache allocation failed;
guided JSON decoding for the frozen critic schema; and the critic input-capacity
correction from `2176` to `4224` without changing prompt content. These changed
runtime feasibility only and were applied before successful Arm-C updates.

The evaluator also emitted the known vLLM 0.9.2 teardown warning about a missing
`_model_update_group`; cleanup caught it and all six evaluations still returned
`PASS`. Shared-storage weight loading made the second evaluation wave slow, but
it completed without a disk-space failure.

Mean successful training-step time was approximately `1011.6 s` for GRPO,
`1079.6 s` for NLL-turn (`+6.7%`), and `1725.9 s` for Hindsight-turn
(`+70.6%`). The latter reflects the sequential frozen-critic lifecycle and is
the main engineering cost of the promoted arm.

For strict reproducibility ordering, the six evaluation JSONs were first
checked read-only for completeness while diagnosing the running jobs; the
deterministic analysis script was then created and run over those artifacts.
No result-dependent task, seed, estimator, schedule, or endpoint change was
made. Formal-v2 preregistration should enforce script commit before any result
file is opened.

Hindsight-turn is substantially slower in this sequential implementation than
GRPO because it loads a separate frozen critic after rollout. This pilot
therefore promotes the credit signal for a focused next pilot, not the current
runtime topology as production-ready.

## Reproducibility artifact

The deterministic analyzer is
`scripts/analyze_turn_credit_pilot.py`. It consumes only the six compact
evaluation JSONs and six training logs; weights, SIFs, caches, and raw
conversations are not committed.

No formal-v2 claim is made by this report.
