# Task36 — R0 live preservation result

Status: `R0_SNAPSHOT_PRESERVED_AND_IDENTIFIED`

## Result

On 2026-10-26, the authorized server-side copy completed from `/dev/shm/rlsd_task117_rebuild` to the new persistent snapshot:

`/mnt/data/ywj/task36_r0_preservation_20261026/model`

The copy contains 14 regular files totaling 16,397,433,728 bytes. The complete canonical model-tree SHA256 is:

`56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`

This exactly matches the historical Task117 merge receipt's tree hash. The source was stable before/during/after copy; per-file hashes matched while streaming; the destination was independently hashed; and the original `/dev/shm` source was not written or removed. The snapshot was atomically published under a new path. No model was added to GitHub.

## Resource and safety record

- Available `/mnt/data` bytes before copy: `563342516224`.
- Projected/recorded free bytes after copy: `546945082496`, above the authorized 192-GiB reserve (`206158430208`).
- Available RAM observed before copy: approximately `511672471552` bytes.
- Source open handles at the copy check: `0`.
- The copy ran at low I/O priority. No training, model inference, evaluation, Verifier, or Claim was started.
- The original source remains untouched; the new persistent snapshot is owned by the authorized user and has a private directory mode.

The machine-readable file-level record, including each file's size and SHA256, is [R0_BYTE_IDENTITY_MANIFEST.json](R0_BYTE_IDENTITY_MANIFEST.json).

## What this proves—and does not prove

It proves the bytes in the current snapshot, and that those bytes equal the recorded historical Task117 merge output under the same tree-hash algorithm. It does **not** prove that v12 loaded these exact bytes at training start: the v12 run has no immutable startup tree hash. It also does not convert the source into a successfully completed standard SFT model; Task115 remains failed and its successful completion receipt is absent. See [R0_HISTORICAL_IDENTITY_VERDICT.md](R0_HISTORICAL_IDENTITY_VERDICT.md).
