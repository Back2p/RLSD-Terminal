# Formal v2.2 clean-pool storage inventory — read-only status

Date: 2026-09-21

Status: `REMOTE_SERVER_INVENTORY_PENDING`

## Scope and safety

This is a planning artifact only. No file was deleted, no process was killed,
and no cache/checkpoint/SIF was modified. The intended scope is the user's
`/mnt/data/ywj` tree; other users and system paths are out of scope.

The current desktop workspace has no `/mnt/data` mount and no configured SSH
route to `lh4090-node031`. Consequently this run could not perform a fresh
server-side `df`, `du`, ownership, open-file, or process check. The exact
machine-readable state is in:

`docs/evidence/storage/formal_v22_clean_pool_storage_inventory_20260921.json`

## Historical reference, not current state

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

These numbers are not reused as the 2026-09-21 free-space answer. A server
side refresh is required before any cleanup decision.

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

## Required server-side refresh

The next server-connected audit must record, before proposing any deletion:

1. `df -B1 /mnt/data`;
2. `du -x -B1 -d 2 /mnt/data/ywj`;
3. exact owners and paths for new Formal v2.2 outputs;
4. active processes and open-file dependencies;
5. current SIF/tar/checkpoint hashes and duplicate relationships;
6. current free space after the audit itself.

Until that evidence exists, deletion authorization is **NONE**.
