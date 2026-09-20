# Formal v2.2 Stage 0A.1 — Terminal Action Format Thinking Ablation

Status: `FROZEN_DESIGN_ONLY_NO_INFERENCE_AUTHORIZED`

This is an engineering scaffold diagnostic. It does not change the Formal v2.1
scientific protocol and does not authorize training, critic/teacher execution,
or blind evaluation.

## Question

Does native Qwen3 thinking mode cause the action-format failures observed in
Stage 0A, after giving both branches a sufficiently large generation budget?

## Primary comparison

Two paired cells use the same frozen 12 DEV-only tasks, task order, seeds,
horizon, parser, stop strings, and sampling parameters:

| Cell | Native mode | G | max input length | Rollouts |
|---|---|---:|---:|---:|
| A | `enable_thinking=True` | 4096 | 36608 | 48 |
| B | `enable_thinking=False` | 4096 | 36608 | 48 |

The context formula is:

```text
max_input_length(G) = 40960 - G - 256
```

The arithmetic is therefore `40960 - 4096 - 256 = 36608`.

The paired seeds per task are `[42, 43, 44, 45]`. The two modes must use the
same seed for the same task and slot. No model outcome may trigger resampling.

## Native template requirement

`enable_thinking=False` must be passed through the native tokenizer/template
path. It must be applied consistently to:

1. initial chat-template rendering;
2. every multi-turn history rendering;
3. the generation prompt;
4. response/token-mask rendering; and
5. the parser boundary.

Replacing the system prompt, stripping generated text, or otherwise faking a
non-thinking mode is prohibited. The offline prompt hashes for all 12 tasks
and both modes are recorded in:

`docs/evidence/formal_v22/formal_v22_stage0a1_prompt_rendering_preflight.json`

No inference may start until a separate implementation gate records the final
mode-aware runner hash and tests this end-to-end propagation.

## Mechanical gate

The same action-format gate is applied to both primary cells:

- fully parser-valid rollout fraction ≥ `0.8`;
- parser-invalid turn fraction ≤ `0.2`;
- near-generation-cap turn fraction ≤ `0.2`;
- command-timeout rollout fraction ≤ `0.05`;
- unexplained lifecycle/teardown failures = `0`.

Reward is recorded for audit only and cannot select a mode, task, seed, or
budget.

## Secondary diagnostic

`thinking=True, G=8192, max_input_length=32512` is predeclared but is not a
primary comparison. It may run only if both primary G=4096 cells fail and the
thinking-on G=4096 cell has either:

- raw `finish_reason=length` fraction > `0.20`; or
- unfinished-thinking turn fraction (`<think>` present without `</think>`) >
  `0.20`.

This trigger is reward-independent and must be evaluated mechanically after the
primary cells finish.

## Frozen boundaries

No Formal tasks, blind tasks, training pool, reward definition, RLSD formula,
Hindsight estimator, teacher guideline, optimizer, or evaluation endpoint is
changed by this protocol. This commit freezes the design only; it does not
authorize any Qwen request.
