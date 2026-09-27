# CURRENT TASK — Reclaim RLSD Historical Runs First, Then Resume N36 Deadline Execution

> Deadline autonomous execution:
> `docs/147_DEADLINE_AUTONOMOUS_EXECUTION_AND_CONTEXT_HEADROOM.md`
>
> Storage clarification:
> `docs/149_RLSD_REPRODUCTION_STORAGE_CLARIFICATION.md`
>
> Clarification commit:
> `dc4c6c5f1d91db07d57b502f76bb53fdaccea45f`

## Correction to cleanup priority

Historical storage evidence shows:

- `/mnt/data/ywj/rlsd_reproduction_20260907/runs` was ~316.565 GB
- `/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs` was ~1.458 TB
- whole `rlsd_reproduction_20260907` was ~1.821 TB

The 2026-09-22 cleanup already deleted:

- formal_poc_v1
- task16_hierarchical_gate_v1
- turn_credit_pilot_v1

It stopped after reaching its free-space target and did NOT delete the RLSD
historical run roots.

Therefore do NOT spend time looking for already-deleted Task16/Formal-PoC
roots first.

## Execute now

1. Read-only audit exact current size of:
   `/mnt/data/ywj/rlsd_reproduction_20260907/runs`

2. Before deletion verify:
   - owner is current user
   - no live open-file/cwd/map/process dependency
   - no current N36 config/manifest/source/SIF/runtime/model/checkpoint reference
   - contents are historical smoke/bootstrap/sync/intermediate run outputs

3. Preserve a compact one-level run-name + size + role ledger.

4. If gates pass, DELETE the exact historical root:
   `/mnt/data/ywj/rlsd_reproduction_20260907/runs`

5. Re-run:
   `df -B1 /mnt/data`

6. If available bytes >= 1,500,000,000,000:
   record
   `N36_DEADLINE_STORAGE_RECLAIM_PASS_1P5TB`
   and immediately resume Protocol 147 execution.

## Fourway only if still needed

If free remains <1.50 TB, then audit:

`/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs`

Historical size ~1.458 TB.

This is historical output, not the current N36 execution tree.

Current project policy allows sacrificing exact old fourway weight replay if:

- compact one-level evidence/result inventory is sealed
- no current N36 dependency exists
- no live process dependency exists

Delete only as much exact child-run material as needed to exceed 1.50 TB.
If preserving only current-experiment essentials is desired and dependency
gates pass, the whole exact `fourway_20260908/runs` output tree may be retired.

Do NOT delete the parent `rlsd_reproduction_20260907` blindly.

## Preserve current experiment

Never delete:

- `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926`
- current seed17 checkpoints/exports
- `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`
- active current runtime, including `/mnt/data/ywj/rlsd_terminal_runtime08`
  if still imported
- current train36/DEV4/DEV6 prepared data/manifests
- current teacher guidelines
- current referenced task source/SIF/verifier assets
- current repo
- blind identities/manifests
- unrelated AgentWorld/other-user assets

## After storage PASS

Resume autonomous deadline execution immediately:

1. complete any remaining method-gate certification
2. complete full seed17 N36 quartet
3. validate final exports and compact metrics
4. create controlled comparison result pack
5. DEV6 if time remains

Do not wait for Supervisor after storage PASS.
