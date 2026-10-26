# Task40 — Current volume and quota facts

Latest read-only snapshot: 2026-10-26 14:41:47 UTC, host `lh4090-node031`, user `ywj` (uid/gid 1002). The scoped cache inventory below was measured at 14:28 UTC.

## Filesystem

`/mnt/data` is `/dev/mapper/data--vg-data--lv`, ext4, mounted `rw,relatime`.

| Metric | Current value |
|---|---:|
| Filesystem bytes | 3,927,413,760,000 |
| Used bytes (`df`) | 3,326,419,132,416 |
| Available bytes (`df`) | 401,416,433,664 |
| Use | 90% |
| Inodes used / total | 3,988,924 / 243,605,504 (2%) |

The mount is shared. `df` availability is not the user's personal quota.

## User quota

`quota` is not installed. `xfs_quota` exists but is inapplicable to this ext4 filesystem. `findmnt` showed no quota mount option. No administrator quota record was available in this task. Therefore the claimed 2 TB personal limit is **UNKNOWN / NOT VERIFIED**; neither the 3.93 TB filesystem size nor the shared `df` usage establishes a 2 TB user quota.

The 2026-10-20 Task101 scan was partial (`du` had 19 permission errors): it counted 2,619,919,716,352 bytes under `/mnt/data/ywj`, but this does not establish complete user usage or reclaimable space. Its contemporaneous cache and project sizes are historical, not today's exact inventory.

## I/O note

A single low-priority `du -x -s -B1 /mnt/data/ywj/.cache` entered `D` state at `wait_on_buffer` during the bounded scan. It later completed and reported 2,534,580,224 bytes. This demonstrates a read wait on this path, not disk corruption. No second full filesystem scan, model hash, or destructive storage operation was performed.

