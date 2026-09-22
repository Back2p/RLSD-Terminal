# CURRENT TASK — Formal v2.3 Storage Audit and Cleanup Plan Only

> Supervisor protocol:
> `docs/111_FORMAL_V23_STORAGE_AUDIT_AND_CLEANUP_PLAN_PROTOCOL.md`
>
> Protocol commit:
> `90e46ca738db82788c1d2aeb86852281d2576f67`

## Status

Formal main training remains CLOSED.

Do not start screening, benchmark, training, critic, teacher, or evaluation.

## Execute only

Perform the read-only storage audit and cleanup planning required by Protocol
111.

Required outputs include:

- fresh /mnt/data free-space snapshot;
- top storage consumers under /mnt/data/ywj;
- current Formal-v2.3 preserve manifest;
- exact deletion candidate paths;
- historical-root canonicalization plan where current assets still depend on
  old roots;
- active-process/open-file dependency audit;
- projected reclaimed bytes and projected post-cleanup free space.

## Important

No deletion is authorized in this task.

Do not:

- rm/unlink/rmdir;
- prune caches;
- stop the old AgentWorld tmux process;
- kill any process;
- move/copy scientific assets yet;
- start H8 screening;
- run DEV benchmark;
- start formal training.

## Final status

Return exactly one of:

- STORAGE_PLAN_READY_FOR_SUPERVISOR_REVIEW
- STORAGE_AUDIT_BLOCKED

Then STOP.

The Supervisor will explicitly approve deletion/canonicalization paths in the
next protocol.
