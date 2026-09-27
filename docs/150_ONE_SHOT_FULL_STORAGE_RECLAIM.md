# One-Shot Full Storage Reclaim — Keep Only Current and Near-Term Assets

Date: 2026-09-27

Status: SUPERSEDES THE INCREMENTAL 1.5-TB STOP STRATEGY IN PROTOCOLS 148/149

## 0. Goal

Do not perform another "delete just enough, train, stop again, delete again"
cycle.

Perform ONE comprehensive storage cleanup now.

The cleanup objective is NOT a specific minimum free-space threshold.

The objective is:

> retain only assets needed for the current N36 experiment and the immediate
> next research steps (DEV6, Terminal-Bench, and a future stronger-teacher
> variant), plus small GitHub audit records; retire historical heavy artifacts
> that are not inputs to those workflows.

The server is working storage, not an archive of every historical model weight.

## 1. Scientific policy

Historical exact-weight replayability is no longer a storage requirement.

The current controlled N36 experiment supersedes earlier exploratory evidence
for future method development.

Old experiments may retain compact GitHub records, but their server-side:

- optimizer checkpoints;
- HF final exports;
- raw rollout trees;
- raw provenance/logs;
- old SIF/build trees;
- old smoke/qualification outputs;
- temporary runtimes/caches;

may be deleted when they are not dependencies of the current or immediate
future workflows.

Do not delete GitHub history merely to save disk: it is tiny and useful.

## 2. Define the PRESERVE set first

Before deleting, construct an exact preserve manifest from CURRENT dependencies,
not from historical importance.

### A. Current N36 experiment — PRESERVE

Preserve:

- `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926`
- every current seed17 checkpoint/export already produced there;
- current train36 / DEV4 / DEV6 prepared data and manifests;
- current critic/teacher/row-alignment evidence needed to finish the run;
- current task source/SIF/verifier assets actually referenced by the frozen
  train36/DEV4/DEV6 manifests;
- exact current Qwen3-8B:
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`
- active current runtime imported by launchers, including
  `/mnt/data/ywj/rlsd_terminal_runtime08` if still active;
- active current repository/source checkout and project-owned overlays;
- fakeroot/Apptainer helper/runtime only if the current task environments still
  need them.

### B. Immediate next steps — PRESERVE if actually materialized/referenced

Preserve only exact assets needed for:

1. frozen DEV6 evaluation;
2. Terminal-Bench validation;
3. a future stronger-teacher experiment using the SAME student/train pipeline.

This means:

- Terminal-Bench code/data/container assets, if already downloaded and planned;
- a stronger teacher model, ONLY if an actual current project path already
  exists and is explicitly planned;
- generic current code/runtime required to swap teacher models.

Do NOT preserve unrelated old models merely because they might someday be
useful. They can be re-downloaded.

### C. Small project records — PRESERVE

Preserve compact repository/GitHub evidence:

- protocols;
- manifests;
- result summaries;
- hashes;
- small evaluation JSON;
- small analyzer outputs.

These are negligible compared with model/checkpoint storage.

## 3. Delete historical RLSD-Terminal heavy outputs comprehensively

After the preserve manifest is frozen, delete all user-owned RLSD-Terminal
historical heavy artifacts that are outside it.

### Priority root 1

`/mnt/data/ywj/rlsd_reproduction_20260907/runs`

Historical size: ~316.6 GB.

This is old smoke/bootstrap/sync/intermediate output.

If no CURRENT dependency exists, delete the whole exact root.

### Priority root 2

`/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs`

Historical size: ~1.458 TB.

This contains old primary/stopped/smoke/qualification/transfer outputs from the
earlier fourway line.

For the present project policy, exact replay of these old weights is NOT
required.

If no CURRENT/NEXT-STEP dependency exists, delete the whole exact
`fourway_20260908/runs` root after preserving a compact child-name/size/result
ledger.

Do NOT retain old final weights solely because an old experiment called them
"primary".

### Other historical children under rlsd_reproduction_20260907

Audit every child >=5 GB.

Delete if it is:

- historical run output;
- old checkpoint/export;
- old candidate/materialization output;
- obsolete SIF/build tree;
- failed/aborted engineering output;
- raw historical evidence already summarized in GitHub;
- stale cache/tmp that is not used by the active runtime.

Preserve only actual current/future dependencies.

## 4. Audit the rest of /mnt/data/ywj once

Run a one-shot top-level and second-level inventory for all user-owned paths
>=5 GB under `/mnt/data/ywj`.

Classify each into exactly:

- `PRESERVE_CURRENT`
- `PRESERVE_NEAR_TERM`
- `DELETE_HISTORICAL`
- `UNRELATED_DO_NOT_TOUCH`
- `UNKNOWN_BLOCK_THIS_PATH_ONLY`

Do not stop the whole cleanup because one path is UNKNOWN.

Continue deleting other proven historical paths.

Candidate categories to remove:

- obsolete historical model copies;
- old failed/smoke experiment roots;
- old checkpoints/final exports;
- raw old rollout/evaluation/provenance trees;
- old SIF/build/materialization trees not referenced by current manifests;
- old user caches not used by active environments.

## 5. Deletion safety

For every exact deletion root:

- must be under `/mnt/data/ywj`;
- must be owned by current user;
- record exact bytes before deletion;
- no current process has cwd/open-file/map dependency;
- no current N36 config/manifest references it;
- no DEV6/Terminal-Bench/stronger-teacher near-term plan references it.

Use exact roots/child paths, not a broad wildcard above mixed content.

Do not kill unrelated AgentWorld processes.

## 6. Compact irreversible-deletion ledger

Before deleting each historical root, record only:

- exact path;
- size;
- one-level child names and sizes;
- experiment label;
- reason for retirement;
- statement that exact-weight replayability is intentionally discarded;
- current dependency check;
- near-term dependency check.

Do NOT spend deadline time hashing hundreds of GB of old safetensors.

Existing GitHub reports/results are sufficient historical record.

## 7. Cleanup completion criterion

Do NOT stop just because free space crosses 1.5 TB.

Continue until all proven `DELETE_HISTORICAL` large roots in the one-shot
inventory are removed.

Then record:

- final `df -B1 /mnt/data`;
- final `du -x -B1 -d 1 /mnt/data/ywj`;
- preserved current/near-term footprint;
- total reclaimed bytes.

Desired outcome is substantial multi-hundred-GB / TB headroom so current N36,
DEV6, Terminal-Bench, and a future stronger-teacher run do not need another
storage interruption.

## 8. Post-cleanup integrity

Before resuming model work verify:

- current Qwen3-8B hashes/path;
- current N36 execution root;
- existing current seed17 checkpoints/exports;
- train36/DEV4/DEV6 identities;
- current source/SIF/verifier dependencies;
- active SkyRL/Python runtime import;
- repository state;
- Terminal-Bench assets if preserved;
- no unrelated project process was affected.

Record:

`N36_ONE_SHOT_STORAGE_RECLAIM_PASS`

## 9. Resume immediately

After PASS, resume Protocol 147 without Supervisor approval.

Priority:

1. finish remaining method-gate work if any;
2. full seed17 N36 quartet;
3. final export/loadability/compact metrics;
4. controlled comparison result pack;
5. DEV6;
6. Terminal-Bench after the internal pilot is sealed.

Do not perform another storage cleanup cycle unless the current experiment
itself creates unexpectedly large new artifacts.
