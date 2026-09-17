# Task 16 Hierarchical Gating Pilot Report

## Executive result

Task 16 completed successfully as a bounded mechanism-gating pilot. All six
training runs reached exactly five optimizer updates, all six final exports
passed an independent loadability smoke, and all 144 pre-registered blind
evaluation trajectories completed with zero optimizer updates.

The frozen analyzer gives the decision label:

```text
PROMOTE_HIERARCHICAL
```

This is a promotion to the next validation stage only. It is not a claim of
statistical significance or a formal-v2 result.

## Frozen protocol

- Arms: GRPO baseline, Hindsight-turn, Hindsight-turn + RLSD token refinement.
- Fresh paired training seeds: `17`, `41`.
- Training budget: five optimizer updates per run; four frozen training tasks
  and four rollouts per update.
- Blind evaluation tasks were identity-reserved before reward screening and
  were not touched until all six runs and loadability gates passed.
- Evaluation seeds: `211`, `223`, `227`, `229`.
- Evaluation was student-only: no critic, teacher, guideline/oracle, or
  optimizer update.
- Hierarchical token refinement used `sign(A_turn)`; teacher target IDs matched
  student response IDs.

The frozen analyzer was committed and preflighted before the first evaluation
trajectory. Its final output is retained on the server at
`evaluation/task16_analyzer_output.json` with SHA256
`b443bf774f07084f4a5c6e26879c8c14231d664c60589a485967acacd869afaa`.

## Primary endpoint

Final-checkpoint task-averaged success rate, paired by training seed:

| Arm | Seed 17 | Seed 41 | Mean |
|---|---:|---:|---:|
| GRPO | 37.50% | 37.50% | 37.50% |
| Hindsight-turn | 37.50% | 50.00% | 43.75% |
| Hierarchical | 41.67% | 54.17% | 47.92% |

Frozen pairwise comparisons:

| Comparison | Seed 17 | Seed 41 | Mean |
|---|---:|---:|---:|
| Hindsight − GRPO | 0.00 pp | +12.50 pp | +6.25 pp |
| Hierarchical − Hindsight | +4.17 pp | +4.17 pp | +4.17 pp |
| Hierarchical − GRPO | +4.17 pp | +16.67 pp | +10.42 pp |

The primary incremental comparison is directionally compatible on both fresh
seeds. In raw trajectory counts, Hierarchical has 23/48 successes versus
Hindsight's 21/48; this is a small pilot signal, not a definitive effect.

## Task-level result

Values below are averaged over the two training seeds for each blind task:

| Blind task | GRPO | Hindsight | Hierarchical |
|---|---:|---:|---:|
| `3486180d` | 87.50% | 87.50% | 87.50% |
| `3edeb64e` | 0.00% | 0.00% | 0.00% |
| `5e17151b` | 0.00% | 0.00% | 0.00% |
| `8e562345` | 37.50% | 75.00% | 62.50% |
| `9fdb2890` | 75.00% | 37.50% | 37.50% |
| `d7c3f57d` | 25.00% | 62.50% | 100.00% |

The task breakdown is mixed: the hierarchical arm gains strongly on
`d7c3f57d`, is below Hindsight on `8e562345`, and does not move the two floor
tasks. This is consistent with a gating signal, not with a broad generalization
claim.

## Mechanism and training diagnostics

- All six runs passed action-span ownership checks.
- Hindsight and Hierarchical runs showed nontrivial turn variation throughout
  training.
- Hierarchical runs used `token_sign_source=A_turn` throughout and recorded
  `teacher_target_ids_equal_student=true`.
- Mean changed action-token fraction across five updates was 43.88% for
  seed 17 and 54.03% for seed 41; the final-update values were 27.49% and
  47.89% respectively. The refinement was therefore not an identity/no-op.
- Hindsight had zero critic fallback and zero invalid ratio in both runs.
  Hierarchical seed 17 had zero fallback; hierarchical seed 41 had one
  fallback in update 1 and a maximum invalid ratio of 6.25%, followed by zero
  fallback in later updates. This is recorded as a bounded runtime/estimator
  diagnostic rather than hidden.
- Final raw gradient norms were nonzero for all six runs. The final values
  were 0.6647 and 1.2497 for GRPO, 0.9825 and 0.9975 for Hindsight, and
  0.6363 and 1.0221 for Hierarchical (seeds 17 and 41 respectively).
- Mean training raw reward over the five updates was:
  - GRPO: 0.7750 / 0.7500;
  - Hindsight: 0.7125 / 0.7000;
  - Hierarchical: 0.7750 / 0.7375.

These training diagnostics are secondary and were not used to alter the frozen
endpoint or decision rule.

## Integrity and runtime record

- Training: 6/6 valid runs, each with `completed_optimizer_updates = 5` and
  `policy_update_steps = 5`.
- Loadability: 6/6 independent CPU Transformers load/forward/greedy-generation
  gates passed with `Qwen3ForCausalLM`.
- Evaluation: 6/6 result files PASS, 24 trajectories each, 144/144 total;
  every result has `optimizer_updates=0`, `critic_used=false`, and
  `oracle_used=false`.
- The canonical `update_5_final` exports were preserved. Superseded
  `global_step_6` teardown exports were removed only after verification; no
  scientific final export, metrics, hash evidence, or blind task was deleted.
- The runtime analyzer/runner mismatch was corrected before the first blind
  reward rollout and recorded append-only. Known post-rollout vLLM cleanup
  warnings and pre-update Ray reference-count recoveries did not change any
  scientific setting or resume a checkpoint.
- The original append-only recovery ledger was retained byte-for-byte. A
  non-destructive normalized 25-record JSONL view was also generated under
  `runtime/engineering_recovery_ledger.normalized_20260917.jsonl` for audit
  tooling after validating the serialized record boundaries.
- All operations remained under the user's YWJ directory tree; no sudo,
  system configuration change, or other-user process/file modification was
  used.

## Boundary of the conclusion

`PROMOTE_HIERARCHICAL` means the trajectory-to-turn-to-token combination is
worth testing in a larger, clean formal protocol. It does not establish that
Hierarchical is statistically better than Hindsight, does not validate a
formal-v2 endpoint, and does not justify changing seeds, tasks, coefficients,
or the frozen analysis after observing these results.

```text
Task 16 hierarchical gating pilot complete.
Overall: PASS
Runs: 6/6
Loadability gates: 6/6
Evaluation: 144/144
Decision: PROMOTE_HIERARCHICAL
Formal-v2 claim made: NO
```
