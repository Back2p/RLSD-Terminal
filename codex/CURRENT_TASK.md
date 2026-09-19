# CURRENT TASK — Audit v2.1 Action Taxonomy and Refine v2.2 Scaffold Calibration

> Formal v2.1 remains scientifically CLOSED:
> `BLOCKED_TRAIN_POOL`
>
> Accepted closeout:
> - `a2116cb11185849e05f559822bfd2f1de06426f3`
>
> Existing post-hoc diagnosis / v2.2 proposal:
> - `1465ca5073f2cd9d143137da6f15a210d1e6464e`
>
> DO NOT run new model calls in this task.
> DO NOT execute v2.2 yet.
>
> This task audits a likely classification error in docs/72 and rewrites the v2.2 DEV calibration design accordingly.

---

## 1. Why this audit is mandatory

The current diagnosis reports:

- total recorded turns = 1527
- command turns = 319
- invalid-action turns = 1207
- explicit-done rollouts = 299

These numbers are not semantically compatible if “invalid action” means parser-invalid output.

In the formal adapter:
- a valid `<command>...</command>` has a non-null postprocessed command;
- a valid `<action>done</action>` has `postprocessed_action=None` but is VALID and terminal;
- once done is parsed, the episode terminates, so one rollout cannot have multiple executed done turns.

Therefore at least 299 of the non-command turns are valid done turns, giving:

`1527 - 319 - 299 = 909`

as the maximum possible parser-invalid turn count if those three categories are exhaustive.

The reported 1207 invalid turns is therefore likely using an incorrect proxy such as
`environment_action is None`.

Do not preserve the 79.04% figure without re-derivation.

---

## 2. Recompute turn action taxonomy from the immutable 384-row ledger

Use ONLY:

`docs/evidence/formal_v21/formal_v21_qwen_screening_rollouts.jsonl`

SHA256 must remain:

`234d77b90af395b107f8c7feca061b25f88774df3be5708e8883c8af1c2ac4fb`

Do not modify the ledger.

For every recorded turn, use the SAME canonical parser:

`terminal_rlsd.termigen_skyrl_env.extract_terminal_action(raw_assistant_text)`

Classify each turn into exactly one:

1. `valid_command`
2. `valid_done`
3. `parser_invalid`

Cross-check against recorded metadata:
- `environment_action`
- `metadata.invalid_action`
- `metadata.terminal_verifier`

Required invariants:
- three categories are mutually exclusive;
- their counts sum exactly to 1527;
- valid_done turn count must equal the actual number of executed done turns;
- parser_invalid must not include valid done;
- report any mismatch between canonical parser and stored metadata.

Also recompute at rollout level:
- rollouts with >=1 parser-invalid turn;
- rollouts with zero parser-invalid turns;
- rollouts ending by valid done;
- rollouts ending after max-turn exhaustion with no done;
- rollouts finalized by input/response length boundary where supported.

Do not infer “invalid” from `postprocessed_action is None`.

---

## 3. Audit the meaning of `termination_reason=length`

Current report says 382/384 rollouts have `termination_reason=length`.

Read the frozen instrumentation implementation in:
- `scripts/formal_v21_dev_integration_smoke.py::make_instrumented_generator`
- screening runner provenance.

Document precisely:

- whether this field is the final vLLM generation stop reason, an episode-level termination reason, or can be overwritten by input-cap logic;
- whether explicit-done episodes may still carry `termination_reason=length`;
- whether it can be used to infer max-turn exhaustion;
- whether it can distinguish:
  - per-turn generation max-token exhaustion;
  - conversation input-cap overflow;
  - environment terminal completion.

Do not use this field as an episode-terminal taxonomy unless the code semantics support it.

---

## 4. Reconstruct generation-budget evidence from existing raw outputs

No new Qwen calls.

For every recorded turn:
- take `raw_assistant_text`;
- tokenize it with the frozen Qwen3-8B tokenizer using a clearly documented reconstruction method;
- record reconstructed output token length;
- do not claim it is byte-for-byte identical to vLLM internal token count unless provable.

For each action class (valid_command / valid_done / parser_invalid), report:
- count;
- median reconstructed tokens;
- p90/p95;
- fraction at or near the frozen 256-token generation cap (define and state thresholds, e.g. >=250 and >=256 reconstructed tokens);
- whether raw output contains:
  - opening `<think>`;
  - closing `</think>`;
  - opening/closing `<command>`;
  - opening/closing `<action>`.

For parser-invalid outputs, classify observable syntax failure:
- thought-only / no action tag;
- unclosed think;
- partial/unclosed command tag;
- plain text without valid action;
- malformed action tag;
- other.

Do not use hidden verifier/test content.

Goal:
determine whether the dominant scaffold failure is:
- parser contract itself;
- output truncation / insufficient 256-token generation budget;
- thinking-mode verbosity;
- turn horizon;
- or a combination.

---

## 5. Correct docs/72 evidence

Update:

- `docs/72_FORMAL_V21_TRAIN_POOL_DIAGNOSIS.md`
- `docs/evidence/formal_v21/formal_v21_train_pool_diagnosis.json`

Preserve:
- all reward counts;
- qualifier result;
- BLOCKED_TRAIN_POOL conclusion;
- no algorithm-failure claim.

Correct:
- invalid-action turn count/fraction;
- invalid-action rollout count if needed;
- termination-reason interpretation;
- strongest observed scaffold signal.

Add a short “metric correction” section explaining why the previous post-hoc classification was wrong if confirmed.

This correction does NOT alter any Formal v2.1 outcome.

---

## 6. Refine v2.2 proposal — generation-format gate BEFORE horizon gate

Update:

`docs/73_FORMAL_V22_TRAIN_POOL_CALIBRATION_PROPOSAL.md`

Do NOT authorize execution.

The new recommended Stage 0 must separate two questions:

### Stage 0A — DEV generation/action-format calibration

Use permanently DEV-only tasks.

Before any DEV calls in the eventual execution protocol, freeze a SMALL candidate set of generation/scaffold configurations.

At minimum compare the CURRENT baseline against prespecified larger per-turn generation budgets while holding horizon fixed.

Recommended design to evaluate in the proposal:

- horizon fixed = 4
- max_generate_length candidates = [256, 512, 1024]
- same Qwen3-8B checkpoint
- same parser
- same task prompts
- same sampling policy/seeds
- same timeout behavior
- same student-visible environment
- no success-reward criterion for choosing the config

Primary Stage-0A engineering endpoints:
- canonical parser valid-action fraction
  (valid command OR valid done);
- parser-invalid turn fraction;
- near-generation-cap fraction;
- lifecycle/timeout failure rate.

Choose the smallest generation budget satisfying a preregistered action-format gate.

If existing evidence shows that `enable_thinking` / chat-template thinking behavior is itself the dominant issue, the proposal may include a separately frozen thinking-mode comparison, but it must:
- be explicit;
- be DEV-only;
- not be chosen adaptively after seeing task success rewards;
- preserve a minimal number of configurations.

### Stage 0B — DEV horizon calibration

ONLY after a generation/action-format configuration passes Stage 0A:

- compare horizons [4, 6, 8];
- hold the selected generation/scaffold configuration fixed;
- use engineering/interaction endpoints, not reward maximization, to choose horizon;
- predeclare the smallest-horizon pass rule.

This prevents “4 vs 6 vs 8” from being confounded by outputs that never form valid actions.

---

## 7. Do not freeze 288 as final Stage-1 N yet

The current proposal derives 288 from the v2.1 empirical qualifier rate under a scaffold now known to require calibration.

After the scaffold changes, that 2.889% qualifier-rate estimate may no longer be relevant.

Therefore revise the proposal so that:

- 288 may remain a COST REFERENCE / conservative cap;
- it is NOT yet the final confirmatory window size.

Design a preregistered sample-size rule for the future protocol that uses a SEPARATE DEV-only capability-validation panel after Stage 0.

One scientifically acceptable structure:

1. Stage 0A/0B tune scaffold on DEV-A tasks.
2. Freeze the selected scaffold.
3. Run a separate fixed DEV-B capability panel, excluded forever from train/blind.
4. Estimate task-level 2..6/8 qualifier rate on DEV-B.
5. Apply a PREDECLARED formula to choose fixed Stage-1 window size N, subject to a predeclared maximum such as 288.
6. Freeze the fresh blind set and Stage-1 candidate identities BEFORE any target-model reward on those identities.
7. If the formula requires N above the cap, stop as a train-pool feasibility failure rather than adaptively expanding.

The proposal should specify candidate DEV-A / DEV-B panel sizes and a concrete sample-size formula, but this task must not execute them.

---

## 8. Keep the original scientific estimand unchanged

Formal v2.2 must still ultimately ask:

`Hierarchical − Hindsight`

The DEV scaffold calibration is engineering feasibility work only.

Do not:
- use DEV success rewards to claim algorithm improvement;
- reuse DEV-A or DEV-B as formal train/blind tasks;
- alter Hierarchical/Hindsight credit formulas;
- alter the final qualifier threshold without a separately justified protocol change;
- touch the frozen v2.1 blind set.

---

## 9. Deliverable

Commit/push the corrected diagnosis and revised proposal.

Create additionally:

`docs/evidence/formal_v21/formal_v21_action_taxonomy_audit.json`

It must include:
- source ledger SHA;
- canonical-parser action counts;
- rollout-level parser validity counts;
- generation-token reconstruction methodology;
- token-length/cap statistics by action class;
- termination_reason semantic audit;
- assertion that no new model calls occurred.

Final status for this task:

`V22_PROTOCOL_REFINED_PENDING_SUPERVISOR_APPROVAL`

No model execution is authorized.
