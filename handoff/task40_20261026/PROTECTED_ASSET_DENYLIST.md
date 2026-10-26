# Protected assets — do not delete or move

- All of Task39 A, including claim, logs, provenance, checkpoint, HF export, tokenizer/config, and A-specific runtime directories. A is accepted at 3 optimizer updates / 48 episodes / exit code 0.
- Common R0 snapshot: `/mnt/data/ywj/task36_r0_preservation_20261026/model`.
- Task39 TRAIN10 Parquet, schedule, Task39 training SIFs, new evaluation SIFs, verifier and manifests.
- Every historical model, checkpoint/export, claim, raw trajectory, verifier, dataset, source tree, report, and failed-stage forensic file.
- Task101 Task04 `.stage` directories: preserved failure evidence; not deletion candidates.
- `/mnt/data/ywj/.apptainer`: contains `instances` and `keys`; not a disposable cache.
- A's `/mnt/data/ywj/t39i/a39` and `/mnt/data/ywj/t39t/a39` paths: preserved as Task39 A runtime assets.
- Advisor's passive `verl` listener container and all other users' files/processes.

No protected asset was changed in Task40.
