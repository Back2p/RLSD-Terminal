# Formal v2.2 Stage 0A action-format calibration

## Status

`BLOCKED_STAGE0A_INTEGRITY`

The pre-execution freeze was pushed before any model call. The first DEV Qwen
request exposed a runner-only instrumentation defect: the pinned configuration
uses `AsyncVLLMInferenceEngine`, but the first runner version instrumented only
the synchronous actor. The engine response therefore reached the client
without the required exact generated-token field. The client failed before
raw assistant-output fsync, parser classification, or environment action
execution.

This is not a model, task, reward, or action-format result. The affected slot
is not a valid rollout and is not resampled. Because the raw response is not
recoverable from the append-only evidence, continuing would require an
explicit integrity amendment rather than silently substituting a new sample.

## Frozen scope and counters

- Execution freeze commit before the request: `538765acf86b01762c804b3a028499fad1fbbaf1`
- Budget attempted: `G=256`
- Affected identity: DEV index `0`, `R_package_dependency_missing_medium`, slot `1`, seed `42`
- Qwen requests started: `1` (DEV-only)
- Completed Stage 0A rollouts: `0/48`
- Environment actions executed: `0`
- Optimizer updates / training trajectories: `0`
- Teacher forwards / hindsight critic calls: `0`
- Blind evaluation trajectories: `0`
- GPU resources: released after runner exit

The server-side blocked event is sealed in:

`/mnt/data/ywj/formal_v22_stage0a/action_format_output/formal_v22_stage0a_events.jsonl`

with SHA256
`38f00169b98ee3011be90ece73b931ce1dea3de578c0a9945ee86bcd3bfaf5b9`.

## Engineering recovery prepared

The runner now instruments both pinned `VLLMInferenceEngine` and
`AsyncVLLMInferenceEngine`, exposing `CompletionOutput.token_ids` and raw
finish metadata through the runner-local client. This changes no sampling,
task, model, parser, or scientific gate.

Execution is intentionally stopped here. The affected same-slot response was
not persisted, so no automatic retry is permitted under the frozen
no-resampling rule.

## Selected scaffold

`null` — no budget cell completed, and no reward or partial result was used.
