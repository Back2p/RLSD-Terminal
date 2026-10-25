# Step3 Eager Post-check RCA — CPU-only

## Verdict

`CPU_POSTCHECK_ADAPTER_PASS` for the checker contract only. The consumed GPU Runtime Qualification Claim remains `GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED`; this work did not create a Claim, initialize a vLLM engine, issue an RPC, load the model, or use a CUDA context. It does not authorize another GPU run or DEV40.

## Root cause and historical evidence boundary

The R3 checker read `getattr(vcfg, "enforce_eager", False)`. In the server's pinned vLLM 0.9.2 source, `ModelConfig.enforce_eager` is a `bool` field (`vllm/config.py:306`), while `VllmConfig` contains `model_config` and does not declare a top-level `enforce_eager` field (`vllm/config.py:4296–4328`). `EngineArgs.create_model_config()` passes `enforce_eager=self.enforce_eager` into `ModelConfig` (`vllm/engine/arg_utils.py:956–976`). Thus the old lookup's default could report `False` merely because it queried the wrong object.

The archived R3 receipt did not save the live `model_config.enforce_eager` value (`effective_engine_config` is null in the failure record), so the historical instance value is **`HISTORICAL_EFFECTIVE_VALUE_NOT_SAVED`**. The qualification log records the frozen constructor argument and vLLM startup log as `True`, but this CPU audit cannot reconstruct the discarded in-memory object or retroactively turn R3 into a pass.

## Repair

- `_effective_engine_config()` now reads `vllm_config.model_config.enforce_eager` and requires an exact `bool`; missing or wrong-typed values raise `CHECKER_CONTRACT_BLOCKED`. It no longer turns an absent field into a plausible `False`.
- Effective config reads no longer use fallback defaults. The CPU contract also verifies the field ownership for the other observed values: model/dtype/length/trust in `ModelConfig`, tensor-parallel/backend in `ParallelConfig`, cache budget/prefix caching in `CacheConfig`, and sequence/token/chunked-prefill limits in `SchedulerConfig`.
- After a future `LLM()` constructor returns, the runner now records the CUDA-visible UUID crosswalk, calls the read-only worker identity RPC, validates and persists the worker/PID/UUID map, and only then compares effective engine settings with the frozen contract. This preserves identity evidence if a later configuration assertion fails; it does not relax the final all-checks-pass requirement.
- `_require_collective_rpc()` fails closed if the constructed engine does not expose the required callable.

## Pinned vLLM 0.9.2 source review

Read directly from `/mnt/data/ywj/rlsd_terminal_runtime08/venv/lib/python3.12/site-packages/vllm` on `lh4090-node031`; the CPU suite statically parsed these installed sources, and their SHA256 values were recorded separately:

| Installed source | Relevant contract | SHA256 |
| --- | --- | --- |
| `config.py` (`ModelConfig:230–306`; `VllmConfig:4296–4328`; `CacheConfig:1483+`; `ParallelConfig:1770+`; `SchedulerConfig:2087+`) | Eager belongs to `ModelConfig`; other config fields belong to their respective sub-configs; no top-level `VllmConfig.enforce_eager` declaration | `a56ee4c724bd69be5d248f9e4945cfa0c6d97236af9f3766c2793d2d3ca8e037` |
| `engine/arg_utils.py:956–976` | `EngineArgs` transfers `enforce_eager` into `ModelConfig` | `7b27b861a0b3bf8fa4017103a4c7d8eb53dc3fef9c550760f5eb9ba5e8879ffe` |
| `engine/llm_engine.py:2090–2101` | With `VLLM_USE_V1=1`, the public `LLMEngine` alias selects V1 | `5b9dfe8024b354fdcf7e04652735c86d37ba8d7a4d63479b0bb5acc4fa57dbfd` |
| `v1/engine/llm_engine.py:313–318` | V1 `LLMEngine.collective_rpc(method, timeout, args, kwargs)` delegates to `engine_core.collective_rpc` and returns a list | `40743a7b8a0d81c17776f6b6013bb3821461b76861fc7ef06e5af0bbe40f4760` |
| `v1/executor/multiproc_executor.py:170–189, 510–517` | MP executor accepts the callback, serializes it with `cloudpickle`, deserializes it in each worker, and binds the worker object as its first argument | `da99b9115091d2b7fb886ccddb31fb0f9fe95a6af2d4b372778a8b4efb03638e` |

`_worker_device_identity(worker)` is a module-level one-argument callback and passed a `cloudpickle` round-trip test. Its body was not invoked. The existing CPU mapping validator checks four unique logical ranks, local CUDA index ↔ UUID agreement, authorized UUID membership, and NVML PID ↔ UUID evidence, with positive and negative fixtures. This validates the interface and checker only; it is **not** live worker-to-GPU evidence.

## Verification

- Server interpreter: `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`; vLLM distribution: `0.9.2`.
- `CUDA_VISIBLE_DEVICES=""`; `py_compile` passed; full targeted suite: **23/23 PASS**. Log: [`CPU_TEST_LOG.txt`](evidence/CPU_TEST_LOG.txt), SHA256 `7ad1e3decaa31109e5d9b584aadbc2a75613d36262950d5c0ec057476a7dcf78`.
- Post-test probes: `torch.cuda.is_initialized() == False`; a separate script-import probe found neither `ray` nor `vllm` imported. The suite did not construct an Engine/worker or invoke RPC, model, or evaluation code.
- The new regression cases cover nested `ModelConfig.enforce_eager=True` despite a conflicting top-level fixture value; actual `False` versus frozen `True`; missing and non-bool eager fields; another engine-field mismatch; RPC absence; callback serialization/signature; installed V1/MP source contract; worker map evidence being persisted before effective-config comparison; and existing rank/PID/UUID negative controls.

## Scope boundary

R1/R2/R3 evidence and the consumed qualification Claim are unchanged. The CPU result does not establish actual CUDA eager mode, live TP worker UUID mapping, BF16/TP=4 runtime qualification, or Step3 capability. DEV40 remains `NOT_RUN`; `INIT_IDENTITY_UNPROVEN` remains in force. Any future GPU qualification requires a new, separately reviewed authorization and run identity.
