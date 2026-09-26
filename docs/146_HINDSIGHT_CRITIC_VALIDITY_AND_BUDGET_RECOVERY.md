# Monday N=36 Pilot — HINDSIGHT Critic Validity Gate and Output-Budget Recovery

Date: 2026-09-27

Status: PROSPECTIVE MECHANISM-GATE CRITERION + ONE CONDITIONAL FRESH HINDSIGHT RETRY

## 0. Decision on the completed HINDSIGHT attempt

Attempt:
`hindsight_actor_mask_startupfix1_dev4_20260926`

Observed:

- 16 / 16 fresh rollouts;
- 113 target-model generation requests;
- 16 critic trajectory calls in 5 batches;
- critic-valid trajectories = 1 / 16;
- critic-invalid/fallback trajectories = 15 / 16;
- invalid reason class = JSON decode errors;
- one finite optimizer update;
- nontrivial turn variation = true;
- changed action-token fraction ~= 0.003101;
- no teacher forward;
- no CUDA OOM.

Decision:

`HINDSIGHT_METHOD_GATE_NOT_CERTIFIED`

Do NOT accept this attempt as a HINDSIGHT method-gate PASS.

Rationale: the method gate is intended to certify that the HINDSIGHT arm
actually exercises the frozen post-hoc turn-credit mechanism. A trajectory
that falls back receives the original episode advantage rather than valid
post-hoc turn redistribution. With 15/16 fallbacks, this attempt is dominated
by fallback behavior and does not certify the intended mechanism.

This is not an effectiveness conclusion.

---

## 1. Freeze the mechanism-gate validity criterion now

For the DEV4 one-update method gate, require:

`critic_valid_trajectories == critic_attempted_trajectories == 16`

and therefore:

`critic_fallback_count == 0`

This 16/16 requirement applies prospectively to:

- HINDSIGHT DEV4 method gate;
- HINDSIGHT_RLSD DEV4 method gate.

Reason for using 100% at the gate:

- the gate is a mechanism-certification test, not a robustness benchmark;
- strict JSON schema + deterministic critic temperature are already part of
  the frozen mechanism;
- fallback is a safety path, not the desired credit estimator;
- accepting an arbitrary post-hoc ratio such as 50%, 75%, or 90% after
  observing 1/16 would create an outcome-driven threshold.

Do not retrofit this 16/16 rule as a claim about earlier experiments.

---

## 2. Read-only diagnose the 15 invalid critic responses first

Before changing runtime or launching a model, inspect all 16 critic outputs
from the failed attempt.

For each trajectory record:

- turn_count;
- raw critic response byte length;
- raw critic response;
- exact generated token count if available;
- exact stop/finish reason if available;
- request max_tokens;
- parse result;
- parse exception.

Aggregate by turn_count.

Classify each invalid response as one of:

- `OUTPUT_TRUNCATED_AT_BUDGET`
- `GUIDED_DECODING_CONTRACT_BROKEN`
- `MALFORMED_WITHOUT_TRUNCATION`
- `UNKNOWN_FROM_PERSISTED_EVIDENCE`

Do not infer truncation merely from JSONDecodeError if token/finish evidence is
available.

---

## 3. Existing budget is a concrete suspect

Current critic runtime uses:

- `critic_cfg.generator.sampling_params.max_generate_length = 128`
- request:
  `max_tokens = max(32, min(128, turn_count * 32))`

For H8 this hard-caps the strict JSON array at 128 generated tokens even when
there are up to eight required objects.

The observed errors are consistent with incomplete JSON, but Section 2 must
confirm the actual failure mode before a new GPU attempt.

---

## 4. Authorized output-budget repair if truncation/insufficient budget is supported

If Section 2 shows truncation OR persisted evidence is insufficient but the raw
invalid strings are structurally incomplete at the current cap, authorize an
engineering-only critic-output-budget change.

Keep unchanged:

- exact Qwen3-8B;
- HINDSIGHT prompt text;
- completed-trajectory inputs;
- strict JSON schema;
- parser;
- temperature = 0;
- top_p = 1;
- top_k = -1;
- min_p = 0;
- turn-credit formula;
- beta = 0.5;
- criticality clip = 1.0;
- DEV4;
- seed17;
- H8 student rollout horizon;
- SP2 / TP4 policy runtime;
- optimizer and rollout budget.

Change critic generation capacity identically for HINDSIGHT and
HINDSIGHT_RLSD:

- `critic_cfg.generator.sampling_params.max_generate_length = 512`
- request:
  `max_tokens = min(512, max(128, turn_count * 64))`

This is an output-serialization capacity fix only; it does not change the
critic task, scoring semantics, or credit transform.

Before launch, verify for every DEV4 critic prompt:

`prompt_token_count + requested_max_tokens <= active critic model context limit`

No silent prompt or output truncation is allowed.

---

## 5. Critic evidence plumbing required before retry

Persist, per critic trajectory, before parsing:

- turn_count;
- generated_token_count;
- stop_reason / finish_reason;
- request_max_tokens;
- raw_response_sha256;
- raw_response_length;
- parse_valid;
- parse_error if invalid.

After parsing, persist aggregate:

- critic_attempted_trajectories;
- critic_valid_trajectories;
- critic_fallback_count;
- critic_valid_ratio;
- count by finish reason;
- max/mean generated critic tokens by turn_count.

The gate must distinguish:

- schema/parser failure;
- token-budget truncation;
- engine/lifecycle failure.

---

## 6. Model-free preflight

Before the fresh HINDSIGHT retry:

1. Test the strict parser on complete synthetic 1..8-turn JSON arrays.
2. Test deliberately truncated versions and require fail closed.
3. Verify the new token-budget function returns:
   - turn1-2: >=128
   - turn3+: proportional capacity
   - turn8: 512
   - never >512.
4. Verify the critic prompt/schema/transform hashes are unchanged.
5. Verify HINDSIGHT_RLSD will use the exact same critic budget and parser.
6. Verify no PURE_RLSD/GRPO config changes.

Required marker:

`HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT_PASS`

---

## 7. One fresh HINDSIGHT certification retry

After Sections 2–6 PASS, authorize exactly ONE fresh HINDSIGHT DEV4 gate.

Requirements:

- fresh exact Qwen3-8B initialization;
- 16 entirely new rollouts;
- frozen DEV4;
- no reuse of old HINDSIGHT rollouts or transient weights;
- 16 critic trajectory calls;
- strict parser;
- one optimizer-update target.

PASS requires in the same run:

- 16 / 16 rollout completion;
- 16 / 16 critic parse validity;
- fallback count = 0;
- every trajectory has one valid critic record per turn;
- critic diagnostics finite;
- nontrivial turn variation = true;
- finite policy loss;
- exactly one optimizer update;
- teacher forwards = 0;
- no method-specific scientific config divergence.

If all pass:

`HINDSIGHT_METHOD_GATE_PASS`

---

## 8. Stop conditions

If the fresh retry still has any critic fallback:

`HINDSIGHT_CRITIC_VALIDITY_RETRY_EXHAUSTED`

STOP before HINDSIGHT_RLSD.

If guided decoding emits malformed non-truncated output despite adequate
budget:

`HINDSIGHT_GUIDED_DECODING_BLOCKED`

STOP and preserve raw outputs / engine version / schema.

Do not lower the 16/16 gate criterion after seeing the retry.

---

## 9. HINDSIGHT_RLSD gate

Only after HINDSIGHT PASS:

- launch HINDSIGHT_RLSD under the same critic runtime and budget;
- require the same 16/16 critic validity / zero-fallback criterion;
- additionally require the existing RLSD identity, actor-mask, teacher-forward,
  token-refinement, and A_turn sign-source proofs.

Only after all four arms PASS may the seed17 train36 quartet start.

---

## 10. Training-time interpretation

The 16/16 zero-fallback rule above is specifically the small DEV4
mechanism-certification gate.

Do not silently convert it into a post-hoc effectiveness claim.

During seed17 train36, continue to record critic validity/fallback rates
per update and in aggregate. Any unexpectedly material fallback rate must be
reported as mechanism dilution and reviewed before interpreting HINDSIGHT or
HINDSIGHT_RLSD effectiveness.

No threshold for main-training fallback may be chosen using observed method
rewards.

---

## 11. Existing teardown warning

The observed vLLM teardown AttributeError is preserved as engineering evidence.

Because the engine was rebuilt and the training step completed, it is not by
itself a mechanism-gate failure. Do not modify lifecycle code unless the error
causes an incomplete critic call, incomplete training step, or non-clean
resource state in a future run.
