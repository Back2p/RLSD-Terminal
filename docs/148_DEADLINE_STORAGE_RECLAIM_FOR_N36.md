# Deadline Storage Reclaim — Preserve Current N36, Retire Historical Heavy Artifacts

Date: 2026-09-27

Status: AUTHORIZED STORAGE RECLAIM BEFORE REMAINING SEED17 TRAINING

## 0. Current storage math

Observed free space before this cleanup is approximately:

`1.268 TB`

Estimated remaining complete seed17 four-arm storage requirement:

`~279 GB`

Existing hard guard:

`free space >= 1.1 TB`

Without cleanup, projected free after the remaining run would be approximately:

`1.268 TB - 0.279 TB = 0.989 TB`

which violates the guard.

Therefore cleanup is REQUIRED before the remaining full quartet proceeds.

Target:

`POST_CLEANUP_FREE_BYTES >= 1,500,000,000,000`

This target gives useful margin above the bare minimum and is preferred over
piecemeal 100-GB cleanup.

## 1. Scientific preservation principle

The new N36 experiment is now the highest-priority scientific asset.

Historical Task14/15/16 and older Formal PoC artifacts do NOT need to retain
large model/checkpoint trees if:

- their scientific result is already committed to GitHub;
- compact evidence is committed;
- current N36 does not load from those weights/checkpoints;
- current runtime/source/SIF/model identity does not depend on the deletion
  candidate.

Exact old-weight replayability may be sacrificed.

Compact GitHub evidence must be retained.

## 2. NEVER delete

Protect unconditionally:

- current N36 execution root:
  `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926`
- exact current Qwen3-8B initialization:
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`
- current repo/source checkout needed by execution;
- active pinned SkyRL/Python runtime used by the N36 run;
- current train36 / DEV4 / DEV6 manifests and prepared data;
- current teacher-guideline manifest;
- current SIF/source/verifier assets referenced by train36/DEV4/DEV6;
- current row-alignment/runtime overlays used by the active run;
- any checkpoint/export already produced by the current seed17 quartet;
- current Batch0/1/2 compact screening evidence;
- blind manifests/identities;
- unrelated AgentWorld files/processes;
- other users' files.

## 3. Highest-priority historical reclaim candidates

Audit these exact historical roots first.

### Tier A — delete whole historical roots if they still exist and dependency gates pass

1. `/mnt/data/ywj/task16_hierarchical_gate_v1`
2. `/mnt/data/ywj/turn_credit_pilot_v1`
3. `/mnt/data/ywj/formal_poc_v1`
4. `/mnt/data/ywj/rlsd_reproduction_20260907/runs`

These roots were already approved as historical reclaimable assets under
Protocol 112, subject to a fresh current-dependency/process check.

Historical evidence states approximately:

- Task16 root: ~208.5 GB, including ~196.7 GB six final exports;
- historical RLSD `runs`: ~316.6 GB;
- `formal_poc_v1`: ~329.5 GB;
- `turn_credit_pilot_v1`: historically hundreds of GB, though prior cleanup
  may already have removed large subsets.

Actual current size is authoritative.

If a root no longer exists, record `ALREADY_ABSENT` and continue.

### Tier B — old Task16 material specifically

If the Task16 root cannot be deleted wholesale due to a narrow current
dependency, retain only the exact required dependency and delete the rest.

Task16 GitHub already preserves:

- final summary;
- result/analyzer output;
- evaluation manifests + exact evaluation JSON;
- final export metadata;
- six independent loadability records;
- training mechanism summary;
- task/protocol manifests;
- config hashes;
- training pool / blind identities;
- engineering recovery ledger.

Therefore these server-heavy Task16 items are NOT required for the current
N36 experiment unless a live config explicitly references them:

- six `update_5_final` Qwen3-8B export trees (~196.7 GB total historically);
- old Task16 generation candidate SIFs/build artifacts;
- old Task16 raw run scratch/checkpoints;
- old Task16 evaluation views/caches if materialized;
- unselected candidate directories.

Preserve compact logs/metrics only if cheap; do not preserve hundreds of GB
merely for exact replay.

## 4. Secondary reclaim candidates if target still not reached

If free space remains below 1.50 TB after Tier A:

Audit old project-owned, non-current:

- failed/aborted engineering gate directories;
- superseded current-week method-gate model exports/checkpoints that are NOT
  needed to resume the active run and whose compact failure evidence is sealed;
- stale Ray/vLLM/tmp/cache under old runtimes;
- old SIF/build intermediates not referenced by train36/DEV4/DEV6;
- historical RLSD/fourway smoke/qualification outputs.

For `fourway_20260908/runs`, do NOT delete the entire root blindly.

It historically mixes primary and smoke results. If additional space is
needed, first classify exact child directories. Delete only child runs whose
scientific result/evidence is already sealed and which are not dependencies of
current N36.

Do not touch primary fourway artifacts unless necessary to meet the 1.50 TB
target and a compact evidence seal exists.

## 5. Fresh per-path gates

Immediately before every deletion:

1. exact path under `/mnt/data/ywj`;
2. owned by current user;
3. record current exact byte size;
4. no live process cwd/open-file/map/command dependency;
5. not referenced by current N36 configs/manifests/prepared datasets;
6. not the exact Qwen3-8B base model;
7. not a current N36 checkpoint/export;
8. compact scientific evidence exists in GitHub for completed historical
   experiments.

If any gate fails, skip that path and continue to the next candidate.

## 6. Execution policy

This cleanup is AUTHORIZED.

Codex does not need to return for approval for every historical path satisfying
Sections 2–5.

For each deleted root:

- write one compact ledger entry BEFORE deletion;
- record path / size / role / dependency check / GitHub evidence;
- delete the exact path;
- record post-delete `df -B1 /mnt/data`;
- confirm current N36 process/runtime/model assets remain intact.

Avoid wildcard deletion above the exact audited root.

## 7. Stop target

Stop historical cleanup when:

`free_bytes >= 1,500,000,000,000`

Do not keep deleting merely because more historical data is available.

If free space remains below 1.50 TB after all clearly safe Tier A/B candidates,
produce a ranked list of next candidates and continue under Tier 4 only as
needed.

Absolute minimum to resume remaining full seed17 training:

`free_bytes >= 1,500,000,000,000`

for this deadline plan.

This temporarily supersedes the weaker 1.1-TB launch threshold because the
remaining run itself is projected to consume ~279 GB.

## 8. Post-cleanup integrity

Before resuming training verify:

- exact Qwen3-8B exists;
- current N36 repo/config/manifests hashes unchanged;
- current prepared train36/DEV4/DEV6 files unchanged;
- current SIF/source dependencies resolve;
- active SkyRL runtime still imports;
- existing current-method checkpoints/exports still exist;
- no unrelated process was killed;
- free >=1.50 TB.

Record:

`N36_DEADLINE_STORAGE_RECLAIM_PASS_1P5TB`

Then resume Protocol 147 automatically.

## 9. Reporting

The deletion ledger should explicitly state:

"Historical exact-weight replayability was intentionally reduced in order to
preserve sufficient storage headroom for the newer, stricter N36 controlled
experiment. Historical scientific conclusions remain auditable through
committed compact evidence."

Do not present deleted historical weights as still available.
