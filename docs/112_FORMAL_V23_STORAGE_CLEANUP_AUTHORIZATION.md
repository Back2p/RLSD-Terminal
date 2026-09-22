# Formal v2.3 — Approved Historical Storage Cleanup

Date: 2026-09-22

## Scope

This task authorizes deletion of a narrow, explicitly approved set of OLD
RLSD-Terminal experiment outputs that are not needed by the current Formal-v2.3
experiment.

It does NOT authorize screening, benchmark, training, critic, teacher, blind
evaluation, or deletion of the historical fourway tree.

The current Formal-v2.3 experiment remains CLOSED to training.

---

## 1. First seal the completed read-only audit

Before deleting anything, commit/push the already-completed Protocol-111 audit
deliverables, including:

- storage result report;
- pre-cleanup df snapshot;
- top-consumer inventory;
- preserve manifest;
- deletion-candidate inventory;
- process-dependency audit;
- projected-reclaim calculation.

Do not rerun model inference.

The audit result must state that no deletion occurred during Protocol 111.

---

## 2. Historical scientific evidence accepted as sufficient

The following old experiments have their scientific conclusions preserved in
GitHub and are no longer needed as resumable/model-weight assets for
Formal-v2.3:

### Formal PoC v1

GitHub scientific result includes:

- 10/10 training runs;
- 20/20 optimizer updates per run;
- 640/640 held-out trajectories;
- GRPO mean 35.31%;
- Terminal-RLSD mean 30.94%;
- paired delta -4.375 pp;
- frozen result/analysis evidence committed.

The old server model exports/checkpoints are not required for current
Formal-v2.3.

### Task14 Turn-Credit Pilot

GitHub scientific result includes:

- 6/6 training runs;
- 5 optimizer updates/run;
- 96/96 evaluation trajectories;
- frozen GRPO/NLL-turn/Hindsight result;
- decision `PROMOTE_HINDSIGHT_TURN`;
- deterministic analyzer committed.

The old server model outputs are not required for current Formal-v2.3.

### Task16 Hierarchical Gating Pilot

GitHub scientific result includes:

- 6/6 training runs;
- 5 optimizer updates/run;
- 144/144 blind-evaluation trajectories;
- final loadability gates;
- GRPO/Hindsight/Hierarchical results;
- decision `PROMOTE_HIERARCHICAL`.

The old Task16 model exports/runtime evidence are not required by current
Formal-v2.3. The mechanism implementation and scientific report remain in the
repository.

### Historical RLSD reproduction run outputs

`/mnt/data/ywj/rlsd_reproduction_20260907/runs` contains old smoke/bootstrap/
sync/intermediate run outputs. It is not the current source/runtime directory.

Current Formal-v2.3 dependencies under other subtrees of
`rlsd_reproduction_20260907` must remain untouched.

---

## 3. Exact approved deletion roots

Deletion is authorized ONLY for these exact roots, after the per-path gates in
Section 4 pass:

1. `/mnt/data/ywj/formal_poc_v1`
2. `/mnt/data/ywj/task16_hierarchical_gate_v1`
3. `/mnt/data/ywj/turn_credit_pilot_v1`
4. `/mnt/data/ywj/rlsd_reproduction_20260907/runs`

No wildcard above these roots is allowed.

Do NOT delete:

- `/mnt/data/ywj/rlsd_reproduction_20260907` itself;
- any Formal-v2.2/v2.3 readiness/source/SIF/runtime subtree;
- current Qwen3-8B;
- current SkyRL/Python runtime;
- current r2 bundle/runtime;
- Git repo;
- AgentWorld;
- `fourway_20260908/runs`;
- `/mnt/data/ywj/models` in this task.

---

## 4. Per-path pre-deletion hard gates

Immediately before deleting EACH approved root, record:

- exact path exists;
- owner is current user;
- exact byte size;
- no open file descriptor from a live process;
- no process cwd/executable/map dependency;
- no active Ray/vLLM/Qwen/training/evaluation dependency;
- no current Formal-v2.3 manifest/config contains that exact root as a required
  runtime/source/SIF/model dependency.

For the historical `rlsd_reproduction_20260907/runs` root, explicitly prove
that current Formal-v2.3 uses other paths such as current source/runtime/SIF
roots and does not load a model/checkpoint from `.../runs`.

If any path fails a gate:

- do not delete that path;
- continue only with other independently passing approved paths;
- record `SKIPPED_DEPENDENCY_GATE`.

---

## 5. Lightweight irreversible-deletion seal

Before deleting each root, preserve a compact deletion ledger in the repository
containing:

- root path;
- byte size;
- directory/run names one level below;
- scientific role;
- reason for deletion;
- relevant GitHub result/report commit(s);
- current-dependency check result;
- process-dependency check result.

For `rlsd_reproduction_20260907/runs`, preserve existing per-run metadata from
the historical audit and a fresh one-level directory/size listing.

Do NOT spend hours hashing hundreds of GB of obsolete weight shards merely to
permit deletion. Existing scientific reports plus the compact deletion ledger
are sufficient for this cleanup decision.

This deliberately gives up exact old-weight replayability for obsolete pilot
runs in exchange for storage needed by the new, stricter Formal-v2.3
experiment.

---

## 6. Deletion execution order

Delete sequentially in this order:

1. `formal_poc_v1`
2. `task16_hierarchical_gate_v1`
3. `turn_credit_pilot_v1`
4. `rlsd_reproduction_20260907/runs`

After EACH deletion:

- `sync` only if normally safe/appropriate;
- record `df -B1 /mnt/data`;
- record actual free-space increase;
- confirm Formal Qwen/vLLM/training processes remain absent;
- do not start any experiment.

Expected combined reclaim is approximately 1.05 TB based on the current audit,
which should raise free space from approximately 462 GB to approximately
1.51 TB.

Use actual filesystem measurements as authoritative.

---

## 7. Stop target

After the four approved roots are processed, record final free space.

### PASS target

If available bytes >= 1,500,000,000,000:

`FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB`

Then STOP.

### Acceptable but below preferred

If available bytes >= 1,000,000,000,000 but <1,500,000,000,000:

`FORMAL_V23_STORAGE_CLEANUP_PASS_1TB_NEEDS_REVIEW`

Then STOP. Do not touch fourway automatically.

### Insufficient

If available bytes <1,000,000,000,000:

`FORMAL_V23_STORAGE_CLEANUP_INSUFFICIENT`

Then STOP and report largest remaining project-owned consumers.

---

## 8. Explicit fourway decision

Do NOT delete:

`/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs`

in this task.

Historical audit classifies it as mixed:

- primary results;
- stopped runs;
- smoke runs;
- qualification runs.

It is 1.458 TB and may later provide a large second-stage reclaim, but the
current approved cleanup should already reach the preferred 1.5 TB target.

Only if later measured training/storage projections require more capacity will
the Supervisor authorize a separate fourway compaction/seal/deletion task.

---

## 9. Post-cleanup integrity checks

After cleanup, verify read-only:

- exact current Qwen3-8B still exists and hashes match;
- Phase-A 120-task manifests unchanged;
- blind-primary and blind-alternate manifests unchanged;
- current 120 required SIF/source assets still resolve;
- r2 runtime/bundle identity unchanged;
- current repo unchanged except cleanup evidence commits;
- formal screening trajectories still 0;
- optimizer updates still 0;
- critic calls still 0;
- teacher forwards still 0;
- formal evaluation trajectories still 0;
- unrelated AgentWorld process untouched.

---

## 10. Deliverables

Create/commit/push:

1. `docs/112_FORMAL_V23_STORAGE_CLEANUP_RESULT.md`
2. `docs/evidence/formal_v23/storage/approved_deletion_ledger.json`
3. `docs/evidence/formal_v23/storage/per_path_predelete_gates.json`
4. `docs/evidence/formal_v23/storage/per_path_reclaim.json`
5. `docs/evidence/formal_v23/storage/post_cleanup_df.json`
6. `docs/evidence/formal_v23/storage/post_cleanup_integrity.json`

Then STOP.

Do not begin screening automatically.
