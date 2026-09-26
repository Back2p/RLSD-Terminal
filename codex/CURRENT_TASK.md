# CURRENT TASK — Repair HINDSIGHT Critic Output Validity, Retry Once, Then Finish Gate

> Weekend controlled-training priority:
> `docs/140_WEEKEND_CONTROLLED_TRAINING_AND_TERMINAL_BENCH_PRIORITY.md`
>
> HINDSIGHT critic validity/output-budget recovery:
> `docs/146_HINDSIGHT_CRITIC_VALIDITY_AND_BUDGET_RECOVERY.md`
>
> Recovery protocol commit:
> `63cb10868fd19520b0f0cf8f4f620d574873ae4e`

## Current state

GRPO method gate: PASS.

PURE_RLSD method gate: PASS.

Latest HINDSIGHT DEV4 attempt:

- 16 / 16 fresh rollouts
- target-model generation requests = 113
- critic trajectory calls = 16 in 5 batches
- critic valid = 1 / 16
- critic fallback = 15 / 16
- invalid class = JSON decode errors
- nontrivial turn variation = true
- changed action-token fraction ~= 0.003101
- finite policy loss
- exactly one optimizer update
- teacher forwards = 0
- no CUDA OOM

Decision:

`HINDSIGHT_METHOD_GATE_NOT_CERTIFIED`

Do NOT start HINDSIGHT_RLSD or seed17 train36 yet.

The DEV4 mechanism-gate criterion is now prospectively frozen:

`critic_valid_trajectories == 16 AND critic_fallback_count == 0`

for BOTH HINDSIGHT and HINDSIGHT_RLSD method gates.

## A. Read-only failure attribution

1. Fetch latest main.
2. Do NOT launch a model yet.
3. Inspect all 16 persisted critic outputs from
   `hindsight_actor_mask_startupfix1_dev4_20260926`.
4. For each record capture:
   - turn_count
   - raw response
   - raw byte length
   - generated critic token count if available
   - stop/finish reason if available
   - request max_tokens
   - parse outcome / exact exception
5. Classify invalid outputs:
   - OUTPUT_TRUNCATED_AT_BUDGET
   - GUIDED_DECODING_CONTRACT_BROKEN
   - MALFORMED_WITHOUT_TRUNCATION
   - UNKNOWN_FROM_PERSISTED_EVIDENCE
6. Aggregate by turn_count.
7. Commit/push the read-only attribution report.

## B. If output-budget truncation is supported

Current critic budget is capped at 128 tokens.

If Section A supports truncation/insufficient serialization capacity, apply ONLY
this critic engineering change identically for HINDSIGHT + HINDSIGHT_RLSD:

- critic_cfg.generator.sampling_params.max_generate_length = 512
- request max_tokens = min(512, max(128, turn_count * 64))

Keep unchanged:

- exact Qwen3-8B
- critic prompt
- strict JSON schema/parser
- temperature 0
- top_p 1
- turn-credit transform
- beta 0.5
- criticality_clip 1.0
- DEV4/seed17/H8
- SP2/TP4
- optimizer/rollout budget

Before launch require:

`prompt_token_count + requested_max_tokens <= active critic model context limit`

No silent truncation.

## C. Evidence plumbing

Persist for every critic trajectory before parse:

- turn_count
- generated_token_count
- stop/finish reason
- request_max_tokens
- raw_response_sha256
- raw_response_length
- parse_valid
- parse_error

Aggregate critic validity/fallback and finish-reason counts.

## D. Model-free preflight

8. Strict parser must accept complete synthetic JSON arrays for turn_count 1..8.
9. Truncated synthetic arrays must fail closed.
10. Budget function must be deterministic and return <=512.
11. turn_count=8 must receive 512 tokens.
12. Critic prompt/schema/transform hashes must remain unchanged.
13. HINDSIGHT_RLSD must use same critic budget/parser.
14. GRPO/PURE_RLSD configs remain unchanged.
15. Record:
    `HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT_PASS`

## E. ONE fresh HINDSIGHT retry

16. After A-D PASS, reinitialize exact Qwen3-8B.
17. Run ONE fresh HINDSIGHT DEV4 gate.
18. Use:
    - 16 entirely fresh rollouts
    - frozen DEV4
    - 16 critic trajectory calls
    - strict parser
    - one optimizer-update target
19. Do not reuse old HINDSIGHT rollouts or weights.

PASS requires:

- 16/16 rollout completion
- 16/16 critic validity
- fallback count = 0
- one valid critic record per turn
- finite critic diagnostics
- nontrivial turn variation = true
- finite policy loss
- exactly one optimizer update
- teacher forwards = 0

If PASS:
`HINDSIGHT_METHOD_GATE_PASS`

If any critic fallback remains:
STOP `HINDSIGHT_CRITIC_VALIDITY_RETRY_EXHAUSTED`

If adequate budget but guided decoding still emits malformed non-truncated JSON:
STOP `HINDSIGHT_GUIDED_DECODING_BLOCKED`

Do not lower the criterion after seeing the retry.

## F. HINDSIGHT_RLSD gate

20. Only after HINDSIGHT PASS, run HINDSIGHT_RLSD.
21. Require the SAME 16/16 critic validity / zero-fallback rule.
22. Additionally require existing:
    - teacher/student token identity proof
    - actor-mask proof
    - teacher forward
    - nontrivial token refinement
    - A_turn sign-source proof
    - one optimizer update

## G. Continue after all four gates pass

23. Seal:
    `MONDAY_PILOT_METHOD_GATE_PASS`
24. Immediately run seed17 N=36 quartet:
    - GRPO
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
25. 9 updates / 144 trajectories per method.
26. Validate exports.
27. Run frozen DEV6 evaluation.
28. Generate Monday result pack.

## Hard rules

- do not accept the previous 1/16-valid HINDSIGHT attempt
- exact Qwen3-8B only
- no old/new rollout mixing
- no failed-gate weight continuation
- no Batch-3
- no blind
- no method-specific scientific/runtime divergence
- no lowering the 16/16 critic-validity gate after observing results
- no HINDSIGHT_RLSD before HINDSIGHT PASS
- storage guard remains 1.1 TB
