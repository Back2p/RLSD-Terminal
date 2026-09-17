# Task 16 engineering amendment 006 — analyzer and blind-runner sync

Status: APPEND-ONLY ENGINEERING RECOVERY BEFORE BLIND EVALUATION

No Task-16 blind evaluation trajectory existed when this amendment was made;
the blind-evaluation count remains `0/144`. No training outcome was used to
choose or modify a scientific setting.

## Finding

The server runtime copy of `scripts/analyze_task15_hierarchical_pilot.py` was
the older Task-14 analyzer with seeds `[13, 29]`, while the frozen Task-16
analyzer in the repository is the correct `[17, 41]` version. The existing
student-only rollout runner also enforced the older four-task/16-trajectory
shape and therefore could not execute the frozen six-task Task-16 evaluation.

## Recovery

- Synchronize the server runtime analyzer to the already-committed frozen
  analyzer; no analyzer logic is changed.
- Add `scripts/run_task16_blind_eval.py`, a thin wrapper around the existing
  student-only runner. It changes only the cardinality contract to six frozen
  blind tasks and 24 trajectories per checkpoint; it keeps the existing
  tokenizer, vLLM, sampling, verifier, and student-only path unchanged.
- The Task-16 evaluation seeds remain exactly `[211, 223, 227, 229]`.
- Teacher, critic, oracle, guideline, and optimizer remain disabled during
  evaluation.

## Scientific boundary

This is a runtime/evaluation orchestration correction discovered before the
first blind reward rollout. It does not alter tasks, seeds, checkpoints,
sampling parameters, endpoint, comparison labels, or the committed analyzer.
