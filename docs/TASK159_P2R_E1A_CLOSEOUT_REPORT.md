# Task159-P2R-E1A Closeout

## 裁定

Task159-P2R-E1A remains `FAILED / ONE_SHOT_CONSUMED`. The run is sealed and was not retried. This closeout changes only code and tests; it creates no new Claim, GPU run identity, or authorization record, and does not invoke `--run-once`.

## 原运行证据（只读核验）

The frozen run root is `/mnt/data/ywj/task159_p2re1_c_smoke_20261024/canary-001`. Its `RUN_STARTED.json`, Claim, consumption marker, result, and Trainer logs remain unchanged. The six entries in the existing `SHA256SUMS.txt` were recomputed and all matched; the manifest SHA256 is `976123479662aa511f88ca69254a042de124f4cc1468b8ae579d4d5f998a1e8d`.

| File | SHA256 |
| --- | --- |
| `RUN_STARTED.json` | `ac93aa2877fc14cdc835ebd3b34fe22bb2001d82f0f71fdc9332ec94f17ae5f6` |
| `TASK159_P2R_E1_C_SMOKE_CLAIM.json` | `828cf4be7ef4df5443ce62db56e9f7824414076921ce6a20cf23c8cabea12802` |
| `TASK159_P2R_E1_ONE_SHOT_CONSUMED.json` | `857f6222aabba102c8c82183fb8e18b927a9230bf727debab4a0f35dbd281bb5` |
| `TASK159_P2R_E1_C_SMOKE_RESULT.json` | `d59ebbab2e6124c198a7f14fbbe2ca439980337e5e3123f007e3ced9315a6f5b` |
| `logs/trainer.stderr.log` | `5579af732e45f80866bddedaa431b284d389089f0fd29b17b1e1b627c58a01df` |
| `logs/trainer.stdout.log` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

The Trainer exited with code 1 at `import hydra` (`ModuleNotFoundError`). It had not loaded model weights or started Ray; the result records zero rollouts, zero Critic events, zero optimizer events, and no checkpoint/export artifacts. No reward was obtained. The one-shot marker, Claim, and `RUN_STARTED` are present and remain consumed.

The runner then raised a secondary closeout exception because `sums.flush()` and `os.fsync()` were called after the `with` block had closed the file. The already-written result and six manifest entries were independently read and hash-checked. At closeout, Task159 Trainer/Ray/Apptainer processes were absent and all eight GPUs reported 0 MiB used.

## 定向修复

1. `turn_credit_pilot_train.py` now imports Hydra only in the `--config-dir` composition branch. A materialized `--resolved-config` uses OmegaConf directly.
2. The runner now preserves the active venv launcher path instead of resolving it to the underlying CPython binary. The historical child command had discarded `/mnt/data/ywj/rlsd_terminal_runtime08/venv`; with the recorded `PYTHONPATH`, that bare interpreter could not discover even OmegaConf. The resolved executable identity is still checked, and the venv launcher plus prefix are recorded separately.
3. A production `--startup-check` loads the resolved config, runs SkyRL config validation, imports the Task86 registration/capture and Trainer startup modules, and verifies that Ray and CUDA remain uninitialized and no model/trainer is instantiated. The runner invokes it with the exact Python launcher, cwd, and child environment before creating run directories or writing Claim/consumption markers. A passing startup receipt is stored before the one-shot boundary.
4. SHA256 closeout writing now flushes and fsyncs while the manifest file is still open.

## 回归结果

- Authorized server Python 3.12.14: 6 targeted tests passed, 41 deselected. Coverage includes the no-Hydra resolved-config branch, exact Python/cwd/environment forwarding, fail-closed startup result checks, SHA256 manifest contents, and existing one-update config/identity contracts.
- Real Trainer startup check on the authorized server: `PASS`; resolved config SHA matched `05270f0b09b626ed484f7c828a8f370d20deca9dc9be768e7242487b81ef80e2`; Python launcher was the frozen venv; production cwd and Task86 `PYTHONPATH` matched; Ray initialized=false, CUDA initialized=false, model_loaded=false, trainer_instantiated=false.
- Local Python AST parse and `git diff --check`: pass.
- No model load, CUDA initialization, Ray initialization, training, optimizer update, or `--run-once` occurred during this repair.

## 新执行身份

- Branch: `codex/task159-p2r-e1a-closeout`
- Code commit: `0f9b6af96b544c363a9878f2f34dd880e7ada682`
- Base: Task159-P2R-E1A preparation branch at `6867771aa9407e9a4dd0becb9745d83de3c81855`
- Changed files: Trainer entrypoint, Task159 smoke runner, and targeted smoke tests.
- Original Task159-P2R-E1A run state: unchanged, `FAILED / ONE_SHOT_CONSUMED`.

## 后续边界

This repair establishes an offline startup and closeout regression path; it does not authorize another GPU execution. Any future run requires a new, separate Supervisor decision and must not reuse the consumed run identity or reinterpret this historical failure.
