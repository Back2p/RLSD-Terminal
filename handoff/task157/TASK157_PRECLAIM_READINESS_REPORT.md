# Task157 Preclaim Readiness Report

## Decision

**Read-only preclaim readiness: `PRECLAIM_PASS`. CPU Canary execution: `NOT RUN` and not authorized by this task.** The final Task157 execution code is frozen at `cf56d26e4710e91e32ccd963f9c924d1e54593a1`. No Claim, `RUN_STARTED`, consumption marker, formal run root, Docker container, pytest run, reward, model load, or GPU use was created by Task157.

This pass means the requested no-consumption identity, historical-state, fixed-server regression, and Docker inventory gates passed. It does not mean a real Docker Canary completed. The current Task157 CLI intentionally exposes only `--preflight-only`; there is no Task157 launch command in this frozen code. Do not substitute Task153/155 runners or guess a `--run-once` option. A separately reviewed execution entry and explicit Supervisor authorization are required before any Canary launch.

## Frozen identity and server evidence

- Repository branch: `codex/task157-preclaim-readiness`
- Execution commit: `cf56d26e4710e91e32ccd963f9c924d1e54593a1`
- Server: `lh4090-node031`; Python `3.12.14`
- Remote checkout: `/mnt/data/ywj/task157_engineering_preclaim_20261023/checkout`; exact commit, clean working tree
- Task: index 134, `task_000000_f592bd63`
- Frozen task tree SHA256: `354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245`
- Frozen Task132 image: `sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334` (`linux/amd64`, 182,215,002 bytes)
- Frozen pytest dependency tree SHA256: `ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443`
- Task157 formal parent, `canary-001` run root, and `TASK157_CPU_CANARY_CONSUMED.json`: absent before and after the read-only preflight.
- Task152/153/155/157 ownership-labelled residual container counts: all zero. No container was started or removed.

The server preflight reports `/var/lib/docker` free space of 51,001,651,200 bytes (about 47.5 GiB), above the 44 GiB warning threshold (47,244,640,256 bytes) and the 40 GiB hard floor (42,949,672,960 bytes). This is a point-in-time read-only observation, not a reservation or quota.

## What was actually tested

The fixed server interpreter ran 41 tests across Task150, Task153, Task154, Task155, Task156, and Task157: **41 passed, 0 failed, 0 skipped**. The final run used the frozen Task157 commit above. A separate invocation initially ran outside the repository working directory and failed module discovery before loading the suite; that diagnostic is preserved separately and is not counted as a test failure or pass.

Task157 regression coverage calls the production identity binder with four identities—Stage0A `source_commit`, actual checkout SHA, authorization execution commit, and final receipt execution commit. Each mismatch is rejected before the run-root or marker exists. The synthetic path also uses production Stage0A/TermiGen initialization, Task150 Capture create/open/readback/finalize, Task154 reward bridge validation, and Task157 receipt seal/validate/readback. Inference, action/observation, and verifier evidence in that test are explicit CPU fixtures; this is not Docker or pytest evidence.

The server `--preflight-only` path additionally checked the exact clean checkout, frozen source and dependency identities, Task150 temporary Capture readback/removal, Stage0A initialization without issuing inference, Task154 reward contract, frozen Docker image/platform, Docker root space, labelled-container inventory, and read-only Task153/155 historical snapshots. The historical snapshot remained `READ_ONLY_AUDIT_PASS`; its exact contents and hashes are retained in `evidence/TASK157_HISTORY_INVARIANCE.json`.

No Docker `run`, `build`, `pull`, cleanup, Reference execution, frozen pytest execution, Verifier reward, Claim, or Task151 preliminary slot was involved in Task157.

## Pre-consumption identity contract

The production check requires these four commit identities to match exactly:

1. Stage0A extras `source_commit`.
2. The actual clean checkout SHA.
3. The independently validated Task157 authorization record's `execution_commit`.
4. The final receipt's `execution_commit`.

The Task150 Capture identity remains exactly its existing 11-field contract; it does not gain `execution_commit`. Execution and authorization identities are carried in separate run/receipt metadata. Fault-injection tests alter each of the four values in turn and verify rejection while no Task157 run path or consumption marker is created.

## Invocation and resource boundary

The only currently implemented command is read-only readiness verification:

```bash
cd /mnt/data/ywj/task157_engineering_preclaim_20261023/checkout
PYTHONDONTWRITEBYTECODE=1 /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python -B -m handoff.task157.runtime.task157_canary_runner \
  --execution-commit cf56d26e4710e91e32ccd963f9c924d1e54593a1 \
  --preflight-only
```

This command does not start a container and cannot be treated as the CPU Canary launch command. A future separately authorized executor must preserve the Task157 run ID and one-shot boundary and enforce: CPU-only, 1 CPU, 2 GiB RAM, 256 PIDs, `network=none`, no GPU, no privileged mode, no Docker socket, no Reference mount, and no build/pull. Keep at least 40 GiB free on the Docker root; stop before crossing the 44 GiB warning line. Do not clean shared Docker assets.

## Closeout recommendation

Accept the no-consumption preclaim package as `PRECLAIM_PASS`, while keeping the real Canary at `NOT RUN / NOT AUTHORIZED`. Before a later execution review, add or designate a separately versioned Task157 run-once executor, test its consumption boundary and production closeout path without invoking Docker, bind it to a new execution commit, and repeat the fixed-server gates. Then request the explicit one-time CPU-only Docker authorization. GPU/model work remains outside scope.

## Debugging note

The first fixed-server test invocation was issued from the engineering parent rather than the checkout and failed with `ModuleNotFoundError: handoff` before tests were imported. Root cause: invocation working directory, not project code. We preserved that log, corrected the working directory, and reran the exact suite on the frozen commit; the corrected run passed 41/41. This regression reinforces that the working directory is part of the executable test contract.
