# CURRENT TASK — Formal v2.2 Stage 0A.1 Thinking Ablation Inference

> Supervisor authorization:
> Mode propagation audit PASSED at commit `ccd8533b857752a13ebdc14d997df63f40db61ba`.
> This task authorizes PRIMARY inference only.
>
> Do NOT start training, critic, teacher, guideline optimization, or evaluation.

## Objective

Measure whether Qwen3-8B Terminal Agent action-format failure is caused by
thinking-mode behavior conflicting with the Terminal action contract.

Primary comparison:

| Arm | Mode | Generation |
|---|---|---|
| A | Thinking ON | G=4096 |
| B | Thinking OFF | G=4096 |

## Frozen protocol

Model:
- Qwen3-8B

Context:
```
max_input_length = 40960 - 4096 - 256 = 36608
```

Tasks:
- 12 DEV tasks

Seeds:
- paired seeds `[42,43,44,45]`

Rollouts:
- 4 per task per mode
- 48 rollouts per arm
- 96 total primary rollouts

Keep identical:
- task ordering
- seeds
- horizon
- parser
- stop strings
- sampling configuration
- environment runtime

Only changed variable:
- enable_thinking mode

## Metrics

Primary metrics only:

- fully parser-valid rollout fraction
- valid_command turns
- valid_done turns
- parser-invalid turns
- finish_reason distribution
- near-cap fraction
- think closure rate

Reward:
- record only
- MUST NOT select arm
- MUST NOT trigger adaptive changes

## Evidence requirements

Before first inference, record:

- runner commit SHA
- config hash
- tokenizer hash
- chat-template hash
- mode configuration hash
- execution manifest

During inference:

For every rollout preserve:

- task identity
- seed
- mode
- raw assistant output
- exact generated token count
- finish reason
- parser result
- environment trajectory

## Restrictions

Forbidden:

- changing prompt after start
- changing parser
- changing stop strings
- changing horizon
- retrying invalid trajectories
- selecting based on reward
- starting RLSD training

Parser-invalid outputs are valid experimental observations, not failures to be resampled.

## Secondary diagnostic

G=8192 Thinking ON remains pre-registered only.

Do NOT execute unless:

1. Primary comparison is complete;
2. Results indicate unresolved length-bound thinking behavior;
3. A new Supervisor authorization is issued.

## Completion

After 96 primary rollouts:

STOP.

Generate:
- Stage 0A.1 result report
- action-format comparison summary
- evidence ledger

Wait for Supervisor review before any scaffold modification or training.