# CURRENT TASK — Repair Frozen Source Resolution and Resume H8 Screening

> Supervisor protocol:
> `docs/117_FORMAL_V23_SOURCE_RESOLUTION_REPAIR_PROTOCOL.md`
>
> Protocol commit:
> `79d001063e0d0577d6344e145d4912e5fddd83f9`

## Status

Formal main training remains CLOSED.

H8 screening is PAUSED at:

- canonical outcomes: 272 / 768
- target-model attempts: 273
- infrastructure failures/retries: 1 / 1
- next key: rank35 / slot1
- task: task_000000_8d632927
- ordered index: 253
- seed: 70272

The missing `instruction.md` stop happened before a model call for rank35/slot1.

Do not count it as reward=0, infrastructure retry, or model-call attempt.

## Root cause

The frozen screening pool includes Phase-A replacement tasks 253–256 from
forward-only materialization paths.

The runner's single global source-root assumption is insufficient.

## Execute

1. Seal the current 272 canonical outcomes/counters/events.
2. Build a deterministic model-free source-resolution manifest for ALL 96
   frozen tasks.
3. Validate every resolved source tree against frozen task-tree/metadata hashes.
4. Explicitly verify replacements 253, 254, 255, 256.
5. If a historical path is missing, canonicalize ONLY an exact byte-identical
   copy whose hashes match the frozen identity.
6. Repair the runner to resolve source paths per task from the frozen source map.
7. Do not mutate the frozen execution manifest or task identities.
8. Resume rank35/slot1 for its FIRST target-model call using the same task/seed.
9. Continue the frozen screening order if successful.

## Expected successful counter transition

Before rank35/slot1 call:

- canonical_valid_outcomes = 272
- target_model_call_attempts = 273
- infrastructure_failed_attempts = 1
- infrastructure_retries = 1

After one successful rank35/slot1 call:

- canonical_valid_outcomes = 273
- target_model_call_attempts = 274
- infrastructure_failed_attempts = 1
- infrastructure_retries = 1

## Forbidden

- task replacement
- seed change
- completed-key rerun
- synthesizing/editing instruction.md
- reward/parser/verifier/prompt/sampling changes
- formal training
- DEV training benchmark
- blind model calls
- H16 screening
- fourway deletion
- AgentWorld changes

If any frozen source cannot be resolved byte-identically:

`FORMAL_SCREEN_SOURCE_ASSET_INTEGRITY_BLOCKED`

Then STOP.
