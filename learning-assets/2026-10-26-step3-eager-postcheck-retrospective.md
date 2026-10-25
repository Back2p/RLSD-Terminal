# Step3 vLLM eager post-check false failure

- Date: 2026-10-26
- Layer: runtime configuration contract / post-check ordering
- Disposition: `CPU_POSTCHECK_ADAPTER_PASS`; the previous GPU Claim remains consumed and failed.

## Incident

The post-load checker queried `vllm_config.enforce_eager` with a default of `False`. In the pinned vLLM 0.9.2 source, the field belongs to `vllm_config.model_config`; the top-level `VllmConfig` does not declare it. The fallback therefore converted a field-path mismatch into a plausible runtime value. The old receipt did not preserve the live `model_config.enforce_eager` value, so that historical value remains `HISTORICAL_EFFECTIVE_VALUE_NOT_SAVED`.

## Repair and evidence

- Read `model_config.enforce_eager` strictly; missing or non-bool values fail closed. Effective-config accessors no longer use fabricated defaults.
- Persist the read-only CUDA-visible UUID and vLLM-worker/NVML PID mapping before comparing effective config values, so a later assertion cannot erase useful mapping evidence.
- Statically verified the pinned V1/MP `collective_rpc` path and cloudpickle callback dispatch; callback serialization and fixture-based rank/PID/UUID checks passed. No engine, RPC, worker callback, CUDA context, or Claim was started.
- Server Python 3.12.14 / vLLM 0.9.2: 23/23 CPU tests passed; `torch.cuda.is_initialized()` was false. Source and test evidence is in `handoff/step3_eager_postcheck_20261026/`.

## Boundary and lesson

This proves the checker contract and future evidence ordering only. It does not establish the historical live eager value, GPU UUID-to-worker mapping, GPU qualification, or DEV40 score. Never coerce a missing runtime field to a valid-looking default; preserve observed values and report checker-contract failure separately from engine behavior.

## Interview version

I traced a failed GPU runtime qualification to a post-check reading a configuration field from the wrong object, with a default that concealed the schema mismatch as `False`. I checked the pinned vLLM source, moved the read to `ModelConfig`, made missing or mistyped fields fail explicitly, and reordered the future post-check to persist worker/GPU identity evidence first. The fixed server CPU suite passed 23/23 without initializing CUDA. The prior live value was not saved, so I did not retroactively call the failed qualification a pass or claim that worker mapping had been verified.
