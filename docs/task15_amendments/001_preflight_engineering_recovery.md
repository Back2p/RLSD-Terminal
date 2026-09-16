# Task 15 Engineering Amendment 001 — Preflight Runtime Recovery

Status: append-only engineering record; no scientific protocol change

## Scope

This amendment records runtime fixes made before any Task-15 optimizer update
or primary evaluation trajectory. The initial preregistration remains unchanged.

## Recoveries

1. Ray temporary root was shortened to `/mnt/data/ywj/t15ray` after the first
   launch failed because the Unix socket path exceeded the 107-byte limit.
2. The existing Endless upstream source under
   `/mnt/data/ywj/rlsd_terminal_runtime08/tmp/endless-terminals-upstream` was
   added to the worker `PYTHONPATH` after the second launch failed before
   rollout import with `ModuleNotFoundError: generator`.
3. The smoke orchestration worker was assigned one GPU so its post-lifecycle
   HF teacher forward could run after student and critic vLLM engines were
   released. The student/critic placement group, model, task IDs, seed and
   estimator parameters were unchanged.
4. Turn provenance was extended before the final smoke to persist the critic
   score, normalized critic z, transformed `A_turn`, fallback flag, and all
   token-level evidence fields. This is an observability completion, not an
   estimator or training change.

## Evidence boundary

The first two failures happened before real rollout. The third attempt loaded
the real student/critic engines but failed before teacher forward because the
orchestration worker had no CUDA device. No optimizer update occurred in any
attempt. The subsequent smoke passed with `optimizer_updates=0`.

Implementation commits: `c4fd69d`, `84994d1`, `1aeaabb`, plus the final
provenance completion commit recorded with this amendment.

This record does not authorize training, evaluation, task selection by reward,
or any change to the Task-15 scientific endpoint.
