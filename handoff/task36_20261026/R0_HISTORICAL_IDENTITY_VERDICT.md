# Task36 — R0 lineage and historical identity verdict

## Current snapshot

The preserved R0 snapshot at `/mnt/data/ywj/task36_r0_preservation_20261026/model` has tree SHA256 `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`. It matches the historical Task117 `M2_POSTHOC_CANDIDATE` merge receipt byte-for-byte according to the recorded canonical file-tree algorithm.

## Provenance boundary

- The merge receipt traces the input base-model tree to `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` and the Task115 adapter artifact tree to `7588c5f71f47f186aef538cbe20b52d0eba2cde0ee4df44222e050631440733b`.
- Task115 is `FAILED / ONE_SHOT_CONSUMED`; its successful SFT completion receipt is absent. Task116/117 verified an adapter candidate and post-hoc merge artifact, not a completed standard SFT run.
- The v12 configuration points at `/dev/shm/rlsd_task117_rebuild`, and its metadata schema explicitly did not claim byte identity. No full content hash was recorded at v12 training start.
- The newly saved snapshot is a current, content-addressed copy of that path. It cannot retroactively prove the exact bytes consumed by v12 at startup.
- The historical expanded-SFT model associated with 28/40 also lacks a proven byte identity to this R0. Step3 is an output checkpoint, not an R0 identity record.

## Verdict

`CURRENT_R0_MATCHES_HISTORICAL_TASK117_MERGE = PROVEN`

`V12_STARTUP_R0_BYTES = UNPROVEN`

`HISTORICAL_EXPANDED_SFT_BYTES_MATCH = UNPROVEN`

`TASK115_STANDARD_SFT_COMPLETION = NOT_ESTABLISHED`

Therefore, comparing a newly trained GRPO arm alone against historical Step3 is **not** a matched causal comparison. A valid new method comparison must train both GRPO and Hindsight+RLSD independently from the same preserved R0 snapshot and report it as the Task117 post-hoc candidate initialization—not as a proven standard-SFT model.
