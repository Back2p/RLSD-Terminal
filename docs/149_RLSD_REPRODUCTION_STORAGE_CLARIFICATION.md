# Deadline Storage Reclaim — RLSD Reproduction Root Clarification

Date: 2026-09-27

Status: CORRECTION / PRIORITY CLARIFICATION FOR PROTOCOL 148

## 0. Correction

Historical storage evidence shows that the large
`/mnt/data/ywj/rlsd_reproduction_20260907` footprint was dominated by old run
outputs, not current source/runtime.

Historical measured sizes:

- `rlsd_reproduction_20260907/runs`: ~316.565 GB
- `rlsd_reproduction_20260907/fourway_20260908/runs`: ~1.458 TB
- whole `rlsd_reproduction_20260907`: ~1.821 TB

Thus approximately 1.775 TB was historical run material.

The 2026-09-22 cleanup actually removed:

- `formal_poc_v1`
- `task16_hierarchical_gate_v1`
- `turn_credit_pilot_v1`

and STOPPED after free space reached ~1.515 TB.

It did NOT remove the two RLSD historical run trees above.

Therefore the immediate reclaim plan should target the RLSD historical run
trees first, not already-deleted historical roots.

## 1. Current N36 assets to preserve

Do not delete a parent root blindly.

Preserve any exact file/subtree under `rlsd_reproduction_20260907` that a
fresh dependency check proves is still required by the current N36 execution,
including only if actually referenced:

- source code imported by current launch;
- Python environment used by current launch;
- runtime/helper binaries;
- current task source/SIF/verifier assets;
- current manifests/configs;
- current checkpoints/exports.

The authoritative current N36 execution root remains:

`/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926`

The current Qwen3-8B remains outside the RLSD reproduction root:

`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`

The active runtime previously recorded for the Monday experiment is also a
separate root:

`/mnt/data/ywj/rlsd_terminal_runtime08`

Fresh runtime/dependency evidence is authoritative.

## 2. First deletion candidate — historical /runs

Immediately audit:

`/mnt/data/ywj/rlsd_reproduction_20260907/runs`

This exact root was already authorized for historical cleanup by Protocol 112
but was not reached because the earlier cleanup stopped after hitting its free
space target.

If fresh checks confirm:

- owned by current user;
- no current N36 config/path reference;
- no live open-file/cwd/process dependency;
- it contains historical smoke/bootstrap/sync/intermediate run outputs;

then delete the entire exact `.../runs` root.

Before deletion preserve only a compact one-level run-name/size ledger plus
existing GitHub scientific evidence. Do not hash hundreds of GB of obsolete
weights.

Expected historical reclaim: ~316.6 GB.

Given current free ~1.268 TB, this deletion alone is expected to bring free to
roughly ~1.585 TB, sufficient to resume the projected ~279 GB remaining seed17
work while staying above the 1.1 TB final guard.

Use actual current measurements.

## 3. Second candidate — fourway historical runs

Do not touch this unless:

- the historical `.../runs` root is absent/smaller than expected; or
- free remains below 1.50 TB after deleting it; or
- the user explicitly wants additional long-term reclaim after the seed17
  result pack.

Candidate:

`/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs`

Historical size: ~1.458 TB.

This is old mixed experimental output (primary/stopped/smoke/qualification
runs), not the current N36 execution tree.

For the present project priority, exact historical fourway weight replay is
not required. If additional space is needed, after a compact one-level
run-name/size/result-evidence seal and a fresh no-current-dependency check, the
historical run outputs may be retired.

Prefer deleting exact child run directories first if a small subset provides
enough space. If the user/project chooses to retain only current-experiment
essentials, the entire `fourway_20260908/runs` output tree may be deleted
after those gates. Do not delete the parent source/code tree blindly.

## 4. Immediate execution rule

Current priority:

1. audit exact current size of `rlsd_reproduction_20260907/runs`;
2. if safe, delete it;
3. re-measure free space;
4. if free >=1.50 TB, STOP cleanup and resume Protocol 147 immediately;
5. only audit/delete fourway outputs if still needed.

Do not waste deadline time performing a full 1.458-TB fourway evidence audit if
the ~316-GB historical runs cleanup already restores sufficient headroom.

## 5. What is truly non-deletable

The non-deletable boundary is dependency-based, not root-name-based.

Only assets required by the current N36 execution or unrelated live projects
must remain.

Old run checkpoints/exports are not protected merely because they live under
`rlsd_reproduction_20260907`.
