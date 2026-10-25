# Task117 v12 GPU Training Closeout

**Status: TRAINING_FAILED / ONE_SHOT_CONSUMED**  
**Decision:** close this run permanently. No retry, resume, new claim, v13 launch, or DEV40 evaluation is authorized by this closeout.

## Frozen run identity

- Run ID: task117-rebuild-c-v12-seed17-five-updates
- Execution source commit: bfd37407f2a6e9772f55cb83cb52cbdb6796e357
- Resolved config SHA256: 06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b
- Manifest SHA256: cc7dc45f1d4dc6577f4e5c958766fd05d9d549ec2534023f97ccf2bd42824d10
- Initialization: reconstructed M2_POSTHOC_CANDIDATE at /dev/shm/rlsd_task117_rebuild
- Budget: at most 5 optimizer updates / 80 rollouts
- Server: lh4090-node031

The initialization is a reconstructed post-hoc candidate; byte identity to the historical Task117 merged artifact was not established.

## Actual result

The model and training runtime loaded. The run completed 64 Terminal episodes across four 16-episode batches and completed three optimizer updates.

| Batch | Episodes | Verifier reward 1 | Verifier reward 0 | Update |
|---|---:|---:|---:|---|
| update_01 | 16 | 11 | 5 | completed |
| update_02 | 16 | 11 | 5 | completed |
| update_03 | 16 | 9 | 7 | completed |
| update_04 | 16 | 0 | 16 | not completed |
| **Total** | **64** | **31** | **33** | **3/5** |

These are training-rollout rewards, not a held-out model evaluation or evidence of improvement.

### Hindsight, Teacher, and RLSD evidence

- For updates 1–3, 48/48 Critic episode scores were valid, with zero fallback and 272 recorded per-turn credit values. Update 4 Critic scoring/credit counts are **NOT_VERIFIED** from the retained evidence.
- Hindsight produced non-uniform Turn Advantage values in the first three updates.
- Across updates 1–3, the update receipts record 167 no-grad Teacher forwards: 150 real and 17 dummy, across 24/24 logical training microbatches.
- RLSD diagnostics recorded nontrivial effective-weight changes for updates 1, 2, and 3: approximately 15.03%, 32.49%, and 43.20%, respectively. This shows the signal entered the loss path; it does not establish model-quality benefit.

### Failure point

Update 4 received 16/16 zero Verifier rewards. During advantage/Turn-credit preparation, the production signal gate raised:

ValueError: Task159-P2 rollout group has no nonzero GRPO advantage signal

No update-4 completion receipt or optimizer-step gate was written. The run therefore stopped at **3/5**; this is not evidence that the Hindsight+RLSD method failed, nor does it demonstrate a performance gain.

## Artifacts and cleanup

- Training log: /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/runtime/TASK117_V12_TRAINING.log
- Process exit code: 1, recorded at /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/runtime/TASK117_V12_EXIT_CODE.txt
- Consumed claim: /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/TASK117_V12_GPU_TRAINING_CLAIM.json  
  Claim status is CLAIM_CONSUMED; retry_allowed=false; resume_allowed=false.
- Retained checkpoint: /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/checkpoints/global_step_3 (92 GiB). Checkpoints for earlier steps were removed under the configured retention policy.
- HF export: none; the exports directory contains zero files.
- GPU release: verified after termination. All eight GPUs reported 0 MiB used; utilization was 0% except a transient 2% reading on GPU 7, and no compute process was listed.

No DEV40 evaluation was run. The separate Supervisor authorization for this run explicitly did not authorize DEV40; a checkpoint and closeout review must precede any such evaluation.

## Evidence paths

The server-local Claim, full trainer log, exit-code file, and retained checkpoint above are the primary execution evidence. Supervisor authorization and frozen-run conditions are recorded in [GitHub Issue #25](https://github.com/Back2p/RLSD-Terminal/issues/25#issuecomment-6395643892). This report records the failed closeout only; it does not modify the consumed run or its evidence.
