# TASK03 build04: bytecode and reverse-inventory recovery

Date: 2026-09-28

## Incident and evidence boundary

The build02 package and premodel attestation were preserved, but a later
read-only `--verify-only` found `SHA256SUMS does not cover the exact TASK03
file inventory`. The runtime import probes had created `runtime/__pycache__`
inside the frozen root. Therefore build02's earlier attestation is historical
engineering evidence only; it is not a launch gate and cannot authorize a
model call.

While preparing the next exact reverse record, review of the sealer exposed a
second contract defect: `artifacts.training_parquet` is declared separately
from `artifacts.files`, but the reverse-record inventory helper omitted it.
This made the correct static package inventory disagree with the validator's
expected set. The build03 attempt and its GitHub package commit are preserved;
they are not launch inputs.

No model, rollout, optimizer, critic, teacher, or evaluation activity occurred
in either attempt.

## Narrow engineering repair

Only model-free packaging/evidence plumbing changed:

1. Use a new unique build04 root; do not resume, overwrite, or delete build01,
   build02, or build03.
2. Set `PYTHONDONTWRITEBYTECODE=1` in the sealer's child-process environment so
   runtime imports cannot mutate the frozen inventory.
3. Construct the reverse-record file inventory from both
   `artifacts.files` and the separately declared `training_parquet`, plus the
   package manifest and `SHA256SUMS`; require the Parquet's exact frozen path.
4. Add a regression test that requires this inventory to include the binary
   training Parquet.

No model/config/data/schedule/runtime algorithm, optimizer, sampling, evaluation
contract, or scientific parameter changed.

## build04 verification

- Main source fix: `d082f881ae277a1df8363e87e63d3e97d2078411`.
- Package commit: `c2c5a7f5912166acd1b93906db19978a2a0d31ec`.
- Package reverse-record commit: `483b321030b2496859c865bb7181ac95c5077af3`.
- Premodel gate evidence commit: `8f4c580e0b2eb3fe19f5b7e77a554b3fb50f4a7f`.
- Manifest SHA256: `924665ae364442cbfef457b6d62763aa7368df900a93a66953f6c07d0e561a11`.
- Parquet SHA256: `7d7a2ecc1f86b893f4615656745dda47e6dcc13af10bc6c12e78caea173fe993`
  (96,411 bytes; 80 rows).
- GitHub `main` reverse-fetch verified each of the 31 `SHA256SUMS` entries,
  including the original binary Parquet; the reverse record and all three
  model-free preflight/attestation files were then committed and reverse-
  compared exactly.
- Pinned Python 3.12.14 tests: 19/19 PASS locally and remotely.
- Sealer: `TASK03_PREMODEL_ATTESTATION_PASS`, SHA256
  `6d4020a582b26373819c4f0293be549186e9169e96a9e94ad4a03e0634667e2c`.
- Post-sealer verifier: `TASK03_MODEL_FREE_VERIFY_PASS`; runtime bytecode
  inventory remains clean.
- Attestation disk free: `2,035,824,943,104` bytes; projected after the
  frozen TASK03+TASK04 reservation: `1,216,524,943,104` bytes, above the
  `1,100,000,000,000`-byte guard. All eight RTX 4090s were idle.
- Model calls, reward rollouts, optimizer updates, critic calls, teacher
  forwards, blind/formal evaluation trajectories: all zero.

## Remaining gate

This evidence does **not** authorize a launch by itself. After this status and
the evidence hashes are reverse-verified, perform one fresh remote
`--verify-only` and host/process/GPU/disk check. Only if it passes, create a
separate `TASK03_MODEL_CALL_AUTHORIZED` status record binding this exact
manifest and attestation, commit and reverse-verify it, then run only the
Protocol 159 runtime-matched BASE endpoint. No model call is allowed before
that separate authorization exists on GitHub main and is copied back exactly.
