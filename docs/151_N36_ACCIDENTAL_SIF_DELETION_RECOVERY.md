# Formal v2.3 Monday Pilot — Accidental SIF Deletion Recovery

Date: 2026-09-27

Status: HARD RECOVERY GATE; ALL STORAGE DELETION IS STOPPED

## 0. Incident state

A one-shot storage cleanup removed runtime SIF files still referenced by the frozen N36 training manifest.

Observed incident state:

- TRAIN36 SIFs missing: 14
- TRAIN36 SIFs still present: 22
- DEV4 SIFs still present: 4/4
- replay86 symlinks: 86/86 broken
- no byte-identical copy of the 14 missing SIFs found in the current visible filesystem search
- no mounted backup volume is visible
- snapshot/LVM inspection requiring sudo is not currently available
- HINDSIGHT seed17 launch failed on missing SIF before any completed rollout:
  - model generation request attempts: 16
  - completed rollouts: 0
  - critic calls: 0
  - optimizer updates: 0
- GRPO seed17: 9/9 updates completed before incident
- PURE_RLSD seed17: 9/9 updates completed before incident; final export and loadability passed
- HINDSIGHT_RLSD: not started

This HINDSIGHT failure is infrastructure/environment loss, not reward zero.

## 1. Immediate stop

From this commit onward:

- NO MORE DELETION
- NO training
- NO evaluation
- NO HINDSIGHT retry
- NO manifest/hash rewrite to hide the incident
- NO replacement task substitution

until one of the recovery branches below completes.

Preserve all current GRPO/PURE_RLSD outputs and the failed HINDSIGHT attempt.

## 2. Scientific invariant

The four-arm controlled comparison requires a common environment identity.

Acceptable continuation without rerunning GRPO/PURE_RLSD requires the missing 14 SIFs to be restored or reproduced with the EXACT frozen SHA256 values from the N36 manifest.

If rebuilt SIF bytes differ from the frozen hashes, HINDSIGHT/HINDSIGHT_RLSD must not simply continue and be compared as a strict same-environment experiment against the already completed GRPO/PURE_RLSD runs.

## 3. Branch A — exact original recovery

Time-box exact-file recovery work to at most 60 minutes of active engineering effort, and run independent checks in parallel where possible.

Check, without mutating current experiment assets:

- server filesystem for exact SHA256 matches, not only filename/size;
- old relay/archive/build/output roots;
- Docker/OCI image/archive caches that may contain the exact build input;
- deleted-open file descriptors if any remain;
- user-accessible snapshots/backups;
- external backup locations already configured for this project.

Also record filesystem type / mount identity read-only.

If an administrator can expose a pre-cleanup snapshot quickly, recover only the 14 exact SIF files and verify all 14 frozen SHA256 values.

PASS status:
N36_ORIGINAL_SIF_14_OF_14_EXACT_RECOVERY_PASS

Then:

- restore the exact canonical paths/symlink chain;
- verify all 36 TRAIN36 SIF hashes + 4 DEV4 hashes;
- rerun model-free reset/pristine/reference/final verifier checks on the 14 recovered SIFs;
- resume HINDSIGHT from a completely fresh arm initialization;
- keep completed GRPO/PURE_RLSD results.

## 4. Branch B — deterministic byte-identical rebuild probe

If exact backup recovery is unavailable, DO NOT immediately rebuild all 14.

First reconstruct the ORIGINAL build/import command and build provenance from the frozen qualification evidence/logs.

Requirements:

- exact frozen source tree for the selected probe task matches its task-tree SHA256;
- exact source commit/dataset revision;
- exact container definition / Dockerfile;
- exact base-image identity if recorded;
- exact Apptainer/import tool version;
- exact build/import mode and runtime helper identity.

Choose the first missing N36 task in frozen pilot order as the probe:
task_000000_c2722f4e

Its frozen SIF identity is:

- SHA256: 33599abea92806b1d08059174f102f48c803ec4ce7cbea04922864465a1c251d
- bytes: 110669824
- frozen source-tree SHA256: 178e82300acfd0f0b9a16d6d152f8fc6706d6a3fdc70ba27bfb2c58c5da2703a

Build ONE replacement in a new recovery directory.

Do not overwrite the canonical missing path yet.

If probe SHA256 and byte size match the frozen values exactly:

SIF_BYTE_REBUILD_PROBE_PASS

Then rebuild all 14 missing SIFs using the identical process.

Require 14/14 exact frozen SHA256 matches.

If 14/14 match:

N36_SIF_14_OF_14_BYTE_IDENTICAL_REBUILD_PASS

Then restore canonical paths/symlinks, re-run model-free qualification on all 14, verify all 36 TRAIN36 + DEV4 identities, and resume HINDSIGHT fresh.

This path preserves the already-completed GRPO/PURE_RLSD comparability.

## 5. Branch C — rebuilt SIF differs from frozen bytes

If the first deterministic rebuild probe does NOT match the original frozen SHA256:

STOP treating byte-identical recovery as feasible.

Record:
N36_SIF_BYTE_IDENTICAL_RECOVERY_FAILED

Do not rewrite the old manifest hashes.

At this point two scientifically valid fallback designs are available.

### C1. Full N36 refreeze and rerun all four arms

- rebuild all 14 missing SIFs from exact frozen sources;
- preserve the 22 surviving original SIFs;
- model-free qualify all 36 under one current runtime contract;
- freeze a NEW environment manifest/version with the new hashes;
- reinitialize Qwen3-8B and rerun ALL FOUR arms under that exact same new environment set.

The pre-incident GRPO/PURE_RLSD runs become PRE_AMENDMENT_NONCOMPARABLE_ENGINEERING_RESULTS.

They may be reported as completed runs but not mixed into the new four-arm comparison.

### C2. Deadline emergency common-survivor subset

If C1 cannot fit the reporting deadline, construct a NEW controlled subset using ONLY surviving original SIFs.

Rules:

- selection uses only SIF survival + pre-existing frozen task order/family labels, NEVER model rewards;
- freeze the subset before any new arm training;
- use the exact same subset for ALL four methods;
- reinitialize all four methods from exact Qwen3-8B;
- do not compare old N36 GRPO/PURE_RLSD endpoints against new subset HINDSIGHT/HINDSIGHT_RLSD as if controlled.

Prefer a task count divisible by 4 to preserve the 4-tasks/update schedule.
Use the largest scientifically reasonable deterministic subset from the 22 surviving TRAIN36 SIFs, subject to the deadline and family coverage.

This fallback must be labeled:
PRELIMINARY_POST_INCIDENT_COMMON_ENVIRONMENT_PILOT

It is weaker than the original N36 design but remains an actual controlled four-arm experiment.

## 6. Forbidden shortcut

The following shortcut is NOT authorized:

- rebuild 14 SIFs with new hashes;
- run only HINDSIGHT/HINDSIGHT_RLSD;
- compare them directly against the old GRPO/PURE_RLSD runs as a strict controlled four-arm result.

That would confound method with environment artifact identity.

A separate descriptive comparison could be shown in an appendix, clearly labeled non-controlled, but it cannot be the primary result.

## 7. Cleanup postmortem hardening

Before any future deletion protocol is allowed, deletion dependency analysis must resolve:

- manifest paths;
- Parquet embedded paths;
- symlink chains and symlink targets;
- runtime configs;
- current checkpoint metadata;
- source/SIF/verifier references.

For each preserved runtime asset require:

- path exists;
- symlink target resolves;
- expected hash matches.

A path is deletable only after reverse dependency closure is empty.

## 8. Deadline execution policy

Run Branch A and Branch B probe in parallel where practical.

Do not spend multiple hours waiting passively for an admin snapshot.

After at most 60 minutes of active exact-recovery work:

- if exact bytes are recovered/reproduced, continue original N36;
- otherwise immediately choose Branch C.

For the deadline, prefer a scientifically controlled smaller/common experiment over an apparently complete but confounded four-arm comparison.
