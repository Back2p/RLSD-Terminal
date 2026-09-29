# Protocol 164 — TASK04 final-only checkpoint and export compatibility

**Status:** model-free implementation correction. This addendum does not authorize model calls. It supersedes Protocol 163 only for checkpoint cadence, compatible evaluation-copy handling, and the corresponding disk reservation; LR conditions, task/key manifests, seed schedule, optimizer semantics, and one-shot stop rules remain unchanged.

## Finding: the original TASK04 storage estimate omitted intermediate saves

The frozen TASK03 trainer does not rely only on SkyRL's periodic intervals. Its custom `_save_task03_milestone_if_due()` imports `task03_optimizer_contract.MILESTONE_STEPS`, requires `trainer.turn_credit.checkpoint_steps` to match, and actively writes a full checkpoint plus HF export at every listed step. The TASK03 resolved config has `ckpt_interval=-1`, `hf_save_interval=-1`, and `save_final_export=false`, but its custom contract still lists `(5, 10, 20)`.

If TASK04 reused that contract unchanged, each 10-update arm would retain U5 and U10, yielding four checkpoint/export pairs across the two candidate arms. At the measured TASK02 pair estimate of 131,071,000,000 bytes, the four pairs plus 25% contingency reserve about 655,355,000,000 bytes. From the last observed free-space snapshot this would project below the 1.1 TB hard guard. Protocol 163's one-pair-per-arm calculation is valid only if its custom milestone schedule is actually final-only.

## Frozen operational implementation

- Keep the committed TASK03 `turn_credit_pilot_train.py` byte-identical; do not edit it.
- Provide a TASK04-only compatibility contract under each arm's first-priority `PYTHONPATH`. The expected import name remains `task03_optimizer_contract`, so both the driver and Ray workers resolve the TASK04 bridge. Verify this in a CPU-only subprocess/Ray import preflight before any model initialization.
- Each arm contract freezes `MILESTONE_STEPS=(10,)`, while preserving the TASK03 optimizer-event, finite-value, and contiguous-step validation semantics. The two arm shims differ only in the future-arm disk reservation: LR-LOW reserves one additional candidate pair; LR-HIGH reserves none.
- Set `trainer.turn_credit.checkpoint_steps=[10]`. Keep `ckpt_interval=-1`, `hf_save_interval=-1`, `save_final_export=false`, and `max_ckpts_to_keep=3`. The expected and only retained training checkpoint/export pair per arm is U10. No interim U5 copy and no final duplicate export are allowed. Since there is only one retained checkpoint per run, automatic retention cleanup must have no target; any deletion event is a hard stop.
- The only scientific training parameter difference remains policy LR. Explicitly permitted operational/configuration differences are the first-ten-update Parquet path, unique run/output/log/ledger paths and labels, and the `[10]` checkpoint attestation schedule. A machine-generated JSON-pointer diff must equal this allowlist exactly; every other resolved field must match the frozen TASK03 config.

## Export compatibility copy and revised reservation

Protocol 162 established the only allowed architecture repair for these exports: preserve each original export unchanged, make a fresh compatibility copy, and change only `config.json.architectures` from `FSDPQwen3ForCausalLM` to `Qwen3ForCausalLM`. `model_type`, all other config semantics, every tokenizer/index/shard byte, and tensor inventory must remain identical. Any additional difference is a hard stop. No model is instantiated in this copy/preflight gate.

Because the endpoint evaluator needs this compatibility copy, include its bytes in TASK04's hard storage reservation. The planning estimate is two full-checkpoint/export pairs plus two compatibility exports: approximately 327.7 GB raw, or 409.6 GB with 25% contingency. From the last live snapshot (1,544,205,721,600 bytes free), this projects to approximately 1,134,605,721,600 bytes, only ~34.6 GB above the 1,100,000,000,000-byte guard. This estimate is not a pass: immediately before each model call and each compatibility-copy creation, recompute from fresh `df` plus measured artifact sizes. Never delete, clean, or reduce the guard to pass.

## Required model-free checks before authorization

1. Prove source TRAIN Parquet has 80 ordered rows and produce exactly rows 0–39 (updates 20001–20010); compare every decoded row and all prompt/task/SIF/guideline fields to its source row. Freeze a 40-row manifest and the first-ten subset of the existing rollout seed map (1,280 unique request/turn seeds); do not regenerate or alter seeds.
2. Build LR-LOW and LR-HIGH configs from the exact TASK03 resolved config and prove the JSON-pointer diff is exactly the approved allowlist above, with learning rates `5e-7` and `2e-6`, respectively. Prove 40 rows / batch size 4 / one epoch entails exactly 10 optimizer batches.
3. Unit-test the final-only checkpoint contract, low/high future-arm reservation math, optimizer-event behavior, and exact frozen-source bootstrap. Verify the arm-specific `task03_optimizer_contract` resolves ahead of any TASK03 directory in both the launcher and Ray-worker import environment.
4. Build a TASK04 evaluator dispatcher that imports the pinned TASK03 evaluator by exact SHA, keeps the frozen TASK03 N20 40-key manifest and original N20 training Parquet, and adds only two allowlisted candidate conditions pointing at TASK04's compatibility-copy paths and unique absent output roots. Run tests and a model-free evaluator preflight implementation check.
5. Commit the exact runtime wrappers, manifests, Parquet, resolved configs, source hashes, disk projection, and tests to GitHub main; fetch back and compare every blob SHA. Sync those exact bytes to the server and re-verify there. Create no model authorization until all these gates and a fresh resource/identity check pass.

Any mismatch or incomplete gate stops before model instantiation. Do not rerun TASK03, alter its artifacts, clean storage, launch optional studies, or start evaluation without its later one-shot authorization.

## Model-free build attempt record (2026-09-29 13:04 UTC)

The first remote TASK04 premodel build verified its frozen inputs and began a unique staging attempt, then stopped before creating the official TASK04 root. PyArrow could not write the derived Parquet because the builder had not created the staging `data/` parent directory (`FileNotFoundError`). The failed staging directory is preserved unchanged at `/mnt/data/ywj/.formal_v23_weekly_task04_grpo_lr_20260929_build01.staging-f489f6441c844bb79772ae55521b9597`; it is not reused or deleted. No model was instantiated, and there were no model calls, rollouts, optimizer updates, critic calls, teacher forwards, or evaluations. The only authorized correction is to create the output parent directory before `pq.write_table`, cover that ordering with a model-free regression test, commit and reverse-verify the exact correction, then perform any subsequent build in a fresh unique staging directory. This record does not authorize model activity.

## Corrected premodel build and remote preflight (2026-09-29 13:16 UTC)

- The parent-directory fix was committed as `670257aa86da1aa7d0f872d14b8e985a63e86821`; all eight runtime/test/protocol files were SHA256-matched between GitHub/local and a new server code staging directory. The pinned remote Python 3.12.14 model-free suite passed 17/17.
- The corrected builder succeeded on `lh4090-node031` and created `/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01` with status `TASK04_MODEL_FREE_INPUTS_BUILT_NO_MODEL_AUTHORIZATION`. It derived exactly 40 rows from the frozen first-ten-update prefix, preserved 10 updates and 1,280 unique rollout seeds, and produced the two allowlisted configs at LR `5e-7`/`2e-6`.
- A separate read-only remote preflight verified all six builder-listed artifacts 6/6, all 11 frozen source hashes, all 12 Qwen3-8B loader inputs (16,397,431,693 bytes), exact Parquet row semantics, the config allowlist, the pinned evaluator SHA and its two candidate conditions. All eight candidate checkpoint/export/evaluation roots were absent. The evaluator was imported only; `torch`, `ray`, and `vllm` were not imported.
- At `2026-09-29T13:16:13Z`, free disk was `1,544,204,906,496` bytes; the full Protocol 164 reservation is `409,625,000,000`, projecting `1,134,579,906,496` bytes free, above the `1,100,000,000,000`-byte guard by `34,579,906,496`. All eight GPUs reported 0 MiB used; no matching TASK03/TASK04 trainer or vLLM process was found.
- The exact generated files were copied back to this evidence tree and independently matched to their remote SHA256 values. The machine-readable preflight record is `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_remote_model_free_preflight.json`. No model was instantiated; model/generation calls, optimizer updates, critic calls, teacher forwards, and evaluations remain zero. This is not a model-call authorization.
- The seal commit is `e178087f9575c5929059cf0008111db860890bd0`; all 10 changed GitHub blobs were reverse-fetched and matched. The exact 17-file runtime/premodel bundle was then synced to fresh server staging `/mnt/data/ywj/formal_v23_task04_bundle_e178087`; local/server SHA256 comparison passed 17/17.
- One initial ad-hoc preflight command exited before completing because of a missing standard-library `Path` import; the corrected read-only invocation above passed and made no remote file changes.

## TASK04 arm launcher implementation

The frozen TASK03 launcher cannot be called for TASK04: its paths and start
attestations point into the immutable TASK03 run root. TASK04 therefore uses
`runner/launch_task04_lr_arm.sh`, which accepts only the explicit `LR-LOW` or
`LR-HIGH` arm, selects the already frozen resolved config, verifies the
reverse-verified authorization SHA supplied by the executor, and invokes the
byte-pinned TASK03 trainer through `task04_train_bootstrap.py`. It writes a
per-arm exclusive/fsynced start resource attestation, samples GPU telemetry,
keeps all output paths within the predeclared TASK04 root, and refuses an
existing attempt. LR-HIGH additionally requires the LR-LOW completion seal to
have been GitHub reverse-verified. The wrapper does not resume or retry a run.

The wrapper and its model-free contract test are included in the refreshed
TASK04 execution bundle at `/mnt/data/ywj/formal_v23_task04_execution_bundle`.
The derived Parquet/config/run root remains separate at
`/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01`; the wrapper
loads runtime code from the execution bundle rather than assuming it is copied
into that data root. The scientific config, seed/task schedule, trainer,
optimizer, endpoint manifest, and checkpoint rule are unchanged.

## 2026-09-30 fresh live prelaunch audit

This is an evidence/status update only; it does not itself authorize a model
call. Commit `5b77276e6c607aa03d5e72baa861755f2203d079` added
`scripts/formal_v23/verify_task04_live_premodel.py` and a CPU-only CLI/import
regression test. Local and remote model-free suites both pass **19/19** under
the pinned server Python 3.12.14. The first remote test invocation used an
incorrect TASK03 evidence-root environment path and failed six path-dependent
tests; the corrected path points directly at the server's immutable TASK03
root, after which all 19 tests passed. This caused no model/runtime imports,
resource changes, or experiment activity.

The exact 20-file audit bundle at
`/mnt/data/ywj/formal_v23_task04_premodel_audit_5b77276` matched the GitHub
`origin/main` file SHA256 values **20/20**. The live read-only audit on
`lh4090-node031` then passed and wrote
`status/TASK04_FRESH_MODEL_FREE_PRELAUNCH_AUDIT.json`; its exact bytes were
copied back to the evidence tree and matched SHA256
`97fc2ef33ab937870006d0df2bcdd23e0418d814a11cca9cd529ebe64242a5cd`.
The audit verified all 11 frozen source hashes, 12 Qwen3-8B loader files
(16,397,431,693 bytes), six derived artifacts, 40/40 training rows matching
the frozen first-ten-update TASK03 prefix, 10 updates / 160 trajectories per
arm, and 1,280 unique seed-map entries. Both arm configs differ from TASK03
only at the allowlisted JSON pointers and have the frozen LR values. All eight
candidate output roots were absent, no matching TASK03/TASK04 process or
NVIDIA compute process existed, and all eight RTX 4090s reported 0 MiB.
Torch, Ray, and vLLM were not imported; model instantiation/calls,
generation requests, updates, critic calls, teacher forwards, and evaluations
were all zero. The unrelated AgentWorld proxy was preserved.

At the audit time, `/mnt/data` had `1,544,202,039,296` bytes free. The full
Protocol 164 reservation is `409,625,000,000` bytes, projecting
`1,134,577,039,296` bytes free, `34,577,039,296` above the hard
`1,100,000,000,000`-byte guard. The forecast record conservatively charges
each 10-update candidate the entire measured TASK03 20-update interval
(`15,560` seconds, including that run's startup and checkpoint/export), and
each endpoint the slowest measured 40-key TASK03 endpoint (`4,936.1` seconds).
For two training arms and two endpoints this is `40,992.2` seconds
(`11h23m12.2s`), before optional work (none is authorized). No numeric weekly
wall-time cap was found in the current task, Protocol 163/164, or the supplied
weekly plan; this forecast is recorded transparently rather than inventing a
cap. The machine-readable records and their hashes are
`manifests/task04_fresh_model_free_prelaunch_audit_5b77276.json`,
`manifests/task04_walltime_forecast_5b77276.json`, and
`manifests/TASK04_PRELAUNCH_HASHES_5b77276.txt`.

Next: commit and reverse-verify these records/status. Then create a distinct
`TASK04_MODEL_CALL_AUTHORIZED` record bound to the frozen manifest, verified
bundle/runner hashes, this audit, and forecast; reverse-verify that record,
sync its exact bytes to the server, and verify them there. Only then run the
single LR-LOW arm. LR-HIGH remains gated on the completed, sealed, and
reverse-verified LR-LOW result. No retry, resume, cleanup, or optional study.

The stable runtime execution bundle at
`/mnt/data/ywj/formal_v23_task04_execution_bundle` was independently checked
against the Git blob bytes from its pinned commit
`47b59999c83bbad501c33420eadf73e34aa0160d`: all **18 deployed files match**,
with 0 mismatches. Protocol 163 itself is not staged in that runtime bundle
because it is a design document, not an executable dependency. The pinned
remote model-free suite in this exact execution bundle also passes **18/18**.
The complete 18-file hash inventory is
`manifests/task04_execution_bundle_47b599_sha256.json` (SHA256
`acc098a3dfbe618fa2bae07aeafe9eba925bd77226573fb07875023d3389375e`). The
combined live-prelaunch, wall-time, and runtime-bundle inventory is
`manifests/TASK04_PRELAUNCH_HASHES_927e1ae.txt`.

## 2026-09-30 separate TASK04 model-call authorization

After the prelaunch evidence was committed and reverse-verified at
`4ff68482977ef3ec90501e615f3896acfcc00cef`, a separate
`TASK04_MODEL_CALL_AUTHORIZED` payload was committed on GitHub main at
`7aefd1133a51a78bf97a6529ba39101a4d1373bb`. Its SHA256 is
`4b6ac8676549083a19dafa63f2f9d9c772518aaad1583430a3ea2772608d261e`; the
reverse-fetched GitHub blob matched the local bytes, and those exact bytes
were copied to the launcher-required server path
`/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/TASK04_MODEL_CALL_AUTHORIZED.json`, where SHA256 matched again.
The authorization binds the frozen TASK04 premodel manifest, prelaunch audit,
runtime-bundle hash inventory, TASK03 source manifest, and endpoint manifest.
Its only allowed arms are LR-LOW (`5e-7`) then conditional LR-HIGH (`2e-6`),
each 10 updates / 160 fresh rollouts / one 40-key endpoint. It forbids retries,
resume, extra LR, seeds, and optional experiments.

Immediately before launch, `lh4090-node031` reported `/mnt/data` available
space `1,544,202,022,912` bytes. Reserving the full
`409,625,000,000` bytes projects `1,134,577,022,912` bytes free, which is
`34,577,022,912` above the 1.1 TB guard. All eight RTX 4090s had 0 MiB; the
compute-app list and TASK03/TASK04 trainer process scan were empty; all LR-LOW
run/endpoint/compatibility targets remained absent. The copied authorization
file is verified, but the frozen launcher must still perform its own fresh
GPU/disk/output/process gate and stop if it fails. At this point no TASK04
model call, rollout, update, critic, teacher, or evaluation has occurred.
Only the single LR-LOW launch is next; LR-HIGH remains gated on the completed
and reverse-verified LR-LOW seal.
