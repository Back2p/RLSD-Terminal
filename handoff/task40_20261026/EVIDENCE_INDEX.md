# Task40 evidence index

Snapshot host: `lh4090-node031`; user `ywj` uid 1002; timestamped server records are in the documents in this directory.

## Primary evidence

- `CURRENT_VOLUME_AND_QUOTA_FACTS.md` — live ext4 mount, `df`, inode, quota-tool status, and bounded `.cache` I/O observation.
- `SPACE_GROWTH_ACCOUNTING.csv` — historical shared-filesystem comparison and current measured candidate/protected sizes; shared deltas are not attributed to the user.
- `DISK_TOP_PATHS_REFRESH.csv` — current exact known roots and classifications.
- `SAFE_TO_DELETE_WHITELIST.csv` — header only; no candidate met all guards.
- `CLEANUP_EXECUTION_RECEIPTS.jsonl` — explicit no-deletion receipt.
- `DF_BEFORE_AFTER.json` — no-cleanup before/after snapshots.
- `PROTECTED_ASSET_DENYLIST.md` — protected research and A-arm assets.
- `TASK39_C_DISK_GATE_VERDICT.md` — exact C gate arithmetic and next action.
- `A_ARM_EXPORT_SHA256.csv` — seven weight-shard hashes from A's final HF export, one sequential SHA256 pass.
- `../scripts/task40_cleanup_guard.py` and `../tests/test_task40_cleanup_guard.py` — pure policy guard and offline positive/negative tests; no deletion code.

## Source references

- Task40 authorization: GitHub Issue #40, comment `6418438699`.
- Prior storage snapshot (2026-10-20; partial user-tree scan): Task101 `DISK_USAGE_AUDIT.md`, commit/branch `codex/task101-storage-audit-20261020`.
- Task39 common A/C protocol and authorization remain the source of the training/evaluation contract. C remains unclaimed; DEV64 remains not run.

