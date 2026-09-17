# Task 16 Amendment 005: pre-update hierarchical IPC-path recovery

Date: 2026-09-17

## Status

Append-only engineering recovery. No scientific protocol amendment.

## Incident

The fresh `hierarchical / seed 17` launch stopped before the first optimizer
update. vLLM 0.9.2 attempted to bind a ZMQ IPC socket below the deep
run-local `TMPDIR` and rejected the path because Linux `AF_UNIX` paths are
limited to 107 bytes. No optimizer update, training reward, checkpoint
resume, or blind-task evaluation was produced by this attempt.

The failed attempt is recorded in the server-side Task 16 engineering ledger
as `INVALID_PREUPDATE_HIERARCHICAL17_ZMQ_IPC_PATH_ATTEMPT` and is excluded
from formal results.

## Recovery

The launcher now sets `TMPDIR`, `TMP`, and `TEMP` to the per-run short root
`/mnt/data/ywj/t16_<condition>_<seed>/tmp`, while retaining run-local logs,
metrics, exports, and caches under the Task 16 run directory. The short root
is inside `YWJ` and is distinct for each condition/seed.

No task, seed, schedule, estimator parameter, teacher guideline, model
initialization, optimizer setting, evaluation task, or analysis rule changed.
The failed attempt will not be resumed; the next hierarchical seed-17 run
must start from the frozen original Qwen3-8B initialization with zero
optimizer updates.

## Required pre-update checks

- launcher hash recorded after this amendment;
- runtime configuration hash unchanged;
- fresh run directory with no checkpoint reuse;
- `optimizer_updates=0` before launch;
- blind evaluation remains `0/144`.
