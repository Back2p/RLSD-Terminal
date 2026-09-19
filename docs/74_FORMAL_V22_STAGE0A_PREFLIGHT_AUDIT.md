# Formal v2.2 Stage 0A Preflight Audit

## Status

`BLOCKED_STAGE0A_DEV_IDENTITIES`

This report is preflight-only. No new Qwen/vLLM inference, training,
critic, teacher forward, or evaluation was started.

## 1. Model and context limit

The frozen server model is Qwen3-8B at
`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`.

- `config.json`: `max_position_embeddings = 40960`;
- `rope_scaling = null`, `rope_theta = 1000000`;
- tokenizer `model_max_length = 131072`;
- pinned vLLM 0.9.2 `ModelConfig` resolves the generative model to
  `max_model_len = 40960`;
- no runtime model-length override was found in the audited path.

The effective context limit for the future scaffold is therefore **C =
40,960 tokens**. The old project runner's `max_input_length=2048` is a legacy
project cap, not the model limit, and is not carried forward.

Model, tokenizer, and weight-shard hashes are recorded in
`docs/evidence/formal_v22/formal_v22_qwen_context_limit_audit.json`.

## 2. Stop semantics

The closed v2.1 runner currently passes only `[` `"</command>"` `]` with
`include_stop_str_in_output=true`. Thus command completion can naturally
stop, but a legal `<action>done</action>` is not covered by the current stop
list and may continue until EOS or the generation cap.

Static vLLM 0.9.2 inspection and a no-inference `SamplingParams` test confirm
that the pinned interface accepts:

```text
["</command>", "</action>"]
```

with `include_stop_str_in_output=true`. The project path passes returned raw
text directly to the canonical parser and does not remove stop strings. The
future Stage 0A freeze therefore uses the dual-stop list. No source-code
change is required; the historical v2.1 runner is intentionally not edited.
Actual engine-side retention remains untested until a later approved Qwen
run.

## 3. Thinking/nonthinking

Qwen3's native tokenizer template supports:

- current thinking: omit `enable_thinking`;
- explicit nonthinking: pass `enable_thinking=False` to
  `apply_chat_template`.

The rendered dummy prompt and token-ID hashes are recorded in
`formal_v22_thinking_mode_audit.json`. This is a native template mechanism,
not an injected system-prompt instruction.

The current pinned SkyRL multi-turn rollout path does not expose an audited
`enable_thinking` or `chat_template_kwargs` pass-through. Explicit
nonthinking is therefore marked unsupported and excluded from the current
Stage 0A freeze; it must not be faked.

## 4. Context-budget formula

The frozen future formula is:

```text
max_input_length(G) = C - G - M
C = 40960
M = 256
```

The ladder is:

| Generation G | Input/context boundary |
|---:|---:|
| 256 | 40,448 |
| 512 | 40,192 |
| 1,024 | 39,680 |
| 2,048 | 38,656 |

The largest initial DEV prompt measured 918 tokens, so every ladder cell is
initially feasible. Complete conversation history must be retained whenever
it fits. A future runner must record `conversation_context_limit` explicitly
when it does not fit; it must not silently truncate history or reuse the
ambiguous `termination_reason=length` field.

## 5. DEV identity readiness

The frozen DEV manifest contains 12 unique identities. They have no overlap
with the completed v2.1 screen or frozen blind set, and no replacements were
selected.

Only 4/12 required SIFs are currently available:

- R canary;
- `a_b_testing_models_medium`;
- `aar_android_library_packaging_medium`;
- `abc_synthesis_optimization_medium`.

The other 8 identities have source/task hashes but no available SIF. This
preflight does not build or replace them. Because Stage 0A is defined over the
full frozen 12-task DEV panel, this is the blocking condition.

## 6. Freeze and test evidence

The planned Stage 0A freeze records:

- horizon fixed at 4;
- supported branch `current_thinking`;
- generation ladder `256 → 512 → 1024 → 2048`;
- dual stop strings;
- deterministic seed formula and four rollouts per task/cell;
- structured stop-cause schema;
- action-format pass gate and no reward-based tie-break;
- `model_calls_before_freeze = 0`.

Checks completed without inference:

- Qwen config/tokenizer/generation/RoPE inspection: PASS;
- vLLM 0.9.2 dual-stop `SamplingParams` construction: PASS;
- canonical command/done parser synthetic checks: PASS;
- native thinking/nonthinking tokenizer rendering and hashes: PASS;
- context-budget arithmetic and initial-prompt feasibility: PASS;
- server runtime unit tests `tests/test_termigen_skyrl_env.py`,
  `tests/test_termigen_env.py`, `tests/test_terminal_rlsd.py`: **14 passed**;
- local machine `pytest` was unavailable, so no local test result is claimed.

## Boundary

Formal v2.1 remains `BLOCKED_TRAIN_POOL`. Formal v2.2 remains design-only.
Stage 0A Qwen rollout is **not authorized** until the 12-task DEV runtime
artifact gate is resolved and this preflight is reviewed.
