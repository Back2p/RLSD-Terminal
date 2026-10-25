# Step3 Q3 GPU qualification: Torch/NVML UUID representation mismatch

- Date: 2026-10-26
- Project/context: RLSD-Terminal Step3 vLLM 0.9.2 BF16/TP4 runtime qualification
- Status: unresolved for worker identity; Q3 is closed as `MAPPING_UNVERIFIED / ONE_SHOT_CONSUMED`
- Affected layer: CUDA runtime identity adapter / post-load qualification
- Severity/impact: engine loaded and warmed once, but physical TP-worker mapping and effective-config postcheck were not certified; no DEV40 score

## Executive summary

The Q3 CPU gates and full model hash passed, and vLLM constructed the Step3 engine and completed warmup. The first CUDA identity check compared Torch's device UUID strings to NVML-style UUID strings; the hexadecimal IDs and order matched, but Torch omitted the `GPU-` prefix. The strict checker stopped before worker `collective_rpc`, so this confirms a string-representation mismatch but does not prove rank/PID-to-physical-GPU mapping. The one-shot Claim remains consumed and was not retried.

## Expected versus actual

- Expected: four runtime UUID values exactly match the four authorized `GPU-<uuid>` strings, then worker RPC and effective config are checked.
- Actual: Torch returned the same UUIDs in the same order without the `GPU-` prefix; exact string equality failed.
- Minimal reproduction: compare the `torch.cuda.get_device_properties(i).uuid` values in `evidence/run/MODEL_ENGINE_STARTUP_RECEIPT.json` with `authorized_gpus.uuids` in the Q3 config/Claim.

## Evidence

- Error: `CUDA local-index UUID mapping differs from authorized order` at `cuda_runtime_uuid_mapping`.
- Runtime: Python 3.12.14, torch 2.7.0+cu128, vLLM 0.9.2; one BF16/TP4 engine construction and warmup completed.
- Confirmed: model SHA matched; engine was shut down; no Q3 child processes or compute-app rows remained; no generation or evaluation ran.
- Unknown: whether the four TP workers mapped rank-by-rank to the authorized physical GPUs; effective `model_config.enforce_eager` was not reached.

## Causal chain

```text
authorized NVML UUIDs → CUDA_VISIBLE_DEVICES 0,1,2,3 → vLLM engine ready
→ Torch UUID strings omit `GPU-` → strict equality rejects
→ worker RPC not called → physical TP mapping remains unverified
```

## Root cause and fix

- Root cause: the post-load checker assumed Torch and NVML serialize UUIDs identically; actual runtime output differed only by the `GPU-` prefix.
- Why the observed fix is not yet applied: Q3 is one-shot and already consumed. No code change can retroactively turn its receipt into a PASS or authorize another engine start.
- Remaining work, if separately authorized: use a documented strict UUID normalizer that preserves the 128-bit value, then verify each worker rank/PID against NVML before certifying the mapping. Do not infer the worker map from the host PCI ordering alone.

## Verification

- Original reproduction: captured in the Q3 startup receipt and qualification log.
- Boundary/counterexample: CPU unit tests cover wrong/duplicate UUID rejection; Q3 provides the first live Torch UUID formatting sample.
- Regression check: after a separately authorized code change, test both prefixed and unprefixed representations map to one canonical UUID and still reject wrong UUIDs; this must not be used to retry Q3.
- Remaining limitation: `MAPPING_UNVERIFIED`; `enforce_eager` effective-value check not reached.

## Transferable principles

1. Normalize hardware identifiers at the adapter boundary, but retain strict equality on canonical identities.
2. A loaded engine is not proof of physical device assignment; persist worker-level rank/PID/UUID evidence.
3. In one-shot experiments, record the exact stage reached and preserve the distinction between engine readiness and qualification PASS.

## Interview asset

### 30-second version

I ran a one-shot GPU qualification for a fixed Step3 vLLM engine. Model hashing and BF16/TP4 warmup succeeded, but post-load verification stopped because Torch returned UUIDs without the `GPU-` prefix used by NVML. I preserved the consumed Claim, shut down the engine, and reported the result as mapping-unverified rather than claiming GPU qualification success. The lesson was to canonicalize hardware identifiers while still requiring worker-level evidence.

### 60–90 second STAR version

- Situation: the project needed to separate runtime readiness from a formal DEV40 evaluation.
- Task: verify a frozen Step3 model can load on four authorized GPUs and that vLLM workers use those exact devices.
- Action: built a CPU manifest gate, added a negative test for the prior hash transcription error, ran the fresh model hash, then launched the one authorized BF16/TP4 engine. The engine warmed successfully; the first runtime UUID check found Torch's unprefixed UUID representation. I retained all receipts, shut down only the run-owned engine, and did not retry the consumed Claim.
- Result: model load/warmup was verified, but worker mapping and effective eager configuration were not; DEV40 remained unrun.
- Reflection: CPU gates should catch deterministic metadata errors, and runtime adapters must normalize identifier formats without weakening physical-identity checks.

### Likely follow-ups

1. Why not simply strip `GPU-` and mark PASS? Because no worker RPC or NVML PID corroboration ran; string normalization alone cannot prove rank-to-device assignment.
2. What did the run establish? Full Step3 weight hash matched and vLLM engine construction/warmup succeeded once.
3. What remains unknown? Worker mapping, effective `enforce_eager`, and model task success rate.

## Next experiment

None is authorized by this incident. Q3 stays consumed; any later qualification requires a separate Supervisor decision and a new identity.
