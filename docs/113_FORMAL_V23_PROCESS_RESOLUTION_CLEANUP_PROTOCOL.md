# Formal v2.3 — Historical Process Resolution and Second-Stage Cleanup

Date: 2026-09-22

## Purpose

Resolve stale processes that are the only remaining blocker preventing deletion
of three already-approved historical RLSD-Terminal experiment roots.

Formal-v2.3 screening, benchmark, training, critic, teacher, and evaluation
remain CLOSED.

The historical fourway tree remains explicitly out of scope.

---

## 1. First seal the previous cleanup result

Before process mutation, commit/push the completed bounded-cleanup result,
including the existing server ledger:

`/mnt/data/ywj/formal_v23_storage_cleanup_ledger_20260922.json`

whose reported final SHA256 is:

`f844ffd72a1472283f57d9117a278280535c3643ee7ed242e28cb8862a961987`

The report must record:

- deleted:
  `/mnt/data/ywj/rlsd_reproduction_20260907/runs`
- reclaimed approximately 316.6 GB;
- skipped because of open processes:
  - `/mnt/data/ywj/formal_poc_v1`
  - `/mnt/data/ywj/task16_hierarchical_gate_v1`
  - `/mnt/data/ywj/turn_credit_pilot_v1`
- current free space approximately 778.6 GB;
- no model/screening/training/evaluation started;
- no process killed in that phase.

---

## 2. Process identity audit

For every process holding an open file, cwd, mount, namespace, or descendant
dependency on any of these three roots:

1. `/mnt/data/ywj/formal_poc_v1`
2. `/mnt/data/ywj/task16_hierarchical_gate_v1`
3. `/mnt/data/ywj/turn_credit_pilot_v1`

record:

- PID and PPID;
- UID/owner;
- full command line;
- executable;
- cwd;
- process start time and elapsed time;
- parent ancestry to the highest useful project-owned ancestor;
- tmux/screen/systemd association if any;
- open files under the root;
- mount/Apptainer instance association;
- GPU usage;
- CPU activity snapshot;
- whether it has written to the root in the last 10 minutes;
- whether it belongs to Ray/vLLM/training/evaluation;
- exact historical experiment association;
- whether any current Formal-v2.3 process/config/manifest references it.

Also record the unrelated AgentWorld process tree separately.

AgentWorld processes are immutable in this task.

---

## 3. Classification

Each blocker process tree must be classified as exactly one:

### STALE_HISTORICAL_RLSD_SAFE_TO_STOP

All of the following must hold:

- owned by current user;
- associated only with Formal-PoC-v1, Task14/15, or Task16 historical roots;
- no current Formal-v2.3 dependency;
- no GPU training/inference activity;
- no useful scientific job currently progressing;
- historical experiment result already sealed in GitHub;
- termination cannot alter current Formal-v2.3 evidence.

### ACTIVE_OR_AMBIGUOUS_DO_NOT_STOP

Any uncertainty, active useful job, unrelated project dependency, or current
Formal-v2.3 dependency.

Do not infer safety only from process age.

---

## 4. Authorized process termination

The user has authorized aggressive cleanup of historical RLSD-Terminal assets
that do not contribute to the current Formal-v2.3 experiment.

For a process tree classified
`STALE_HISTORICAL_RLSD_SAFE_TO_STOP`, termination is authorized as follows:

1. record the exact PIDs/tree in an append-only termination ledger;
2. send SIGTERM to the project-owned top-level stale process/tree;
3. wait up to 30 seconds;
4. verify whether descendants exited;
5. only for remaining processes in the same already-proven stale historical
   tree, send SIGKILL;
6. verify all relevant PIDs are gone;
7. verify the unrelated AgentWorld tree is unchanged.

Do not use broad `pkill`, `killall`, username-wide process termination, or
pattern killing.

Do not stop any process classified ACTIVE_OR_AMBIGUOUS_DO_NOT_STOP.

---

## 5. Re-run deletion gates

After safe stale-process termination, re-check each historical root:

- owner is current user;
- no open file descriptors;
- no process cwd dependency;
- no submount/namespace still using it;
- no current Formal-v2.3 dependency;
- exact size before deletion.

Only roots passing all gates may be deleted.

---

## 6. Authorized deletion roots

Delete only the roots that pass the re-check:

1. `/mnt/data/ywj/formal_poc_v1`
2. `/mnt/data/ywj/task16_hierarchical_gate_v1`
3. `/mnt/data/ywj/turn_credit_pilot_v1`

They are historical result/model-output roots whose compact scientific results
are already sealed in GitHub and are not used by the current Formal-v2.3
experiment.

No other deletion is authorized.

---

## 7. Explicitly forbidden

Do NOT delete or mutate:

- `/mnt/data/ywj/rlsd_reproduction_20260907/fourway_20260908/runs`;
- current Qwen3-8B;
- current Formal-v2.3 source/SIF/verifier assets;
- current r2 runtime/bundle;
- current Python/SkyRL runtime;
- `/mnt/data/ywj/models`;
- AgentWorld;
- other users/system paths.

Do not start any experiment.

---

## 8. Post-deletion target

Record `df -B1 /mnt/data` after each root.

Expected approximate final available space:

`~1.515 TB`

but actual filesystem measurements are authoritative.

Status:

- >=1,500,000,000,000 B:
  `FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB`
- >=1,000,000,000,000 B and <1.5 TB:
  `FORMAL_V23_STORAGE_CLEANUP_PASS_1TB_NEEDS_REVIEW`
- <1.0 TB:
  `FORMAL_V23_STORAGE_CLEANUP_INSUFFICIENT`

Do not touch fourway even if the 1.5 TB target is missed.

---

## 9. Formal-v2.3 integrity verification

After cleanup, verify:

- exact Qwen3-8B exists and frozen hashes match;
- Phase-A 120-task manifests unchanged;
- blind primary/alternate manifests unchanged;
- all currently required SIF/source/verifier assets resolve;
- r2 runtime/bundle hashes unchanged;
- Git repository scientific records intact;
- formal screening trajectories = 0;
- optimizer updates = 0;
- critic calls = 0;
- teacher forwards = 0;
- formal evaluation trajectories = 0;
- unrelated AgentWorld process tree unchanged.

---

## 10. Deliverables

Create/commit/push:

1. `docs/113_FORMAL_V23_PROCESS_RESOLUTION_CLEANUP_RESULT.md`
2. `docs/evidence/formal_v23/storage/blocking_process_inventory.json`
3. `docs/evidence/formal_v23/storage/process_classification.json`
4. `docs/evidence/formal_v23/storage/process_termination_ledger.json`
5. `docs/evidence/formal_v23/storage/second_stage_deletion_ledger.json`
6. `docs/evidence/formal_v23/storage/post_second_cleanup_df.json`
7. `docs/evidence/formal_v23/storage/post_second_cleanup_integrity.json`

Then STOP.

Do not begin H8 screening automatically.
