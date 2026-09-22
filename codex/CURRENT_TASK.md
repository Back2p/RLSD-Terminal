# CURRENT TASK — Formal v2.3 Approved Historical Storage Cleanup

> Supervisor protocol:
> `docs/112_FORMAL_V23_STORAGE_CLEANUP_AUTHORIZATION.md`
>
> Protocol commit:
> `1f0e42dcba576a97f8f040e7ab4909d817a8da93`

## Status

Formal main training remains CLOSED.

Do not start screening, benchmark, training, critic, teacher, or evaluation.

## First

Seal/push the already-completed read-only Protocol-111 storage audit.

Then execute ONLY the bounded historical cleanup authorized by Protocol 112.

## Approved deletion roots

After all per-path dependency/ownership gates pass:

1. `/mnt/data/ywj/formal_poc_v1`
2. `/mnt/data/ywj/task16_hierarchical_gate_v1`
3. `/mnt/data/ywj/turn_credit_pilot_v1`
4. `/mnt/data/ywj/rlsd_reproduction_20260907/runs`

Record a compact irreversible-deletion ledger before deleting each root.

## Explicitly forbidden

Do NOT delete or modify:

- `/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs`
- current Qwen3-8B
- current Formal-v2.3 SIF/source/runtime assets
- r2 bundle/runtime
- current Python/SkyRL runtime
- /mnt/data/ywj/models
- AgentWorld
- other users/system paths

Do not kill any unrelated process.

## Target

Expected post-cleanup free space is approximately 1.5 TB.

Use actual df values.

Final status:

- FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB
- FORMAL_V23_STORAGE_CLEANUP_PASS_1TB_NEEDS_REVIEW
- FORMAL_V23_STORAGE_CLEANUP_INSUFFICIENT

Then STOP.

Do not begin H8 screening automatically.
