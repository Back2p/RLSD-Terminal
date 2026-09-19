# CURRENT TASK — Execute Formal v2.2 Stage 0A DEV Action-Format Calibration

> Supervisor approval: **STAGE 0A ONLY**
>
> Parent runtime gate:
> `60b19cdba6cb43e656d2ba2cb8de1ebfad5e5bee`
>
> Parent scaffold/preflight:
> `55600a458635a788c26f10a307d911172cc96673`
>
> Formal v2.1 remains:
> `BLOCKED_TRAIN_POOL`
>
> This task MAY start Qwen3-8B DEV inference for Stage 0A only.
>
> It MUST NOT start:
> - Stage 0B;
> - DEV-B;
> - a new formal training-screen window;
> - RLSD teacher calls;
> - hindsight critic;
> - optimizer/training;
> - guideline generation;
> - blind evaluation.

---

## 1. Scientific purpose

Stage 0A answers one engineering question:

> Under the frozen Terminal/ReAct-style scaffold, what is the smallest per-turn
> generation budget that lets Qwen3-8B reliably finish parser-valid terminal
> actions without token-cap truncation?

This is NOT a reward-optimization experiment.

Project-level rule:

> **Agent 场景中，token cap 首先是正确性约束，其次才是成本约束。**

Task success reward may be recorded but MUST NOT determine:
- whether a budget passes;
- whether to escalate;
- which scaffold is selected.

---

## 2. Frozen model / runtime / DEV panel

Use exactly the frozen artifacts from the parent evidence.

### Model
`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`

Effective context limit:

`C = 40960`

### Runtime
- SkyRL commit: `fc591709e31e215c0147db748cb03208bb1c9e8b`
- Ray: `2.44.0`
- vLLM: `0.9.2`
- Transformers: `4.53.0`
- Apptainer: project-owned 1.5.3

### DEV panel
Use the exact frozen 12-task runtime manifest:

`docs/evidence/formal_v22/formal_v22_stage0a_dev_12task_runtime_manifest.json`

Requirements:
- 12/12 identities;
- no substitutions;
- no reordering;
- no task cherry-picking;
- use the recorded SIF for each task.

---

## 3. Supported thinking branch

For this Stage 0A execution:

`thinking_mode = current_thinking`

ONLY.

Do not implement or simulate explicit nonthinking during this task.

Reason:
- Qwen tokenizer natively supports `enable_thinking=False`;
- pinned SkyRL multi-turn path does not currently expose that mechanism;
- the preflight explicitly froze nonthinking as unsupported.

No ad-hoc system-prompt workaround is allowed.

---

## 4. Generation / context ladder

Horizon is fixed:

`max_turns = 4`

Evaluate generation budgets sequentially:

`256 → 512 → 1024 → 2048`

Context formula is frozen:

`max_input_length(G) = 40960 - G - 256`

Therefore:

- G=256 → max_input_length=40448
- G=512 → 40192
- G=1024 → 39680
- G=2048 → 38656

Do not use the old 2048 input cap.

Do not silently truncate conversation history.
If the accumulated history cannot fit the frozen input boundary, emit the
structured stop cause:

`conversation_context_limit`

and fail that rollout explicitly.

---

## 5. Dual-stop contract

Every Stage 0A generation call must use exactly:

`stop = ["</command>", "</action>"]`

and:

`include_stop_str_in_output = true`

Canonical legal actions:

- `<command>...</command>`
- `<action>done</action>`

Canonical parser:

`src/terminal_rlsd/termigen_skyrl_env.py::extract_terminal_action`

Before formal Stage 0A output is accepted, the runner must record the engine
stop reason so that the first actual inference empirically verifies that:

- `</command>` is retained in raw assistant text;
- `</action>` is retained if encountered;
- no project wrapper strips the matched closing tag.

If actual runtime contradicts the static preflight, STOP:
`BLOCKED_STAGE0A_STOP_CONTRACT`.

Do not repair after seeing Stage 0A outcomes without Supervisor review.

---

## 6. Runner must be frozen BEFORE the first DEV outcome

Implement a dedicated Stage 0A runner, e.g.:

`scripts/formal_v22_stage0a_action_format.py`

Before any Qwen inference:

1. add/update tests;
2. run the project tests;
3. create/update the execution-freeze evidence;
4. commit and push the runner + tests + freeze;
5. only then start Stage 0A.

The pre-inference freeze must include:
- runner SHA / commit;
- exact model hashes;
- exact 12-task manifest hash;
- budget ladder;
- context formula;
- horizon=4;
- dual stops;
- sampling parameters;
- seed formula;
- pass rule;
- stop-cause schema;
- output ledger schema;
- assertion `stage0a_model_calls_before_execution_freeze = 0`.

Do not run the model from uncommitted experimental code.

---

## 7. Sampling policy

Unless an already-frozen Stage 0A artifact states otherwise, preserve the
v2.1 screening sampling semantics:

- temperature = 0.7
- top_p = 0.95
- min_p = 0
- top_k = -1
- one response per rollout
- multi-turn conversation = true

Do not change sampling by budget.

Record all effective sampling parameters in every row or via a frozen
sampling-config ID.

---

## 8. Seeds and rollout count

For each ACTUALLY evaluated budget:

- 12 DEV tasks;
- exactly 4 independent rollouts per task;
- total = 48 rollouts per budget.

Use the already frozen seed formula from:

`formal_v22_stage0a_scaffold_freeze.json`

and verify seed uniqueness before execution.

Do not add replacement rollouts.

Do not rerun a completed valid key because reward/action format was poor.

A retry is allowed only for a clearly classified infrastructure failure under
the existing exact-recovery policy; preserve original model output if already
generated and fail closed if exact recovery is impossible.

---

## 9. Sequential budget escalation rule

This is crucial.

### Budget G=256
Run ALL 48 frozen rollouts.
Then calculate the engineering gate.

- If PASS → select G=256 and STOP Stage 0A.
- If FAIL → freeze its complete result, then proceed to G=512.

### G=512
Only run if 256 failed.
Run ALL 48.
Then calculate gate.

- PASS → select G=512 and STOP.
- FAIL → proceed to 1024.

Repeat identically for 1024 and 2048.

Do NOT:
- stop a budget halfway because early numbers look good/bad;
- choose budget based on task reward;
- skip directly to a larger budget;
- continue to a larger budget after a smaller one passes.

If 2048 also fails:

`BLOCKED_ACTION_FORMAT_GATE`

---

## 10. Canonical action taxonomy

For every model turn, save raw assistant text first, then classify using the
canonical parser as exactly one:

1. `valid_command`
2. `valid_done`
3. `parser_invalid`

Before any environment command executes, fsync:
- rollout identity;
- task identity;
- budget G;
- effective seed;
- turn index;
- raw assistant output;
- raw output hash;
- engine stop reason;
- canonical action class;
- parsed command if present.

This preserves exact recovery capability.

---

## 11. Structured stop-cause instrumentation

Do not reuse the ambiguous v2.1 `termination_reason` as the primary episode
taxonomy.

Record raw engine stop reason separately.

Record explicit structured episode/turn causes as applicable:

- `model_eos`
- `stop_string_command`
- `stop_string_done`
- `generation_max_tokens`
- `conversation_context_limit`
- `max_turns_without_done`
- `environment_done`
- `command_timeout`
- `outer_lifecycle_timeout`
- `parser_invalid`
- `verifier_finalize_boundary`

The schema must distinguish:
- the model-generation reason;
- parser validity;
- environment/episode termination.

Do not collapse these into one field.

---

## 12. Token-cap metrics

For each raw assistant output, record the actual returned token count from the
generation engine when available.

Also optionally record tokenizer-reconstructed count for audit.

For gate calculation define:

`near_cap = actual_generated_tokens >= ceil(0.95 * G)`

If an exact engine-generated-token count is unavailable, STOP before formal
Stage 0A execution and fix instrumentation; do not silently substitute a
reconstructed proxy for the primary gate.

This is necessary because token-cap behavior is the primary scientific
diagnostic.

---

## 13. Frozen engineering gate

For a completed budget cell, compute:

### A. Fully parser-valid rollout fraction

A rollout is fully parser-valid iff:

> every model turn in that rollout is canonical `valid_command` or
> `valid_done`.

PASS requires:

`>= 0.80`

### B. Parser-invalid turn fraction

`parser_invalid_turns / all_model_turns <= 0.20`

### C. Near-generation-cap turn fraction

`near_cap_turns / all_model_turns <= 0.20`

### D. Command-timeout rollout fraction

`rollouts_with_command_timeout / 48 <= 0.05`

### E. Lifecycle integrity

`unexplained_lifecycle_or_teardown_failures == 0`

A budget passes only if ALL five pass.

Reward is not part of this gate.

---

## 14. Environment/verifier behavior

These remain real Terminal DEV episodes.

- fresh persistent episode per rollout;
- student cannot see verifier/tests;
- command timeout from frozen task.toml;
- verifier material appears only at terminal boundary;
- final reward may be recorded descriptively.

Important:

A parser-invalid model output is an Agent turn, not an infrastructure error.
Preserve it as data and continue according to the frozen environment/max-turn
logic.

Do not resample it.

---

## 15. Scientific counters that MUST remain zero

Throughout Stage 0A:

- optimizer updates = 0
- training trajectories = 0
- RLSD teacher forwards = 0
- hindsight critic calls = 0
- privileged guideline generation/use = 0
- blind primary/alternate calls = 0
- formal evaluation trajectories = 0

Only DEV Qwen action-format rollouts are authorized.

---

## 16. Output / evidence

Use a dedicated output root under:

`/mnt/data/ywj/formal_v22_stage0a_action_format/`

Append-only ledger.

Create in GitHub:

- `docs/76_FORMAL_V22_STAGE0A_ACTION_FORMAT_RESULTS.md`
- `docs/evidence/formal_v22/formal_v22_stage0a_execution_freeze.json`
- `docs/evidence/formal_v22/formal_v22_stage0a_rollouts.jsonl`
- `docs/evidence/formal_v22/formal_v22_stage0a_budget_summary.json`
- `docs/evidence/formal_v22/formal_v22_stage0a_selected_scaffold.json`

The selected-scaffold artifact must be created only after a budget passes.

If all budgets fail, selected scaffold must be null.

---

## 17. Resource / recovery safeguards

- all mutable writes under `/mnt/data/ywj`;
- server emergency free-space floor = 60 GB;
- no sudo/global changes;
- no broad kill/prune;
- clean only exact project-owned Ray/vLLM/Apptainer resources;
- preserve append-only completed rows on interruption;
- raw model output must be fsync'd before command execution;
- fail closed on verifier/recovery ambiguity.

GPU: use the same 4-GPU inference topology already validated for Qwen3-8B.

---

## 18. Stop after Stage 0A

Allowed final statuses:

- `STAGE0A_SCAFFOLD_SELECTED`
- `BLOCKED_ACTION_FORMAT_GATE`
- `BLOCKED_STAGE0A_STOP_CONTRACT`
- `BLOCKED_STAGE0A_CONTEXT_BUDGET`
- `BLOCKED_STAGE0A_INFRA`
- `BLOCKED_STAGE0A_INTEGRITY`

Even if a budget passes:

**STOP FOR SUPERVISOR REVIEW.**

Do not automatically start Stage 0B.
