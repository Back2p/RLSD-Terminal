# Formal v2.3 — Storage Audit and Cleanup Plan Only

Date: 2026-09-22

## Purpose

This task is a read-only storage audit and cleanup planning task only.

It is a sub-gate of:

`docs/110_FORMAL_V23_PRETRAINING_READINESS_PROTOCOL.md`

No file or directory deletion is authorized by this task.

Do not start screening, benchmark, training, critic, teacher, or evaluation.

---

## 1. Scope

Audit only user-owned/project-relevant paths under:

`/mnt/data/ywj`

Do not modify:

- other users' files;
- system/global paths;
- unrelated AgentWorld assets;
- active-process files;
- current Formal-v2.3 scientific assets.

The old AgentWorld tmux process must not be stopped or modified.

---

## 2. Current baseline

Record fresh read-only evidence:

- `df -B1 /mnt/data`
- `du -x -B1 -d 1 /mnt/data/ywj`
- for every top-level directory >5 GB, recurse to depth 2 or 3;
- ownership;
- modification time;
- inode count where useful;
- active/open-process dependency checks;
- running Ray/vLLM/Qwen/Apptainer/tmux/process inventory;
- GPU state.

Expected current free space is approximately 431 GB, but record the fresh value.

---

## 3. Preserve manifest

Before recommending any deletion, produce a preserve manifest for current
Formal-v2.3.

Must preserve:

- exact Qwen3-8B used by Formal-v2.3;
- current repository;
- Phase-A frozen manifests;
- blind primary 16 identities;
- blind alternate 8 identities;
- frozen training-screen stream/order;
- current r2 offline verifier runtime/bundle;
- current Python/SkyRL runtime required by Formal-v2.3;
- task source/SIF/verifier artifacts needed by the current 120 frozen tasks;
- deterministic post-boundary assets required to support screening expansion up
  to 256 candidates, if already materialized;
- any runtime binary or helper required to reproduce the current environment.

For every preserved top-level asset record:

- path;
- bytes;
- scientific/runtime role;
- hash or tree identity where available;
- dependency source;
- why it must remain.

If current Formal-v2.3 manifests point into historical roots, identify these
dependencies explicitly. Do not delete those historical roots yet.

---

## 4. Deletion candidate classification

Classify every material storage consumer into one of:

### A. PRESERVE_CURRENT
Required for current Formal-v2.3.

### B. SAFE_TO_DELETE_AFTER_APPROVAL
High-confidence old project artifacts with no current dependency and no active
process, for example:

- superseded optimizer/checkpoint trees from completed old pilots;
- failed/aborted engineering-smoke outputs;
- duplicate old model copies;
- stale Ray/vLLM/project tmp/cache;
- old archives/materialization intermediates;
- duplicate historical evidence already sealed in GitHub;
- old formal-v1/v2.1/v2.2 assets proven irrelevant to current Formal-v2.3.

### C. CANONICALIZE_THEN_DELETE
Historical roots that currently contain one or more assets still required by
Formal-v2.3.

For these, identify exactly:

- required files/subtrees;
- destination under a proposed current Formal-v2.3 canonical asset root;
- source/destination hashes;
- bytes to retain;
- bytes that would become reclaimable after canonicalization.

### D. DO_NOT_TOUCH_OTHER_PROJECT
AgentWorld or unrelated project data.

### E. UNKNOWN_REVIEW_REQUIRED
Any path whose dependency or scientific role is not yet proven.

Do not promote UNKNOWN into deletion candidates by assumption.

---

## 5. Historical scientific evidence policy

For Task14/15/16, Formal-v1, Formal-v2.1, and Formal-v2.2:

If:

- final scientific result/report is committed to GitHub;
- compact evidence/hashes sufficient to audit that reported result are
  committed;
- the old server artifact is not needed by current Formal-v2.3;
- the old artifact is not needed to resume a currently authorized experiment;

then the old large server artifact may be classified
`SAFE_TO_DELETE_AFTER_APPROVAL`.

This includes large resumable optimizer/FSDP checkpoint state and old final
exports if they have no current scientific/runtime dependency.

Do not delete in this task.

---

## 6. Required size accounting

Produce a table of at least the top 30 storage consumers under
`/mnt/data/ywj`.

For each record:

- path;
- bytes / GiB;
- category A/B/C/D/E;
- estimated immediately reclaimable bytes;
- estimated reclaimable after canonicalization;
- current dependency;
- active-process dependency;
- GitHub evidence status;
- proposed action.

Compute:

1. current free bytes;
2. total `SAFE_TO_DELETE_AFTER_APPROVAL` bytes;
3. total `CANONICALIZE_THEN_DELETE` gross bytes;
4. bytes required to preserve from category C;
5. net reclaimable bytes after canonicalization;
6. projected free bytes after only category B deletion;
7. projected free bytes after B + category C canonicalization/deletion.

Report whether the projected free space crosses:

- 1.0 TB minimum planning gate;
- 1.5 TB preferred target.

---

## 7. Deletion plan ordering

Produce an ordered deletion proposal maximizing reclaimed bytes while
minimizing scientific/runtime risk.

Suggested priority:

1. huge superseded optimizer/checkpoint trees;
2. failed/aborted old engineering runs;
3. verified duplicate model copies;
4. stale project-local caches/tmp;
5. old materialization/SIF/archive roots after required assets are
   canonicalized;
6. old non-current final model exports;
7. smaller historical leftovers.

The proposal must list exact paths, not globs.

---

## 8. Safety checks

For every proposed deletion path:

- owner must be the current user;
- path must be under `/mnt/data/ywj`;
- no active process/open-file dependency;
- no current Formal-v2.3 dependency;
- no blind/frozen manifest source-of-truth dependency unless first
  canonicalized;
- no unrelated AgentWorld dependency.

No `rm`, `unlink`, `rmdir`, cache prune, process kill, or mutation of any
kind is authorized.

---

## 9. Deliverables

Create/commit/push:

1. `docs/111_FORMAL_V23_STORAGE_AUDIT_AND_CLEANUP_PLAN.md`
2. `docs/evidence/formal_v23/storage/pre_cleanup_df.json`
3. `docs/evidence/formal_v23/storage/top_consumers.json`
4. `docs/evidence/formal_v23/storage/preserve_manifest.json`
5. `docs/evidence/formal_v23/storage/deletion_candidates.json`
6. `docs/evidence/formal_v23/storage/canonicalization_plan.json`
7. `docs/evidence/formal_v23/storage/process_dependency_audit.json`
8. `docs/evidence/formal_v23/storage/projected_reclaim.json`

Final status must be exactly one of:

- `STORAGE_PLAN_READY_FOR_SUPERVISOR_REVIEW`
- `STORAGE_AUDIT_BLOCKED`

Then STOP.

No deletion is authorized until a later Supervisor protocol explicitly names
approved deletion paths.
