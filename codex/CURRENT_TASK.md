# CURRENT TASK — One-Shot Full Storage Reclaim, Then Resume Deadline N36

> Deadline autonomous execution:
> `docs/147_DEADLINE_AUTONOMOUS_EXECUTION_AND_CONTEXT_HEADROOM.md`
>
> One-shot storage reclaim:
> `docs/150_ONE_SHOT_FULL_STORAGE_RECLAIM.md`
>
> Reclaim protocol commit:
> `cd759e8402a8863297e50c95825e25a22797ac7c`

## Policy override

The previous incremental strategy ("delete until 1.5 TB, stop, resume") is
superseded.

Do ONE comprehensive cleanup now.

Do not ask Supervisor for per-path approval when an exact path satisfies the
frozen preserve/dependency rules.

## A. Freeze the true preserve set first

Build an exact preserve manifest from CURRENT and NEAR-TERM dependencies.

PRESERVE_CURRENT:

- /mnt/data/ywj/formal_v23_monday_n36_pilot_20260926
- all current seed17 checkpoints/exports already produced
- current train36 / DEV4 / DEV6 prepared data/manifests
- current teacher/critic/row-alignment assets required to finish the run
- exact current Qwen3-8B:
  /mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B
- current task source/SIF/verifier assets actually referenced by frozen data
- current repo/source checkout
- active current SkyRL/Python runtime, including rlsd_terminal_runtime08 if
  actually imported
- current Apptainer/fakeroot helper only if active task execution requires it

PRESERVE_NEAR_TERM only if actually materialized/referenced:

- DEV6 requirements
- Terminal-Bench code/data/container assets
- an explicitly planned stronger teacher model if already present
- generic current runtime/code needed to swap teacher models

Do NOT preserve unrelated historical models/runs because they "might be useful".

Keep small GitHub protocols/manifests/results/hashes.

## B. One-shot inventory

Run:

- df -B1 /mnt/data
- du -x -B1 -d 1 /mnt/data/ywj
- recurse to depth 2/3 for every user-owned path >=5 GB

Classify every large path:

- PRESERVE_CURRENT
- PRESERVE_NEAR_TERM
- DELETE_HISTORICAL
- UNRELATED_DO_NOT_TOUCH
- UNKNOWN_BLOCK_THIS_PATH_ONLY

One UNKNOWN path must not block deletion of other proven historical paths.

## C. Historical RLSD roots are primary deletion candidates

Audit and, if dependency gates pass, delete WHOLE exact roots:

1. /mnt/data/ywj/rlsd_reproduction_20260907/runs
   - historical ~316.6 GB

2. /mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs
   - historical ~1.458 TB

Exact old-weight replayability is not required.

Before deletion, preserve only compact one-level child name/size/role ledger.
Do not hash hundreds of GB of old safetensors.

Do NOT retain old "primary" fourway weights solely because they were once
canonical.

## D. Clean all other proven historical large paths in the same pass

For every other user-owned >=5 GB path outside the preserve set, delete if it
is proven to be:

- old checkpoint/export tree
- historical smoke/bootstrap/qualification run
- failed/aborted old experiment
- old rollout/provenance/evaluation raw tree already summarized in GitHub
- obsolete SIF/build/materialization tree
- stale cache/tmp not needed by active runtime
- obsolete model copy not required by current/near-term plans

Use exact audited paths, not unsafe broad parent wildcards.

## E. Per-path safety gates

Immediately before deletion require:

- path under /mnt/data/ywj
- current-user ownership
- exact byte size recorded
- no live cwd/open-file/map/process dependency
- no current N36 config/manifest dependency
- no DEV6/Terminal-Bench/stronger-teacher near-term dependency

Do not touch unrelated AgentWorld/other-user assets.

## F. Do NOT stop at 1.5 TB

Continue the one-shot cleanup until all proven DELETE_HISTORICAL large roots
from this inventory are retired.

Then record:

- final df
- final top-level du
- total reclaimed bytes
- exact preserve footprint
- deleted exact paths

Status:

`N36_ONE_SHOT_STORAGE_RECLAIM_PASS`

## G. Integrity then resume automatically

Verify:

- current Qwen3-8B
- current N36 execution root
- current seed17 checkpoints/exports
- train36/DEV4/DEV6 identities
- current source/SIF/verifier dependencies
- active runtime import
- repo state
- preserved Terminal-Bench/teacher assets if applicable

Then immediately resume Protocol 147.

Execution priority:

1. finish remaining method-gate certification if any
2. complete full seed17 N36 quartet
3. validate final exports / compact metrics
4. controlled comparison result pack
5. DEV6
6. Terminal-Bench after internal pilot seal

Do not return to Supervisor for ordinary storage/runtime engineering once this
preserve manifest is frozen.
