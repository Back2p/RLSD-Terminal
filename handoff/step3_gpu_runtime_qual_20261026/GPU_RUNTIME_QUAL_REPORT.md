# Step3 GPU Runtime Qualification — 2026-10-26

## Verdict

`GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED`

The Step3 model weights loaded in all four vLLM tensor-parallel workers, and vLLM completed its engine profile/KV-cache/warmup stage. The qualification then stopped at the post-load effective-config assertion: the checker read `enforce_eager=False` from a field lookup that did not reflect the constructor argument. The launch log says eager mode was enabled, and the frozen call passed `enforce_eager=True`. Because the checker stopped before the CUDA UUID and worker-PID crosswalk, runtime worker-to-physical-GPU identity was not verified. The run therefore cannot be accepted as `GPU_RUNTIME_QUAL_PASS`.

The unique Claim is consumed. There was no generation, Terminal action, Verifier call, DEV40 slot, or training. No retry or second engine initialization was performed.

## Frozen execution identity

- Authorization: [Issue #31, comment 6401729864](https://github.com/Back2p/RLSD-Terminal/issues/31#issuecomment-6401729864)
- Run ID: `task117-step3-gpu-runtime-qual-20261026`
- Execution branch / commit: `codex/step3-gpu-runtime-qual-20261026` / `278f496938df57787f1b320ada71a84d3456c3b4`
- Runner SHA256: `9d3c6606d63a4550eaf995a6f3551fe3f72a9efeffa324d39bd6b2412a5dcb07`
- Config SHA256: `41ae06b77be703ad0c9ec2c83b595ea66737f5c839b144ac85998e5849e84e8c`
- vLLM / Torch / Python: `0.9.2` / `2.7.0+cu128` / `3.12.14`
- Model: Step3 `global_step_3`, `model.safetensors` SHA256 `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`
- Model identity label remains `INIT_IDENTITY_UNPROVEN`.
- Engine contract: BF16, TP=4, max model length 36608, GPU memory utilization 0.40, max sequences 4, max batched tokens 4096, chunked prefill on, prefix caching off, eager requested, remote code off.

## What happened

1. The initial CPU preclaim on commit `578463d` stopped before Claim creation because the script passed a string to vLLM 0.9.2's integer device-ordinal parser. No GPU context or Claim was created by that attempt.
2. The parser call was corrected to use integer ordinals in commit `278f496`. The targeted local suite passed `16/16`; the live server CPU preclaim then passed with `torch.cuda.is_initialized=False` and `ray.is_initialized=False`.
3. At preclaim, the four authorized RTX 4090 UUIDs matched host indices 0–3 and PCI order; all showed 0 MiB and 0% utilization with no compute processes. Available RAM was about 476 GiB and `/mnt/data` free space about 525 GiB. The output root and Claim were absent.
4. The one live preclaim re-read the complete Step3 export once. The 32,762,987,816-byte weights file matched its frozen SHA256; the export manifest and all metadata file hashes also matched.
5. The runner created the exclusive Claim, started one vLLM 0.9.2 BF16/TP=4 engine, and loaded the model in worker ranks 0–3. Logs report each rank loading weights, approximately 3.8244 GiB model footprint per rank, and completion of engine profile/KV-cache/warmup.
6. The post-load checker raised `QualificationError` because its `getattr(vllm_config, "enforce_eager", False)` observation was `False`, differing from the frozen requested value `True`. The same launch log reports eager mode enabled. The exception occurred before CUDA UUID enumeration and worker identity RPC, so no `GPU_UUID_WORKER_MAP.json` was produced.
7. The runner called `llm.llm_engine.engine_core.shutdown()`, exited with code 3, wrote a failure receipt, and did not retry.

## Resource release and scope

- Claim consumed: yes; Claim mode `0600`, server owner UID `1002` (`ywj`).
- vLLM worker PIDs recorded in launch log: `1123038`–`1123041`; driver PID: `1122654`.
- Shutdown event: recorded. Failure receipt: `cleanup_error=null`, no owned child processes remaining, no task GPU process rows at receipt.
- Post-run `nvidia-smi`: all 8 GPUs reported 0 MiB; compute-app list empty; the qualification PIDs were absent.
- Generation calls: 0. Terminal calls: 0. Verifier calls: 0. DEV40 slots: 0. Training updates: 0.
- Physical worker UUID mapping: `NOT_VERIFIED`; do not infer it from the preclaim PCI plan or GPU activity samples.
- DEV40 remains unauthorized by this qualification.

## Evidence

Raw server artifacts are preserved under [`evidence/`](evidence/):

- [`GPU_RUNTIME_QUAL_CLAIM.json`](evidence/GPU_RUNTIME_QUAL_CLAIM.json) — SHA256 `843dc0ae3b22bed22b517668a1f609d7a8caa500ff63a7744ca6a6361633da7e`
- [`FAILURE.json`](evidence/FAILURE.json) — SHA256 `6f40e22493ffe752681678e109bebbb9f98ba4a336a8377c307b2886cf6dbb26`
- [`MODEL_ENGINE_STARTUP_RECEIPT.json`](evidence/MODEL_ENGINE_STARTUP_RECEIPT.json) — SHA256 `ac8c77fa5c0bcd9ddbf84c51f30b70722e9f557d78cd8eea7185091f1e86851d`
- [`qualification.log`](evidence/qualification.log) — SHA256 `b848178e3b9ca24e68ea5bb54566d9f4b7ae519d0e7b3708a6aa19ac5c7c2ecd`

`GPU_UUID_WORKER_MAP.json` is intentionally absent: the post-load assertion stopped execution before that mapping check. Do not create a synthetic replacement.

## Decision boundary

This run establishes that the Step3 HF weights can be read and loaded by vLLM 0.9.2 on the authorized four-GPU allocation far enough to complete model loading and engine warmup. It does **not** establish a passing runtime qualification because the final effective-config check failed and worker UUID mapping was not collected. The Claim remains consumed. No new run is authorized by this report; DEV40 remains a separate future decision.
