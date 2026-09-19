# CURRENT TASK — Formal v2.2 Stage 0A DEV Scaffold / Token-Budget Calibration

> Supervisor decision:
> - Formal v2.1 remains CLOSED as `BLOCKED_TRAIN_POOL`.
> - Corrected post-hoc diagnosis commit:
>   `a4833a067b7207726a02f14634bb550cb4a78ab1`.
> - Stage 0A ONLY is approved.
>
> Do NOT start Stage 0B, DEV-B, a new formal train-pool screen, guideline generation, teacher, critic, optimizer training, or blind evaluation.

---

## 1. Non-negotiable token-budget principle

Do NOT choose a small generation/input token cap merely to save compute.

For this project, token limits are engineering safety bounds, not arbitrary truncation targets.

Required principles:

1. **Separate per-turn generation budget from conversation/context budget.**
   - `max_generate_length` controls one assistant turn.
   - `max_input_length` / model context controls accumulated conversation state.
   - Do not use one as a hidden substitute for the other.

2. **Read the actual frozen Qwen3-8B model/tokenizer configuration first.**
   Record the native/model-supported context limit and any relevant RoPE/context settings.
   Do not guess the ceiling.

3. **Prefer natural stopping over truncation.**
   The terminal protocol has two legal completion forms:
   - `</command>`
   - `</action>`
   Audit the current stop-sequence behavior before DEV calls.
   A legal `<action>done</action>` must not be forced to continue until a max-token cap merely because only `</command>` is configured as a generation stop.

4. **A cap is acceptable only after DEV evidence shows it rarely binds.**
   If outputs are repeatedly ending at the cap, that cap has failed the scaffold gate even if runtime cost is convenient.

5. **Formal experiments may freeze a finite budget only AFTER Stage 0A selects it.**
   Do not carry the old 256-token value forward by inertia.

---

## 2. Stage 0A purpose

Answer:

> Can Qwen3-8B under a correct terminal-generation contract reliably finish a parser-valid command/done action without being truncated?

The v2.1 evidence motivating this stage is frozen:

- total turns: 1527
- valid command: 319
- valid done: 1
- parser-invalid: 1207
- invalid outputs reconstructed at >=256 tokens: 1206/1207
- unclosed-think invalid outputs: 1116/1207

Do not use task reward to select a Stage-0A configuration.

---

## 3. DEV identities

Reuse the permanently frozen 12-task TermiGen DEV-only set from:

`docs/evidence/formal_v21/termigen_dev_freeze.json`

Before any new model call verify:

- exactly 12 unique DEV identities;
- all remain excluded from any future formal train/blind set;
- no identity overlaps the completed v2.1 48-task screen or frozen blind set;
- all required SIF/runtime artifacts are available and structurally valid.

Do not hand-pick easier replacements.

---

## 4. Pre-model-call scaffold audit

Before running any DEV Qwen generation, create:

`docs/evidence/formal_v22/formal_v22_stage0a_scaffold_freeze.json`

and commit/push it.

It must freeze:

### 4.1 Model/runtime
- exact Qwen3-8B path + config/tokenizer hashes;
- model-native context limit read from config;
- SkyRL commit;
- vLLM/Ray/PyTorch versions;
- parser implementation/hash;
- timeout/recovery semantics;
- 4-GPU placement.

### 4.2 Terminal generation contract
Audit and freeze the correct stop behavior for BOTH legal action forms.

The Stage-0A candidate scaffold must ensure:
- a completed `</command>` can naturally terminate generation;
- a completed `</action>` can naturally terminate generation;
- parser semantics remain the canonical project parser;
- stop strings do not remove required closing-tag text from the recorded raw output when `include_stop_str_in_output=true`.

If current SkyRL/vLLM cannot safely support both stop strings with unchanged parsing, document the exact limitation and implement the smallest project-owned DEV-only scaffold fix before Stage 0A.

### 4.3 Thinking-mode implementation
Do not simulate “nonthinking” by an ad-hoc system-prompt sentence.

Inspect the frozen tokenizer/chat-template/model-supported mechanism.
Freeze the exact implementation for:
- `current_thinking`
- `explicit_nonthinking`

If explicit nonthinking is not natively/auditably supported in this stack, remove that comparison BEFORE any DEV outcome and record why; do not invent a fake equivalent after seeing results.

---

## 5. Token-budget calibration design

Horizon stays fixed at 4 for all Stage-0A cells.

### 5.1 Generation budget ladder

Do NOT freeze only [256, 512, 1024] as an arbitrary final range.

Use a predeclared geometric engineering ladder:

`256 → 512 → 1024 → 2048`

subject to the model-native context limit and memory feasibility.

The ladder is evaluated by action-format/cap metrics, never by task reward.

For each thinking-mode branch:

1. run 256;
2. if the generation-cap bind rate / parser-format gate fails, proceed to 512;
3. continue similarly to 1024 and then 2048;
4. stop escalating that branch once the FIRST budget passes the frozen engineering gate;
5. do not run larger budgets after a branch has passed;
6. if 2048 still fails because outputs remain cap-bound, STOP that branch as
   `TOKEN_BUDGET_NOT_CALIBRATED` rather than silently choosing 2048.

This is deterministic sequential calibration, not reward-adaptive task selection.

### 5.2 Conversation/context budget

For each generation budget, set conversation/input capacity from the actual model context budget using a frozen formula that leaves sufficient room for the next generation.

The formula must be committed before DEV calls.

It must:
- reserve the full configured generation budget;
- reserve a documented safety margin;
- never silently truncate conversation history merely to preserve the old `max_input_length=2048`;
- stop/fail explicitly if the required history cannot fit.

Do not automatically retain the old 2048 input limit.

---

## 6. Rollouts and seeds

For every actually evaluated Stage-0A cell:

- 12 DEV tasks;
- 4 frozen independent rollout seeds per task;
- fresh episode per rollout;
- same Qwen checkpoint;
- same parser;
- same horizon=4;
- same task instruction;
- same environment/verifier isolation;
- same timeout semantics.

Freeze the seed formula before the first model call.

Do not run extra replacement rollouts based on reward or format outcome.

---

## 7. Primary engineering endpoints

For each evaluated cell report:

### Turn-level
- canonical `valid_command`;
- canonical `valid_done`;
- `parser_invalid`;
- parser-valid action fraction =
  `(valid_command + valid_done) / all model turns`;
- reconstructed output-token distribution;
- fraction at >=95% of configured generation cap;
- fraction exactly/at configured cap;
- unclosed-think count;
- partial/unclosed-command count.

### Rollout-level
Define **fully parser-valid rollout** strictly as:

> every model turn in that rollout canonically parses as either valid command or valid done.

Report:
- fully parser-valid rollout fraction;
- rollout with >=1 parser-invalid turn fraction;
- command-timeout fraction;
- unexplained lifecycle-failure fraction;
- explicit structured stop-cause counts.

Do not define rollout validity as merely “at least one valid action”.

Task success reward may be logged for completeness but MUST NOT participate in selecting the Stage-0A scaffold.

---

## 8. Frozen Stage-0A pass gate

A cell passes only if ALL are true:

- fully parser-valid rollout fraction >= 80%;
- parser-invalid turn fraction <= 20%;
- turns at >=95% of configured generation cap <= 20%;
- command-timeout rollout fraction <= 5%;
- unexplained lifecycle/teardown failure count = 0.

Selection:

1. For each thinking mode, keep the FIRST generation budget in the ladder that passes.
2. Among passing branches, choose the one with the SMALLER passing generation budget.
3. If budgets tie, choose the branch with higher fully parser-valid rollout fraction.
4. If still tied, prefer `current_thinking`.
5. Task success reward is forbidden as a tie-break.
6. If no branch passes by 2048, stop:
   `BLOCKED_ACTION_FORMAT_GATE`.

This selected Stage-0A scaffold is provisional and must be frozen before any Stage-0B execution.

---

## 9. Instrumentation fix required

Add an explicit structured episode-stop field for DEV Stage 0A. Do not reuse the old mixed `termination_reason`.

At minimum distinguish:
- environment_done;
- max_turns_reached;
- conversation_context_limit;
- per_turn_generation_cap;
- command_timeout_observed;
- lifecycle_failure;
- verifier/finalize boundary.

Keep raw vLLM stop reason separately.

No hidden verifier/test content may enter model-visible observations.

---

## 10. Deliverables

Create:

- `docs/74_FORMAL_V22_STAGE0A_ACTION_FORMAT_CALIBRATION.md`
- `docs/evidence/formal_v22/formal_v22_stage0a_scaffold_freeze.json`
- `docs/evidence/formal_v22/formal_v22_stage0a_rollouts.jsonl`
- `docs/evidence/formal_v22/formal_v22_stage0a_summary.json`
- `docs/evidence/formal_v22/formal_v22_stage0a_selected_scaffold.json`

Before the first model call, commit/push:
- scaffold freeze;
- DEV identities;
- seed formula;
- context-budget formula;
- ladder;
- pass/tie-break rules.

After completion, commit/push all results.

---

## 11. Final statuses

Allowed:

- `STAGE0A_SCAFFOLD_SELECTED`
- `BLOCKED_ACTION_FORMAT_GATE`
- `BLOCKED_STAGE0A_CONTEXT_BUDGET`
- `BLOCKED_STAGE0A_INFRA`
- `BLOCKED_STAGE0A_INTEGRITY`

STOP after Stage 0A regardless of result.

Do NOT automatically continue to Stage 0B.
