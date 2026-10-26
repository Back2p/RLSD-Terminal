# Task37 matched A/C pilot — preclaim status

Status: `HARD_BLOCKED` (`EVAL_ASSET_NO_GO`; no training Claim created).

## Registered comparison

- A: ordinary GRPO.
- C: Hindsight Turn Credit + RLSD Token Reweighting.
- Common initialization: Task36's preserved `TASK117_POSTHOC_R0_SNAPSHOT`, not a proven historical standard-SFT checkpoint.
- Each arm: Task86 TRAIN10, seed 17, the same first three frozen update groups, 3 optimizer updates, 16 fresh on-policy episodes/update (48/arm).
- Order: A then C; one arm at a time; both use the same read-only R0 snapshot.
- Primary outcome, if the gate is later resolved under this authorization: Phase-A primary16 × 4 fixed slots/model, 64/model, with task-clustered analysis.
- Pool label: `PROSPECTIVE_OUTCOME_HELDOUT_NOT_STRICT_IDENTITY_BLIND`.

The experiment was stopped before config finalization or Claim creation because the frozen primary SIF paths did not resolve in the checked locations, and the bounded exact-name recovery search entered an uninterruptible D-state wait on `/mnt/data`. Issue #37 explicitly prohibits training until all 16 evaluation environments are proven available. No alternate task, rebuilt image, reduced GPU allocation, or protocol change was substituted.

## Scientific boundaries

The result, if eventually completed, estimates the combined Hindsight+RLSD package against ordinary GRPO for this single-seed, three-update pilot. It cannot attribute effects to either component separately, establish strict identity blindness, or be causally compared to the old Step3 28/40. Task115 was not a completed standard SFT run; Task36's current R0 snapshot matches the historical merge receipt, but does not prove the bytes loaded by the old v12 run.

## Preclaim observations

- Task36 primary manifest SHA256: `46055d031490ecc727f39bdef630c549f8cc5f70141ab8bae85a9d610df5987b`.
- Dataset revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`.
- Source trees: 16/16 canonical tree hashes matched; required metadata-file sets present 16/16. Source bytes were streamed only into the frozen tree-hash calculation; task instructions, tests, reference solutions, and verifier assertions were not inspected or executed.
- SIFs: 0/16 live byte-identical images found at the frozen paths and the specifically checked known candidate directories. The wider exact-name lookup was interrupted by storage I/O and produced no usable completion result; this does not prove no copies exist elsewhere.
- GPU: the initial read-only snapshot showed 8 RTX 4090 devices, 0 MiB used and 0% utilization; the compute-app list was empty. A different user's idle Docker process declared `--gpus all`; it was not touched. GPU work never started.
- Memory/storage at initial snapshot: approximately 511.6 GB available RAM and 546.9 GB free on `/mnt/data`.
- Training/evaluation Claims: none created or consumed by Task37.
