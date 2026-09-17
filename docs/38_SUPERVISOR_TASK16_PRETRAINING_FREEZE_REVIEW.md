# Supervisor review — Task 16 pre-training freeze

Date: 2026-09-17

## Decision

Scientific/data freeze: **PASS**.

Training authorization: **BLOCKED_BY_STORAGE_HEADROOM**.

The recovered training pool satisfies the frozen mixed-task rule with four confirmed tasks:

- `task_000000_8f0f80f8` — 3/8
- `task_000000_c29fe900` — 3/8
- `task_000000_23614fef` — 5/8
- `task_000000_4f4cab71` — 5/8

The six blind primary evaluation identities remain untouched. Training seeds `[17,41]`, five-update schedule, analyzer, resolved configs, teacher-only guideline manifest, and semantic `update_5_final` rules are frozen before any optimizer update.

## Storage issue

The current freeze estimates:

- six final exports: `196,673,888,256` bytes
- worst-case run scratch: `8,000,000,000` bytes
- evaluation/log scratch: `4,000,000,000` bytes
- stated safety margin: `4,000,000,000` bytes
- total reservation: `212,673,888,256` bytes
- observed free space: `213,723,570,176` bytes

Residual headroom is only about **1.05 GB**. This is not an operationally safe pass for a six-run 8B experiment given filesystem overhead, transient export files, caches, logs, and known prior disk-full incidents.

Before the first optimizer update, require **at least 40 GB residual free space above the full frozen reservation**. Therefore the launch gate is:

```text
free_bytes >= 212,673,888,256 + 40,000,000,000
          >= 252,673,888,256 bytes
```

The storage recovery must not change scientific settings, task identities, seeds, task schedule, teacher guidelines, analyzer, endpoint, or evaluation set.

## Allowed storage recovery

Only project-owned `/mnt/data/ywj` artifacts may be considered. Prefer deletion of reproducible caches, temporary build directories, stale duplicate exports/checkpoints, superseded screening SIFs, and failed-run scratch whose scientific evidence/hashes are already preserved.

Before deleting anything:

1. produce a read-only size inventory;
2. identify exact candidate paths and why each is reproducible/redundant;
3. preserve hashes/compact evidence needed for prior completed experiments;
4. do not touch blind tasks, current Task-16 frozen manifests/configs, current model initialization, active processes, other users' data, or canonical evidence required to audit Formal v1 / Task 14 / Task 15;
5. record pre/post free bytes and exact deleted paths.

No optimizer update is authorized until this storage gate passes.
