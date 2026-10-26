# Task39 current execution status

Last updated: 2026-10-26 (Asia/Shanghai)

## State

`CPU_PREPARATION_IN_PROGRESS / CURRENT_GPU_AUTHORIZATION_REQUIRED`

- A/C Task39 code and local contracts are being prepared on branch `codex/task39-rebuilt-env-matched-ac-20261026`.
- No GPU Claim has been created; no Task39 model load, Ray/CUDA initialization, rollout, training, or evaluation has run.
- Task37 remains `EVAL_ASSET_NO_GO`; Task159–162 and all prior Task117 runs remain unchanged.
- Current user context authorizes Task39 conditionally, but the earlier weekly 8×4090 permit expired 2026-10-25. Before a training Claim, a new current authorization must explicitly bind the eight GPU UUIDs, A/C training scope, and evaluation scope/time. No authorization record is fabricated by Codex.

## Local evidence so far

- Python compilation: passed for the Task39 Trainer integration, materializer, launcher, and runner.
- Task39 focused CPU contracts: 19 tests passed (training contracts, zero-advantage accounting, locked environment metadata contract, and fail-closed GPU-container inspection).
- Production server `--startup-check`, remote artifact materialization, live resource snapshot, GPU UUID/device occupancy, and current authorization: **not yet run/verified in this status file**.
- A local broad test invocation could not collect several existing tests because the local environment has no Torch and does not put the repository `scripts/` directory on `sys.path`; this is an environment limitation, not counted as a pass. The production server venv is the required environment for those checks.

## Next steps (all before any Claim)

1. Freeze the execution commit and transfer that exact clean checkout to the server.
2. Materialize the two resolved configs and manifests on the server from the exact source V12 config, Task36 R0 manifest, Task86 source schedule/Parquet, and locked Task39 environment manifests. Rehash the 8 TRAIN SIF files in the single materialization pass.
3. Run the Task39 runner `--preflight-only` separately for A and C using the production venv, real SkyRL cwd/PYTHONPATH, and production Trainer `--startup-check`; capture fresh GPU, Docker allocation, RAM, and disk evidence. This is CPU-only and creates no Claim.
4. If all gates pass, obtain/validate a current explicit 8-GPU authorization before any Claim. If a resource, permission, or scientific-identity hard block remains, stop before consumption.
5. Only then use the two isolated one-shot training identities sequentially, A then C; do not inspect held-out task contents until both model checkpoints are frozen.

