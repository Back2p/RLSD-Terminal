# Task38 — Frozen primary16 SIF relocation forensics

**Outcome:** `TASK38_EXTERNAL_SIF_HANDOFF_REQUIRED`  
**Checked:** 2026-10-26, server UTC observations noted in `STORAGE_HEALTH_AND_DSTATE.md`  
**Frozen manifest:** `docs/evidence/formal_v23/phase_a/blind_primary_16.json`, SHA256 `46055d031490ecc727f39bdef630c549f8cc5f70141ab8bae85a9d610df5987b`.

## Findings

- The frozen manifest has 16 unique SIF identities totaling 1,478,393,856 bytes.
- All 16 frozen path entries in `/mnt/data/ywj/formal_v23_shared_runtime_repair_20260921/replay86/sif/` are symlinks. A bounded `readlink` of each exact manifest basename showed that every link targets the corresponding file under `/mnt/data/ywj/formal_v23_clean_pool_qualification_20260921/sif/`.
- The target parent directory exists, but its `sif/` subdirectory does not. A representative target-file `stat` also returned `ENOENT`. No SIF bytes were read or copied in Task38.
- The surviving small historical index `/mnt/data/ywj/formal_v23_clean_pool_qualification_20260921/evidence/builds.jsonl` contains 86 rows. Its 16 rows for the frozen primary task IDs match the frozen manifest on task ID, byte size, and SHA256 (16/16); each records `BUILD_PASS` and the now-missing `sif/` output path. This establishes historical build identity, not present byte availability.
- The surviving original builder script writes final images to `<root>/sif/<task_id>.sif` and invokes Apptainer with `--disable-cache`; no separate archive path appears in the surviving build index. The recorded root `cache/` is empty. This does not prove that no external backup exists.
- The clean-pool `cache/` directory is empty. The known `.apptainer/cache` and `.singularity/cache` locations under the authorized `ywj` account are absent. The existing Task37 bounded candidate-root check found no byte-identical images (0/16); it is recorded rather than repeated.
- Targeted metadata intersections against the existing formal-v22 runtime/materialization catalogs found no matching primary SIF hashes. No alternate image, rebuilt SIF, or task substitution was used.

## Scope and limits

Task38 inspected only the frozen manifest, Task36/Task37 handoff evidence, the old symlink set, the clean-pool build index/cache directory, and named historical catalogs/candidate roots. It did not inspect task instructions, tests, solutions, verifier contents, or task-run payloads; it did not instantiate environments or call a model/Verifier. No broad recursive search of `/mnt/data`, other users' private directories, or unindexed mounts was performed. Therefore global absence of copies is **not** established.

The old `sif/` directory is missing while its build evidence remains. The minimal external action is to restore that directory from its original backup/snapshot or provide read-only access to the original byte-identical SIF files. A recipe-based rebuild is not an acceptable substitute under the frozen protocol.

## Recovery decision

No destination was created and no SIF was copied because there is no presently accessible, identity-matched source. `EXACT_SIF_READY_16_OF_16` is not met. Task37 remains `HARD_BLOCKED / EVAL_ASSET_NO_GO`; no Task37 Claim was created or consumed, and the evaluation remains `NOT_RUN`, not `0/64`. See `TASK37_RESUME_DECISION.md` for the precise handoff request.
