# Claim and exit evidence — Step3 GPU Runtime Qualification

- Run: `task117-step3-gpu-runtime-qual-20261026`
- Claim path: `/mnt/data/ywj/task117_step3_gpu_runtime_qual_20261026/status/GPU_RUNTIME_QUAL_CLAIM.json`
- Claim SHA256: `843dc0ae3b22bed22b517668a1f609d7a8caa500ff63a7744ca6a6361633da7e`
- Claim file: mode `0600`, owner UID `1002` (`ywj`).
- Runner exit code: `3`.
- Final status: `GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED`.
- First fatal exception: `QualificationError` in `_effective_engine_config()`; checker observed `enforce_eager=False` and rejected the frozen engine contract (`enforce_eager=True`).
- Model load and engine warmup: completed in vLLM TP ranks 0–3 before the checker exception.
- Engine shutdown: `llm.llm_engine.engine_core.shutdown()` event recorded.
- Cleanup receipt: `cleanup_error=null`; no owned child processes remaining; no task compute-process rows at receipt.
- Fresh post-exit `nvidia-smi`: all devices reported 0 MiB; compute-app list empty; driver and four worker PIDs absent.
- Generation / Terminal / Verifier / DEV40 / training: all `0`.
- Worker UUID map: not written because mapping verification was never reached; runtime worker-to-UUID binding remains unverified.

The Claim and original failure/receipt/log files are retained unchanged in `evidence/`. No retry, resume, second engine initialization, DEV40, or unrelated process cleanup was performed.
