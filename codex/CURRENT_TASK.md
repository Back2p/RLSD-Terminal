# CURRENT TASK — Resolve Stale Historical Processes and Finish Cleanup

> Supervisor protocol:
> `docs/113_FORMAL_V23_PROCESS_RESOLUTION_CLEANUP_PROTOCOL.md`
>
> Protocol commit:
> `e60ff58c9f4dce1b16e7607e8ecf049fcb592137`

## Status

Formal-v2.3 training/screening remains CLOSED.

Current free space is approximately 778.6 GB.

## Execute only

1. Seal the previous cleanup result/ledger.
2. Audit every blocking process for:
   - formal_poc_v1
   - task16_hierarchical_gate_v1
   - turn_credit_pilot_v1
3. Classify each process tree as:
   - STALE_HISTORICAL_RLSD_SAFE_TO_STOP
   - ACTIVE_OR_AMBIGUOUS_DO_NOT_STOP
4. Only for the first category, terminate exact project-owned stale process
   trees using targeted SIGTERM then bounded SIGKILL if necessary.
5. Re-run deletion gates.
6. Delete only the three already-approved historical roots that become safe.
7. Re-run Formal-v2.3 integrity checks.
8. STOP.

## Never touch

- AgentWorld process tree
- fourway_20260908/runs
- current Qwen3-8B
- current Formal-v2.3 SIF/source/runtime
- /mnt/data/ywj/models
- other users/system paths

No broad pkill/killall/pattern kill.

## Target

Expected final free space is roughly 1.5 TB.

Then return one of:

- FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB
- FORMAL_V23_STORAGE_CLEANUP_PASS_1TB_NEEDS_REVIEW
- FORMAL_V23_STORAGE_CLEANUP_INSUFFICIENT

Do not begin screening automatically.
