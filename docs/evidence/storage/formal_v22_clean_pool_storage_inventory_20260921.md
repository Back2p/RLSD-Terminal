# Formal v2.2 clean-pool storage inventory — read-only status

Date: 2026-09-21

Status: `READ_ONLY_SERVER_INVENTORY_PASS_WITH_PROCESS_REVIEW_REQUIRED`

## Scope and safety

This is a planning artifact only. No file was deleted, no process was killed,
and no cache/checkpoint/SIF was modified. The intended scope is the user's
`/mnt/data/ywj` tree; other users and system paths are out of scope.

The current desktop workspace has no local `/mnt/data` mount, but the supplied
SSH endpoint was used for a read-only server audit. The exact machine-readable
state is in:

`docs/evidence/storage/formal_v22_clean_pool_storage_inventory_20260921.json`

## Current server snapshot

Observed on `lh4090-node031` at `2026-09-21T09:08:25+00:00`:

| Item | Current bytes/status |
|---|---:|
| `/mnt/data` total | 3,927,413,760,000 |
| `/mnt/data` used | 3,248,855,601,152 |
| `/mnt/data` available | **478,979,964,928** |
| `/mnt/data/ywj` | 2,902,331,686,912 |
| GPU compute processes | 0 |
| Qwen/vLLM/Ray/training/screening processes | 0 |

All eight RTX 4090 GPUs were visible and had 0 MiB memory used at the audit
point.

The process inventory did reveal 47 old Apptainer instance processes with
5–6-day uptimes, plus an unrelated long-lived AgentWorld tmux service and old
apt/build processes. Nothing was killed. These are now a separate stale-process
review item before any cache or runtime cleanup.

## Historical reference

The latest committed storage snapshot available locally is dated 2026-09-17.
It reports:

| Item | Historical bytes |
|---|---:|
| `/mnt/data` free | 540,981,354,496 |
| `/mnt/data/ywj` | 2,971,453,886,464 |
| RLSD historical `runs/` regular files | 316,563,264,806 |
| Task16 root | 208,537,944,064 |
| Formal v1 root | 329,491,017,728 |
| Original Qwen3-8B model | 16,397,615,104 |

The current snapshot above supersedes the historical free-space value for
planning. The historical evidence remains useful for explaining the 62.0 GB
decrease since the previous audit.

## Proposed classifications

### MUST_KEEP

- Task16 final exports, metrics, provenance, evaluation evidence, and frozen
  manifests;
- Formal v1 and other canonical reported-result evidence;
- original Qwen3-8B initialization;
- current Endless source/revision, runtime SIFs, repaired relay, and all
  manifests/hashes needed for the new experiment;
- invalidated screening evidence and failure ledgers until the new protocol is
  complete.

### KEEP_UNTIL_NEW_EXPERIMENT_COMPLETE

- selected task environments and SIFs for the future clean pool;
- model-free qualification logs and provenance;
- the old invalidated 144 rows and the unresumed 624-key ledger;
- active runtime caches whose process dependencies have not been checked.

### CANDIDATE_FOR_LATER_CLEANUP

- metadata-only RLSD failed/smoke directories already sealed in the historical
  evidence;
- the nine RLSD material checkpoint trees only after their missing full-shard
  hash gate is completed and a separate Supervisor approval is issued;
- rebuildable caches only after an exact process/ownership check;
- duplicate SIF/tar/export copies only after byte/hash and dependency proof.

The historical RLSD audit identified only about 15.7 MB of immediately
high-confidence metadata-only candidates; the approximately 316.5 GB material
checkpoint collection remained hash-gated. Neither figure authorizes deletion.

## Remaining server-side review

Before proposing any deletion, the next server-connected review must resolve:

1. `df -B1 /mnt/data`;
2. `du -x -B1 -d 2 /mnt/data/ywj`;
3. exact owners and paths for new Formal v2.2 outputs;
4. active processes and open-file dependencies;
5. current SIF/tar/checkpoint hashes and duplicate relationships;
6. whether the 47 stale Apptainer instances are owned by a live experiment or
   can be stopped under a separate explicit process-cleanup authorization;
7. current free space after any separately authorized cleanup.

Until that evidence exists, deletion authorization is **NONE**.
