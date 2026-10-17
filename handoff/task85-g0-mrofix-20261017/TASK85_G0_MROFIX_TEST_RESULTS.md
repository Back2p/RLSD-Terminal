# Task85 G0 MROFix — test results

Final verification was rerun on 2026-10-17 in the pinned server venv at `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` with `CUDA_VISIBLE_DEVICES=` and bytecode writes disabled. The real-data test loaded only Qwen3 tokenizer assets; it did not instantiate model weights. Runtime identity observed during this rerun: Python 3.12.14, torch 2.7.0+cu128, Ray 2.44.0, torchdata 0.11.0, transformers 4.53.0.

| Suite | Result | What it covers |
|---|---:|---|
| Task85 composed-runtime tests | **30/30 PASS** | Fixed sampler, manifest/hash binding, real Task83 entrypoint resolution (training `main` stubbed), trainer-class builder and MRO, actual Task83 `PromptDataset`/`StatefulDataLoader`, two frozen-order batches/no third batch, non-diagnostic Mixin behavior, ordinary Task83 final-export behavior retained, runtime UUID freshness binding, B1 stop-before-scoring/update, and Task85 no final export/checkpoint |
| Accepted Task84-R2a regression suite | **64/64 PASS** | Existing identity/probability/action-mask/packing/worker/sync fail-closed regressions; rerun unchanged as dependency regression |
| Total rerun | **94/94 PASS** | Separate CPU-only invocations; no GPU execution |

The frozen Task83 parquet test verified file SHA256 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`, loaded the exact Qwen3 tokenizer in `current_thinking` mode, then passed the real Task83 `build_experiment_classes()` path. Its resulting MRO is recorded in `TASK85_G0_MROFIX_REAL_DATASET_EVIDENCE.json`. The actual loader returned two four-row batches with the same ordered task IDs and equal per-task canonical hashes of `(prompt, env_class, env_extras)`. The sampler then reported `StopIteration` after those two batches. The four per-task input hashes are `d4804233…e806a1`, `13c31ffa…f3a208`, `e1d7c8f2…c47fc3`, and `c1f23125…22f956` (full values are in the evidence JSON).

The final commands used the staged candidate trees and explicitly supplied the composed-source import roots (the first dry invocation omitted `PYTHONPATH` and failed during test-module import before running assertions; it did not run model code). The corrected final invocations were:

```text
TASK85_TEST_FROZEN_PARQUET=<frozen train20_seed17.parquet>
TASK85_TEST_TOKENIZER_PATH=<local Qwen3-8B tokenizer directory>
TASK85_TEST_ACTION_FORMAT_DIR=<frozen action-format script directory>
PYTHONPATH=<task85_composed>:<task83 n20_exec>
CUDA_VISIBLE_DEVICES= HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
python -B -m unittest discover -s <task85 tests> -p 'test_task85*.py' -q

CUDA_VISIBLE_DEVICES= HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
python -B -m unittest discover -s <accepted R2a tests> -p 'test_*.py' -q
```

The final exact-source Task85 suite, including the entrypoint-resolution and ordinary-export-preservation tests, completed in 62.606s; the unchanged R2a suite completed in 0.233s. The missing-`PYTHONPATH` dry invocation is documented for reproducibility and is not counted as a test failure in either suite.

The B1 orchestration test ran the production `RayPPOTrainer.train()` method and the production Task83 post-train Mixin hook with only generator/Ray/optimizer resource boundaries stubbed. It counted one B0 postprocess/scoring/update path and one B1 generation path. After B1: second postprocess `0`, second training-input conversion/scoring `0`, second optimizer `0`, eval `0`, checkpoint `0`, HF export `0`. The single stubbed optimizer call is a control-flow fixture, **not** a real optimizer run.

The runtime UUID test used fresh CPU-generated UUID fixtures passed through the production slot-binding method: 16/16 slots per batch, 32 globally unique UUIDs, B0/B1 sets disjoint, and manifest slot labels kept separate from actual UUIDs. It does not claim real rollout UUIDs exist; no real rollouts ran.

During test development, one MRO expectation omitted the outer `TurnCreditTrainer` class and the CPU loop fixture omitted fields expected by the real trainer. The later ordinary-export preservation test also needed its temporary config to include `global_step` and an `export_path`; a focused invocation additionally needed the frozen action-format script directory on `PYTHONPATH`. These are test-fixture/launch-environment corrections, not production failures. After correcting them, the final exact-source 30-test Task85 suite and the unchanged 64-test R2a suite passed. No production algorithm or Task83 historical source was changed in response to these harness corrections.

## Still UNKNOWN (requires separately authorized real run)

- Task85 actual runtime construction inside Ray worker processes.
- Real generator/environment initialization and 32 real UUIDs.
- Actual FSDP/NCCL one-update behavior, checkpoint/export behavior under production Ray, and vLLM weight-sync/readback.
- GPU or model-level execution; these are deliberately outside this CPU-only task.
