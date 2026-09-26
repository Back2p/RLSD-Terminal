# Monday N=36 Pilot — PURE_RLSD Actor-Mask Evidence Recovery

Date: 2026-09-26

Status: READ-ONLY ATTRIBUTION + EVIDENCE-ONLY REPAIR; ONE CONDITIONAL FRESH CERTIFICATION RUN

## 0. Latest attempt classification

The fresh PURE_RLSD DEV4 retry after Protocol 143:

- used 16 fresh rollouts;
- completed 16/16 rollouts;
- completed all pre-optimizer row/token identity attestations;
- reached teacher forward;
- reached policy_train;
- completed exactly one optimizer update;
- used zero Hindsight critic calls;
- then failed the trainer gate at:

`RLSD observation/non-action positions did not remain zero-credit`

The current gate conflates:

1. metric absent;
2. metric present but < threshold.

The persistent evidence supplied so far does not contain the metric value.

Therefore classify this attempt as:

`PURE_RLSD_ACTOR_MASK_EVIDENCE_UNRESOLVED`

Do NOT classify it as actor-credit leakage.

Do NOT classify it as PASS.

---

## 1. Correct scientific invariant

For PURE_RLSD, the scientific requirement is:

`observation/non-action tokens contribute zero POLICY-LOSS credit`

It is NOT required that the raw/baseline advantage tensor be numerically zero
outside action tokens.

Project primitive `build_terminal_rlsd_advantages` intentionally leaves
non-action advantages unchanged and relies on SkyRL's actor loss mask.

Pinned SkyRL `PolicyLoss.forward` applies the supplied `loss_mask` in the
final reduction.

Thus the proof must establish:

- no non-response position is actor-loss enabled;
- response observation/non-action positions have loss_mask == 0;
- the exact loss_mask is the mask supplied to PolicyLoss;
- RLSD token reweighting is applied only on action/loss-mask positions.

Do not replace this invariant with "all non-action advantages must equal zero".

---

## 2. Read-only attribution BEFORE any new GPU run

Inspect the exact failed attempt and the exact active runtime imported by the
Ray policy workers.

Record and hash:

- active `skyrl_train/workers/worker.py`;
- active `skyrl_train/workers/worker_utils.py`;
- active `skyrl_train/training_batch.py`;
- common-worker Monday adapter;
- active `PolicyLoss.forward` implementation.

Determine exactly which branch occurred:

### A — metric was never produced

The active parent RLSD worker path does not set:

`terminal_rlsd/observation_actor_loss_mask_zero`

### B — metric produced in microbatch status but lost later

For example during:

- distributed all-reduce;
- status aggregation;
- TrainingOutputBatch collection;
- trainer return/status merge.

### C — metric was present and actually below threshold

If C, preserve its exact value and supporting masks/counts and STOP:

`PURE_RLSD_TRUE_ACTOR_MASK_BLOCKED`

No new certification run is authorized under C.

### D — logs/artifacts are insufficient to distinguish A/B/C

Then continue only with the model-free evidence instrumentation in Sections 3–4.
Do not claim the previous attempt satisfied the invariant.

Required attribution report must explicitly state which source/hash actually
ran. Do not infer active behavior from the project patch file alone.

---

## 3. Evidence-only common-worker attestation

If attribution is A, B, or D, add a project-owned pre-parent-training helper
that verifies the actor-mask invariant directly from the actual Experience.

For every RLSD microbatch:

1. require `loss_mask` exists;
2. require `response_mask/action_mask` exists;
3. require identical shapes;
4. require no actor-loss enabled position outside response_mask;
5. define:
   `observation_mask = response_mask.bool() & ~loss_mask.bool()`
6. compute and persist:
   - response_token_count;
   - action_loss_token_count;
   - observation_nonaction_token_count;
   - nonresponse_actor_loss_nonzero_count;
   - observation_actor_loss_nonzero_count;
   - max_abs_loss_mask_on_observation;
7. require:
   - nonresponse_actor_loss_nonzero_count == 0;
   - observation_actor_loss_nonzero_count == 0;
   - max_abs_loss_mask_on_observation == 0.

Persist an fsynced event BEFORE parent policy training:

`actor_loss_mask_verified_pre_optimizer`

with exact per-microbatch counts and distributed rank.

This helper is evidence-only. It must not modify the mask.

---

## 4. Bind attestation to the actual policy-loss path

Model-free tests must verify the active pinned policy path:

- `PolicyWorkerBase.training_step` assigns
  `loss_mask = experience.loss_mask`;
- that same `loss_mask` is passed to:
  `self.actor_loss_fn(..., loss_mask=loss_mask)`;
- `PolicyLoss.forward` performs its final reduction with the supplied
  `loss_mask`.

Hash the exact active files used for this proof.

Add a negative test:

- inject a nonzero loss-mask value into an observation/non-response position;
- the new pre-optimizer attestation must fail closed.

Add a positive synthetic multi-turn test with real-shaped response/loss masks.

Also require the existing Terminal-RLSD primitive diagnostic:

`outside_action_advantages_unchanged == True`

for PURE_RLSD, demonstrating that token reweighting did not alter non-action
advantages while the actor loss mask excludes them.

Required model-free status:

`PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS`

---

## 5. Status propagation repair

Do not rely solely on an implicit parent metric.

After the pre-optimizer actor-mask attestation succeeds, the custom common
worker may add to its returned status:

`terminal_rlsd/observation_actor_loss_mask_zero = 1.0`

ONLY as a direct representation of that already-persisted attestation.

Also return/persist:

- `terminal_rlsd/actor_mask_verified_pre_optimizer = 1.0`;
- aggregate observation/non-action token count;
- aggregate actor-loss nonzero count = 0.

This is evidence plumbing, not a scientific relaxation.

If the persisted attestation fails, the status MUST NOT be fabricated.

---

## 6. Conditional authorization for ONE fresh certification run

A new PURE_RLSD DEV4 gate is authorized only if Sections 2–5 establish that
the previous failure was A, B, or D and the evidence preflight passes.

Then run ONE fresh certification attempt:

- reinitialize exact Qwen3-8B;
- frozen DEV4;
- frozen guidelines;
- same SP2/TP4 common-worker runtime;
- H8;
- 16 fresh rollouts;
- no prior rollout/weight reuse;
- one optimizer-update target.

This run is an evidence-contract certification retry, distinct from the
Protocol-143 row-alignment retry.

No further automatic PURE_RLSD retries are authorized after this.

---

## 7. PASS requirements

PURE_RLSD passes only if ALL are present in the same fresh run:

- 16/16 rollouts;
- 32/32 expected worker identity attestations or exact runtime-consistent count;
- metadata target == sampled response;
- teacher tensor target == sampled response;
- student tensor response == sampled response;
- actor-loss-mask attestation persisted pre-optimizer for every RLSD microbatch;
- observation/non-action actor-loss nonzero count == 0;
- teacher forward executed;
- critic calls == 0;
- finite teacher/student log-probs;
- nontrivial finite RLSD token weighting;
- `outside_action_advantages_unchanged == True`;
- finite policy loss;
- exactly one completed optimizer update;
- returned status contains both identity and actor-mask attestations.

If PASS:

`PURE_RLSD_METHOD_GATE_PASS`

and continue HINDSIGHT then HINDSIGHT_RLSD without another Supervisor round-trip.

---

## 8. Hard stops

If actual read-only evidence proves the prior metric was present and false:

`PURE_RLSD_TRUE_ACTOR_MASK_BLOCKED`

STOP; no retry.

If the conditional fresh certification run still lacks the evidence after the
model-free propagation repair:

`PURE_RLSD_ACTOR_MASK_EVIDENCE_RETRY_EXHAUSTED`

STOP.

If the fresh run shows nonzero actor-loss mask on observation/non-response
positions:

`PURE_RLSD_TRUE_ACTOR_MASK_BLOCKED`

STOP and preserve exact indices/masks.

Do not weaken the invariant.

---

## 9. After PURE_RLSD PASS

Proceed immediately:

1. HINDSIGHT gate;
2. HINDSIGHT_RLSD gate, including the same actor-mask attestation;
3. seal `MONDAY_PILOT_METHOD_GATE_PASS`;
4. seed17 train36 quartet;
5. DEV6 evaluation;
6. Monday result pack.

No Batch-3, blind evaluation, or method-specific runtime divergence.
