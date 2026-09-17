# RLSD Historical Material Hash Gate — Blocked Closure

Status: `BLOCKED_SHARED_STORAGE_IO`  
Date: 2026-09-17  
Scope: `/mnt/data/ywj/rlsd_reproduction_20260907/runs` material checkpoints only

## Closure record

- Attempted material runs: **1/9 completed**.
- Completed run: `rlsd_lora8_bootstrap_step10_20260908`.
- Completed evidence: **37/37 regular-file SHA256 hashes sealed**, including 8
  model shards, 8 optimizer shards, 8 extra-state shards, Hugging Face/tokenizer
  files, and `dataloader.pt`.
- Completed tree hash:
  `4696e4903297884c9e196be19af33ba3b9c19748d95459a7d7cd2131fdfc3ec8`.
- Server-side checkpoint path is preserved in
  `docs/evidence/storage/rlsd_historical_material_checkpoint_hashes.json`.
- Remaining 8 material runs: **deferred; not completed and not marked safe**.

The audit was stopped because shared storage showed sustained abnormal page
wait and low read throughput. Three `ywj`-owned `python3 -` workers were
verified to have file descriptor 3 open inside the scoped RLSD checkpoint trees
and were identified as this audit's hash workers. They were normally terminated
with `SIGTERM`; no `SIGKILL` was used. No parent `sshd`, AgentWorld process, or
other user process was touched.

## Safety boundary

- Checkpoints deleted: **NONE**.
- Training started: **NO**.
- Evaluation started: **NO**.
- Formal v2 started: **NO**.
- `/mnt/data` free at closure: **540,981,354,496 bytes**.
- Cleanup of the approximately 316 GB material checkpoint collection is
  **deferred**.
- No PASS conclusion is made.

Original evidence-seal commit:
`eb0c1f650d44f8017da348f3c3917df296f9209b`

This note is append-only. A future retry must use a fresh, single-worker,
sequential IO gate and must not assume that the remaining eight checkpoints
are safe to delete.
