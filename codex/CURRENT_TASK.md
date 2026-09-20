# CURRENT TASK — Formal v2.2 Stage 0A.1 Mode Propagation Audit

> Supervisor authorization:
> Design freeze completed at `348206c9c259ec9fb3897d5a8d1a63fe131e20e4`.
> This task is PRE-INFERENCE ONLY.
>
> DO NOT start Qwen inference, rollout, training, critic, teacher, or evaluation.

## Objective

Before executing the Stage 0A.1 Thinking ON/OFF ablation, verify that
`enable_thinking` is propagated consistently through the complete Qwen3-8B
Terminal Agent pipeline.

The experiment question:

> Is the previous action-format failure caused by Qwen thinking-mode behavior
> conflicting with Terminal action contract?

## Frozen future experiment (do not execute here)

Primary comparison:

| Mode | Generation |
|---|---|
| Thinking ON | G=4096 |
| Thinking OFF | G=4096 |

Context:

`max_input_length = 40960 - 4096 - 256 = 36608`

Fixed:
- 12 DEV tasks
- paired seeds `[42,43,44,45]`
- 48 rollouts per mode
- same task order
- same parser
- same stop strings
- same horizon

Metrics only:
- valid_command
- valid_done
- parser_invalid
- finish_reason
- near-cap fraction
- fully parser-valid rollout fraction

Reward MUST NOT select configuration.

## Audit scope

### 1. Initial chat-template propagation

Verify both branches:

Thinking ON:
- `enable_thinking=True`
- rendered prompt hash
- token ids hash

Thinking OFF:
- `enable_thinking=False`
- rendered prompt hash
- token ids hash

Confirm the two rendered templates are intentionally different.

### 2. Multi-turn propagation

Simulate at least two turns:

user → assistant → observation → assistant

Verify:

Thinking ON remains ON for every generation.

Thinking OFF remains OFF for every generation.

No fallback to default template is allowed.

### 3. Response/token mask audit

Verify mode switching does not break:
- assistant span extraction
- response mask
- generated token boundary
- action parser input

Check that OFF mode does not introduce unintended empty thinking spans that
shift masks.

### 4. Runner/config audit

Freeze hashes for:
- model config
- tokenizer
- chat template
- runner
- mode configuration
- sampling configuration

## Required tests

Before any inference:

- tokenizer rendering tests
- multi-turn template tests
- mask/boundary tests
- config propagation tests

## Deliverables

Create:

- `docs/77_FORMAL_V22_STAGE0A1_MODE_PROPAGATION_AUDIT.md`
- `docs/evidence/formal_v22/formal_v22_stage0a1_mode_propagation_audit.json`

Record:
- commit SHA
- test results
- hashes
- supported mode status
- whether inference is authorized

## Pass criteria

Only pass when:

Thinking ON:
`config → template → prompt → generation → mask`
all verified.

Thinking OFF:
`config → template → prompt → generation → mask`
all verified.

If any layer is ambiguous:

`BLOCKED_STAGE0A1_MODE_PROPAGATION`

## Stop rule

After audit completion:

STOP and wait for Supervisor review.

Do not automatically start Stage 0A.1 rollouts.