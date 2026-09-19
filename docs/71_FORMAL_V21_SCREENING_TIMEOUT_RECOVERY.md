# Formal v2.1 Screening Timeout Recovery

## Status

`READY_FOR_SCREENING_RESUME`

The formal screening process remains paused until this recovery evidence is
reviewed in sequence. No post-checkpoint formal outcome row has been created.

## Immutable checkpoint

- Completed rows: `232 / 384`.
- Keys: screen ranks `1..29`, rollout slots `1..8`, with no duplicate or missing key.
- First missing slot: rank `30`, slot `1`.
- Frozen task: `sqlmap_injection_exploit_hard`, ordered index `43`.
- Effective seed: `274`.
- Ledger SHA256: `8db5a846ec47713d89494bfc1c39c3cf59ee0a547fedd3489057692479d1634a`.
- The 232 completed rows were not rewritten, resampled, or re-ranked.

The interrupted slot had no retained raw assistant output, parsed command,
pre-step journal, or verifier reward. It is therefore not eligible for exact
prefix reconstruction. The committed amendment permits exactly one transparent
same-slot/same-seed infrastructure replay after the DEV determinism gate.

## Recovery implementation

The project-owned adapter now provides:

- `agent.timeout_sec` as an in-instance command timeout, returned as an
  explicit timeout observation while preserving a healthy episode;
- a larger host-side Apptainer lifecycle watchdog that fails closed and force
  stops only the exact owned instance;
- `verifier.timeout_sec` and fail-closed behavior for missing or unreadable
  `reward.txt`;
- an fsync'd pre-step journal containing raw assistant text and the parsed
  command before `adapter.step()`;
- bounded teardown with narrow force-stop verification.

The frozen candidate metadata was parsed from the candidate `task.toml` files
without using reward or task difficulty. All 48 screening candidates reported
`agent.timeout_sec=900.0` and `verifier.timeout_sec=240.0`; rank30/slot1 uses
those values.

## Validation

- Targeted adapter/SkyRL tests: `12 passed`.
- Full project test suite on the server: `37 passed`.
- 232-row resume preflight: PASS.
- DEV-only Qwen3-8B deterministic replay: PASS.
  - task: `R_package_dependency_missing_medium` (permanently DEV-only);
  - two fresh 4-GPU vLLM/Ray lifecycles;
  - same prompt, sampling configuration, and seed `274`;
  - first assistant output: `1200` UTF-8 bytes in both lifecycles;
  - both SHA256: `b9be6adc9463fb41577abbbed80a2716699b9bc05e7da5cb379474fb021bd6cd`;
  - no verifier call, formal identity, training, or evaluation.

The inference-only lifecycle emitted the known SkyRL/vLLM 0.9.2 teardown RPC
warning for `_model_update_group`. The recovery script caught that teardown
exception, explicitly killed only its created Ray actors, called
`ray.shutdown()`, and the post-check found zero GPU memory and no owned
TermiGen instance. This warning is retained as an engineering risk; it did
not alter the deterministic replay result.

## Scientific boundary

No training, critic, teacher, privileged guideline, or blind evaluation has
started. The 232 pre-amendment rows remain the only formal outcome rows. The
next permitted action is one rank30/slot1 replay with frozen seed `274`, then
strict rank/slot order through the remaining screen window. No reward-
conditioned retry, ninth rollout, threshold change, task change, or protocol
change is permitted.

Evidence:

- `docs/evidence/formal_v21/formal_v21_screening_checkpoint_232.json`
- `docs/evidence/formal_v21/formal_v21_rank30_slot1_interruption.json`
- `docs/evidence/formal_v21/formal_v21_screening_timeout_recovery_amendment.json`
- `docs/evidence/formal_v21/formal_v21_timeout_replay_determinism.json`
