# Monday HINDSIGHT Gate — Ray Socket Path Correction

Date: 2026-09-26

Status: PRE-MODEL STARTUP CORRECTION; HINDSIGHT METHOD GATE NOT YET RUN

## 1. Preserved failure

The first frozen HINDSIGHT launcher attempt,
`hindsight_actor_mask_gate1_dev4_20260926`, failed during `ray.init` before
any target-model generation request. The exact failing Unix socket path was
110 UTF-8 bytes, exceeding the Linux AF_UNIX limit of 107 bytes. The
append-only event is
`docs/evidence/formal_v23/monday_n36_pilot/method_gates/hindsight_actor_mask_gate1_startup_failure.json`.
Its preserved log SHA256 is recorded in that event. Counters are all zero:
target-model requests, rollouts, optimizer updates, critic calls, teacher
forwards, and evaluation trajectories. This is not an algorithm/method-gate
failure and does not create a reward outcome.

## 2. Narrow runtime-only correction

Prepare a distinct HINDSIGHT attempt with new config, manifest, run, log,
scratch, and Ray temporary paths. Preserve the failed attempt unchanged. Use a
short, fresh path `/tmp/mh1` for `RAY_TMPDIR` and set `TMPDIR`, `TMP`, and
`TEMP` to `/tmp/mh1/tmp`; record and validate the full expected Ray socket path
is below 107 bytes before launch.

All scientific and training settings remain exactly those of the frozen
HINDSIGHT DEV4 gate: Qwen3-8B, frozen DEV4 rows/guidelines, seed 17, SP2,
vLLM TP4, H8, 16 fresh rollouts, one optimizer update, same common worker,
same method formula, no resume. This change is only temporary-path plumbing.
Do not reuse any data, weights, or rollouts from the failed pre-model launch.

## 3. Required prelaunch checks

- Re-run model-free checks for clean output paths, exact frozen config inputs,
  row-alignment and actor-mask attestations, model identity, storage guard,
  and zero GPU allocations.
- Confirm the new Ray root and its `tmp` child do not exist before creation.
- Validate both Ray socket path and any process temporary directory below the
  OS socket-path limit where applicable.
- Freeze the new config and attempt manifest in GitHub main, then fetch them
  back and verify hashes before model invocation.
- Do not run HINDSIGHT_RLSD until HINDSIGHT passes its method gate.

## 4. Frozen fresh attempt

The distinct startup-fixed HINDSIGHT config and attempt manifest are now
frozen for `hindsight_actor_mask_startupfix1_dev4_20260926`:

- config SHA256: `f4fa9fa76e06abcd8cbeec053b59dfd5dd6f308f185ec2014748990ace1ea00d`
- attempt-manifest SHA256: `ee348c2f2cf148a077b86a2378d0a7480c9a2f33be542f1c3d13b17997fe3068`
- short-path launch script SHA256:
  `aaca1cae5f5eb8058e8295a3f3e8577f0fea7e1c386b85710e2659074581ee69`
- prepare helper SHA256:
  `3eb6707bb73efd8a64665bd5aeb026ca104c17da2b1427575d680ef606f8687a`
- authorizing CURRENT_TASK main before the frozen artifact commit:
  `430a5eeda4f8a83635fc388449a3eb55956b8b04`

The model-free preflight passed with the short Ray socket probe at 78 bytes
and `TMPDIR` probe at 12 bytes. The fresh attempt manifest records all model,
rollout, critic, teacher, optimizer, and evaluation counters as zero before
launch. This freezes configuration only; it is not a gate result.

## 5. HINDSIGHT gate acceptance

The gate still requires the frozen one-update profile and 16 fresh rollout
rows; finite policy loss; exact one optimizer update; correct HINDSIGHT credit
mechanism; critic diagnostics as specified by the current task; and no blind
or formal evaluation. A Ray startup failure before a model request is recorded
separately as infrastructure/startup evidence and never as reward zero.

After HINDSIGHT passes, continue to HINDSIGHT_RLSD with the same common worker
and runtime profile, then seed17 N=36 only after all four gates pass.

## 6. Scope limits

Do not change the model, training pool, split, seed, H8, sampling, optimizer,
sequence parallelism, tensor parallelism, credit implementation, or rollout
budget. Do not delete or overwrite the first HINDSIGHT startup evidence. This
correction does not alter Batch-3 deferral, blind-evaluation prohibition, or
Terminal-Bench status.
