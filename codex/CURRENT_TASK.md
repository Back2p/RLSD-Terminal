# CURRENT TASK — Reclaim Historical Storage, Then Resume Deadline N36 Execution

> Deadline autonomous execution:
> `docs/147_DEADLINE_AUTONOMOUS_EXECUTION_AND_CONTEXT_HEADROOM.md`
>
> Deadline storage reclaim:
> `docs/148_DEADLINE_STORAGE_RECLAIM_FOR_N36.md`
>
> Storage reclaim protocol commit:
> `cc941e8a6b12521b95bf5678394b70fd141e7d5d`

## Current storage state

Observed current free space is approximately:

`1.268 TB`

Estimated remaining complete seed17 four-arm storage requirement:

`~279 GB`

Existing free-space guard is 1.1 TB.

Without cleanup, projected free after the remaining run is approximately
0.989 TB, which is not acceptable.

Before resuming remaining full seed17 training, reclaim historical storage
until:

`free_bytes >= 1,500,000,000,000`

## Execute now — read-only audit then authorized deletion

Audit exact current sizes/dependencies for these historical roots first:

1. `/mnt/data/ywj/task16_hierarchical_gate_v1`
2. `/mnt/data/ywj/turn_credit_pilot_v1`
3. `/mnt/data/ywj/formal_poc_v1`
4. `/mnt/data/ywj/rlsd_reproduction_20260907/runs`

These historical roots are authorized for deletion if fresh gates prove:

- current user ownership
- no live process/open-file/cwd/map dependency
- no current N36 config/manifest/runtime/source/SIF/model dependency
- compact scientific result evidence exists in GitHub

If a root is already absent, record ALREADY_ABSENT.

Do not ask Supervisor for per-path approval after these gates pass.

## Task16-specific policy

Task16 scientific conclusions are already compactly archived in GitHub.

If no current dependency exists, its old server-only heavy model artifacts may
be deleted, including the six historical final Qwen3-8B exports.

Exact old-weight replayability is NOT required for the current deadline.

Preserve GitHub compact evidence.

## Never delete

- current `formal_v23_monday_n36_pilot_20260926` execution root
- current seed17 checkpoints/exports
- exact current Qwen3-8B base model
- current repo
- active current SkyRL/Python/runtime overlays
- train36/DEV4/DEV6 prepared data/manifests
- current teacher guidelines
- current referenced SIF/source/verifier assets
- blind identities/manifests
- unrelated AgentWorld
- other users' files

## If Tier-A cleanup is insufficient

Audit exact child paths for:

- obsolete failed/aborted historical engineering runs
- superseded old checkpoints/exports
- stale old Ray/vLLM/cache/tmp
- unreferenced old SIF/build intermediates
- old fourway smoke/qualification runs

Do NOT delete the entire fourway root blindly.

Delete only exact children with sealed compact evidence and no current N36
dependency, and only until free reaches 1.50 TB.

## Per-delete ledger

Before each delete record:

- exact path
- exact bytes
- ownership
- scientific role
- GitHub compact evidence
- process dependency check
- current N36 dependency check

After each delete record fresh df.

Do not use broad parent wildcards.

## Resume condition

Once:

`free_bytes >= 1,500,000,000,000`

run post-cleanup integrity checks and record:

`N36_DEADLINE_STORAGE_RECLAIM_PASS_1P5TB`

Then immediately resume Protocol 147.

Execution priority after cleanup remains:

1. finish any remaining method-gate certification
2. complete seed17 N36 quartet
3. validate final exports / metrics
4. controlled comparison pack
5. DEV6 if time remains

No Batch3, blind, extra seeds, or Terminal-Bench before the Monday result pack.

## Hard rules

- cleanup is engineering/storage work; no model calls required
- do not delete current N36 assets
- do not delete exact Qwen3-8B base
- do not delete a path with unresolved current dependency
- do not kill unrelated processes
- historical old-weight replayability may be sacrificed when compact evidence is sealed
- stop cleanup at 1.50 TB free; do not over-clean for its own sake
