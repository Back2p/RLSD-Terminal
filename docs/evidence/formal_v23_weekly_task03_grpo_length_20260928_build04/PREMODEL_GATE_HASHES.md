# TASK03 build04 premodel gate index

This index is outside the immutable build04 runtime root. The root's 31-entry
`SHA256SUMS` remains unchanged; preflight and status files are separately
committed below and are intentionally outside that static inventory.

- Remote host: `lh4090-node031`; pinned Python: `3.12.14`.
- Builder source commit: `d082f881ae277a1df8363e87e63d3e97d2078411`.
- Build package commit: `c2c5a7f5912166acd1b93906db19978a2a0d31ec`.
- Package reverse-record commit: `483b321030b2496859c865bb7181ac95c5077af3`.
- GitHub `main` reverse-fetch compared every static file SHA256, including the
  binary Parquet; no base64 text sidecar or UTF-8 transformation was used.
- Premodel manifest SHA256:
  `924665ae364442cbfef457b6d62763aa7368df900a93a66953f6c07d0e561a11`.
- Training Parquet (80 rows, 96,411 bytes) SHA256:
  `7d7a2ecc1f86b893f4615656745dda47e6dcc13af10bc6c12e78caea173fe993`.
- SHA256SUMS SHA256:
  `ded34cc7493b0e9f93640c9b378ca0e588282fead2a09965d49daf5ee2d98d8d`.
- Runtime-import preflight SHA256:
  `871ca3db3a523d5da9f9d5287252bed76270c5e92f2b491dcb7b158f87748bb0`.
- Runtime-matched BASE preflight SHA256:
  `efb2c2fd22cdfc36fd84bd121de561e04dcfa5987fc1ee16f34713810a55139f`.
- `TASK03_PREMODEL_ATTESTATION_PASS` SHA256:
  `6d4020a582b26373819c4f0293be549186e9169e96a9e94ad4a03e0634667e2c`.
- Post-sealer builder `--verify-only`: `TASK03_MODEL_FREE_VERIFY_PASS`; no
  runtime `__pycache__` was created. Model calls, target reward rollouts,
  optimizer updates, critic calls, teacher forwards, blind/formal evaluation
  trajectories are all zero.
- At attestation: free disk `2,035,824,943,104` bytes; projected free after
  the frozen TASK03+TASK04 reservation `1,216,524,943,104` bytes, above the
  `1,100,000,000,000`-byte guard. All eight RTX 4090s were idle.

Earlier model-free attempts build01, build02, and build03 remain preserved and
are not launch inputs. Build02 was rejected after preflight bytecode polluted
its static inventory. Build03 exposed the sealer's omission of the separately
declared training Parquet from reverse-record inventory; build04 adds an exact
inventory helper and regression test. No attempt made a model call.

No `TASK03_MODEL_CALL_AUTHORIZED` record exists yet. This file does not grant
authorization.
