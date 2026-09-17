# Task 16 storage cleanup plan

Status: APPROVED PROJECT-LOCAL CLEANUP PLAN, WRITTEN BEFORE DELETION

Resolved YWJ root: `/mnt/data/ywj`

This plan targets only four completed Task-14/15 run-local optimizer
checkpoint trees. All are owned by `ywj:ywj`, are below the YWJ root, and are
not used by any running process. Each run retains its final HF exports,
metrics, logs, evaluation evidence, resolved config, and compact audit
reports. The checkpoint trees contain resumable optimizer/trainer state that
is superseded for the already-completed runs and is not needed for the
Task-16 scientific freeze.

| Exact path | Recorded size (bytes) | Action | Retained record |
|---|---:|---|---|
| `/mnt/data/ywj/turn_credit_pilot_v1/runs/baseline/seed_29/checkpoints` | 98,291,806,208 | delete | `runs/.../exports`, metrics, logs, Task-14 report/evidence |
| `/mnt/data/ywj/turn_credit_pilot_v1/runs/hindsight/seed_13/checkpoints` | 98,291,806,208 | delete | `runs/.../exports`, metrics, logs, Task-14 report/evidence |
| `/mnt/data/ywj/turn_credit_pilot_v1/runs/hindsight/seed_29/checkpoints` | 98,291,806,208 | delete | `runs/.../exports`, metrics, logs, Task-14 report/evidence |
| `/mnt/data/ywj/turn_credit_pilot_v1/runs/nll_turn/seed_29/checkpoints` | 98,291,806,208 | delete | `runs/.../exports`, metrics, logs, Task-14 report/evidence |

Expected reclaim: `393,167,224,832` bytes. No Task-16 task directory, blind
identity, frozen manifest/config/guideline/schedule, original Qwen3-8B model,
Formal-v1 export/evidence, Task-14 final export/evidence, or Task-15 source
artifact is in this deletion set.

The cleanup is storage recovery only. It does not change any training seed,
task, schedule, estimator, endpoint, or analysis rule. Optimizer updates must
remain `0` and evaluation must remain `0/144`.
