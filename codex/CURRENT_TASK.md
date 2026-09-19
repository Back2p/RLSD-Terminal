# CURRENT TASK — Formal v2.2 Stage 0A Preflight Audit ONLY

> Supervisor authorization scope:
> **PRE-FLIGHT ONLY. NO NEW QWEN MODEL CALLS.**
>
> Formal v2.1 remains CLOSED:
> `BLOCKED_TRAIN_POOL`
>
> Formal v2.2 Stage 0A design parent:
> `5414408da19d91219bb6cc210f4b9d5c8ab21d98`
>
> Project-level constraint:
>
> **Agent 场景中，token cap 首先是正确性约束，其次才是成本约束。**
>
> This task must finish and be reviewed before any Stage 0A DEV rollout is authorized.

---

## 1. Sync and cleanliness

1. `git pull origin main`.
2. Confirm HEAD contains `5414408...`.
3. Do not commit `.DS_Store`.
4. Do not start Ray/vLLM/Qwen inference.
5. Do not start screening/training/evaluation.

---

## 2. Audit the actual Qwen3-8B context limit

Inspect the frozen model at:

`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`

Read, do not guess:

- `config.json`
- `generation_config.json`
- tokenizer config/chat template
- any RoPE scaling/context-related fields

Record:
- model-declared max position/context length;
- tokenizer/model max length if separately defined;
- RoPE scaling configuration;
- whether any runtime currently overrides/truncates this;
- the effective maximum supported context for the pinned vLLM 0.9.2 stack;
- any uncertainty between model-declared and runtime-effective limits.

Create:

`docs/evidence/formal_v22/formal_v22_qwen_context_limit_audit.json`

No inference is required.

---

## 3. Audit terminal stop semantics

Current legal action forms are:

- `<command>...</command>`
- `<action>done</action>`

Audit the complete path:

Qwen chat template
→ SkyRL sampling params
→ vLLM stop strings
→ returned raw assistant text
→ `include_stop_str_in_output`
→ `extract_terminal_action()`

Required questions:

1. Current frozen Stage 0A baseline:
   - what stop strings are passed to vLLM?
   - does `</command>` naturally terminate?
   - does `</action>` naturally terminate?
2. Can vLLM 0.9.2 safely accept both:
   `["</command>", "</action>"]`
   under this generator path?
3. With `include_stop_str_in_output=true`, is the complete closing tag retained so the canonical parser can parse it?
4. Does SkyRL or any project wrapper post-process/remove the stop string?
5. Could a legal done action currently continue generating until max tokens?

No model call.

Use source inspection and, where useful, tokenizer/string-level unit tests only.

Create:

`docs/evidence/formal_v22/formal_v22_stop_semantics_audit.json`

If a code change is necessary to support both legal stops:
- implement only the smallest project-owned change;
- do not edit pinned SkyRL;
- add unit tests;
- do not run Qwen yet.

---

## 4. Audit Qwen thinking/nonthinking implementation

Do not implement nonthinking by adding an arbitrary system prompt.

Inspect the frozen Qwen tokenizer/chat template and Transformers interface.

Determine exactly how this model supports:
- normal/current thinking;
- explicit nonthinking.

Check, where applicable:
- `enable_thinking` behavior in `apply_chat_template`;
- generation prompt rendering;
- whether SkyRL's current chat-template path exposes this option;
- whether the resulting prompt differs deterministically;
- whether the model's generation config has any related switches.

Produce two rendered example prompt templates from a DEV dummy message using tokenizer/template rendering ONLY:
- current_thinking
- explicit_nonthinking

Do not call the model.

Hash and record the rendered prompt/token IDs.

If explicit nonthinking cannot be implemented natively and audibly through the pinned stack:
- mark it unsupported;
- do NOT fake it;
- Stage 0A will use only supported branches.

Create:

`docs/evidence/formal_v22/formal_v22_thinking_mode_audit.json`

---

## 5. Define the conversation/context-budget formula

The old `max_input_length=2048` must NOT be carried forward by inertia.

Using the audited effective context limit `C`, define a deterministic formula for every Stage 0A generation budget `G`.

Required properties:

- reserve `G` tokens for the next assistant generation;
- reserve a fixed safety margin `M`;
- keep accumulated system + task + action + observation history intact whenever it fits;
- do not silently left/right truncate history;
- if required history exceeds the allowed input budget, record an explicit `conversation_context_limit` stop cause;
- no hidden reuse of 2048.

Propose and freeze a simple formula, for example:

`max_input_length(G) = C - G - M`

but Codex must validate that this matches how the pinned SkyRL/vLLM path interprets `max_input_length` and generation length.

Choose `M` from a clearly stated engineering rationale, not from observed reward.

For the Stage 0A ladder:

- G=256
- G=512
- G=1024
- G=2048

compute the resulting input budgets.

If any budget is infeasible under the effective model context, mark that ladder cell unavailable before any outcome.

Create:

`docs/evidence/formal_v22/formal_v22_context_budget_formula.json`

---

## 6. Audit Stage 0A DEV identity source

Verify:

`docs/evidence/formal_v21/termigen_dev_freeze.json`

Record:
- 12 unique DEV-only identities;
- exclusion from v2.1 screen;
- exclusion from frozen blind set;
- structural/runtime availability of their SIFs;
- any missing SIFs or stale hashes.

Do not replace identities.

Create:

`docs/evidence/formal_v22/formal_v22_stage0a_dev_identity_preflight.json`

---

## 7. Freeze the exact future Stage 0A configuration WITHOUT running it

Update/create:

`docs/evidence/formal_v22/formal_v22_stage0a_scaffold_freeze.json`

It must include:

- exact model + tokenizer hashes;
- effective context limit;
- dual-stop contract;
- thinking-mode branches actually supported;
- generation ladder:
  `256 → 512 → 1024 → 2048`
  filtered only by context feasibility;
- context-budget formula;
- horizon fixed = 4;
- 12 frozen DEV identities;
- 4 rollout seeds per task/cell;
- deterministic seed formula;
- timeouts;
- canonical parser hash;
- action taxonomy;
- explicit structured stop-cause schema;
- Stage 0A pass rule;
- deterministic branch/budget tie-break;
- assertion:
  `model_calls_before_freeze = 0`.

### Stage 0A pass rule

A future cell passes only if ALL are true:

- fully parser-valid rollout fraction >= 80%;
- parser-invalid turn fraction <= 20%;
- turns at >=95% of configured generation cap <= 20%;
- command-timeout rollout fraction <= 5%;
- unexplained lifecycle/teardown failure count = 0.

Fully parser-valid rollout means:

> every model turn in the rollout is either a canonical valid command or canonical valid done.

Task reward MUST NOT select/tie-break the scaffold.

---

## 8. Unit/integration tests allowed

Allowed without model inference:

- tokenizer/chat-template rendering;
- parser unit tests;
- stop-string preservation tests;
- config resolution tests;
- context-budget arithmetic tests;
- synthetic generator-output tests;
- structured stop-cause tests.

Do not start vLLM inference merely to test a string contract.

Run the existing project test suite after any code change.

---

## 9. Report

Create:

`docs/74_FORMAL_V22_STAGE0A_PREFLIGHT_AUDIT.md`

Report:
- actual effective context limit;
- old vs new input/generation budget semantics;
- stop-contract finding;
- whether dual stop needed a project code change;
- exact thinking/nonthinking mechanism;
- supported Stage 0A branches;
- context budgets for 256/512/1024/2048;
- DEV identity readiness;
- tests;
- zero-model-call assertion.

---

## 10. Final status

Allowed:

- `STAGE0A_PREFLIGHT_READY_FOR_SUPERVISOR`
- `BLOCKED_STAGE0A_CONTEXT_LIMIT`
- `BLOCKED_STAGE0A_STOP_CONTRACT`
- `BLOCKED_STAGE0A_THINKING_MODE`
- `BLOCKED_STAGE0A_DEV_IDENTITIES`
- `BLOCKED_STAGE0A_PREFLIGHT_INTEGRITY`

STOP after preflight.

Do NOT execute a single Stage 0A Qwen rollout until Supervisor reviews the committed evidence.
