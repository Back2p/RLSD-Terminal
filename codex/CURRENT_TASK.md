# CURRENT TASK — Attribute PURE_RLSD Actor-Mask Evidence Failure, Repair Evidence Path, Retry Once Conditionally

> Weekend controlled-training priority:
> `docs/140_WEEKEND_CONTROLLED_TRAINING_AND_TERMINAL_BENCH_PRIORITY.md`
>
> PURE_RLSD actor-mask evidence recovery:
> `docs/144_PURE_RLSD_ACTOR_MASK_EVIDENCE_RECOVERY.md`
>
> Recovery protocol commit:
> `f95c8e31a72e9fd67c52e9dc346ce132192f4379`

## Current state (execution update 2026-09-26)

The previously unresolved actor-mask evidence case has now been closed by one
fresh, authorized PURE_RLSD certification attempt.  The append-only result is
`docs/evidence/formal_v23/monday_n36_pilot/method_gates/pure_rlsd_actor_mask_retry1.json`.

`PURE_RLSD_METHOD_GATE_PASS` was recorded for
`pure_rlsd_actor_mask_retry1_dev4_20260926`:

- 16 / 16 fresh rollouts; reward1 / reward0 = 8 / 8;
- 111 generation requests (attempt-level, not rollout count);
- 32 / 32 pre-optimizer identity attestations and 32 / 32 actor-mask
  attestations passed; the latter are distributed rank/microbatch rows, not
  32 independent rollouts;
- observation and nonresponse actor-loss nonzero counts = 0; maximum absolute
  observation loss-mask value = 0;
- teacher forward executed, critic calls = 0;
- finite RLSD tensors and policy loss; token-weight variation was nontrivial;
- exactly one optimizer update; launcher exited 0; no blind/formal evaluation.

This is an engineering method-gate result, not a training-effectiveness or
method-comparison result.  The recorded aggregate `policy_kl` is unusually
large-looking and remains a diagnostic for later review; it was not a frozen
hard-stop threshold.  Do not continue or export this gate's transient weights.

GRPO and PURE_RLSD method gates are considered PASS under the common worker
path.  HINDSIGHT is the next active gate; HINDSIGHT_RLSD and seed17 train36
remain NOT_STARTED.  Continue the frozen order without re-running PURE_RLSD.

## A. Read-only attribution first

1. Fetch latest main.
2. Do NOT launch any model yet.
3. Inspect the exact failed attempt plus exact active Ray-worker runtime.
4. Hash and record active:
   - skyrl_train/workers/worker.py
   - skyrl_train/workers/worker_utils.py
   - skyrl_train/training_batch.py
   - PolicyLoss.forward source
   - Monday common-worker adapter
5. Determine exactly one attribution:
   - A: observation_actor_loss_mask_zero never produced
   - B: produced in worker but lost during reduction/status propagation
   - C: produced and actually below threshold
   - D: artifacts insufficient to distinguish
6. If C:
   STOP `PURE_RLSD_TRUE_ACTOR_MASK_BLOCKED`
   and preserve exact metric/mask evidence.
7. Do not infer active behavior from a repo patch without verifying the runtime
   file actually imported by Ray workers.

## B. Correct invariant

For PURE_RLSD, do NOT require raw non-action advantages to be numerically zero.

Require:

- RLSD token reweighting only changes action/loss-mask positions;
- non-action advantages remain unchanged from baseline;
- observation/non-action positions have zero POLICY-LOSS contribution through
  SkyRL loss_mask.

Pinned SkyRL PolicyLoss must be verified to use the same experience.loss_mask.

## C. Evidence-only actor-mask attestation

If attribution is A, B or D:

8. Add a common-worker PRE-optimizer helper using actual Experience:
   - loss_mask exists
   - response/action mask exists
   - shapes match
   - no actor-loss enabled position outside response
   - observation_mask = response_mask.bool() & ~loss_mask.bool()
9. Persist fsynced event:
   `actor_loss_mask_verified_pre_optimizer`
10. Record exact:
    - response token count
    - action-loss token count
    - observation/nonaction token count
    - nonresponse actor-loss nonzero count
    - observation actor-loss nonzero count
    - max_abs_loss_mask_on_observation
11. Require both nonzero counts == 0 and max_abs == 0.
12. The helper MUST NOT modify masks.

## D. Model-free proof

13. Verify exact active parent path:
    - PolicyWorkerBase.training_step reads experience.loss_mask
    - passes the same loss_mask into actor_loss_fn
    - PolicyLoss.forward uses it in final masked reduction
14. Add positive synthetic multi-turn test.
15. Add negative test with deliberately nonzero observation/nonresponse
    loss-mask entry and require fail closed.
16. Require PURE_RLSD primitive:
    `outside_action_advantages_unchanged == True`
17. Record:
    `PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS`

## E. Status propagation

18. Only after the persisted pre-optimizer attestation passes, custom worker may
    return:
    - terminal_rlsd/observation_actor_loss_mask_zero = 1.0
    - terminal_rlsd/actor_mask_verified_pre_optimizer = 1.0
    - aggregate observation/nonaction token count
    - aggregate actor-loss nonzero count = 0
19. Do not fabricate these if attestation fails.
20. Commit/push tests/evidence and reverse-verify main.

## F. ONE conditional fresh certification run

21. A new PURE_RLSD DEV4 run is authorized ONLY if A/B/D was established and
    model-free preflight PASSes.
22. Reinitialize exact Qwen3-8B.
23. Same frozen DEV4/guidelines/common-worker SP2/TP4/H8.
24. 16 entirely fresh rollouts.
25. Do not reuse previous rollouts or weights.
26. One optimizer-update target.

PASS requires in same run:

- identity attestations all pass
- actor-mask attestations all persist pre-optimizer
- observation/nonaction actor-loss nonzero count = 0
- teacher forward executes
- critic calls = 0
- finite teacher/student log-probs
- nontrivial finite token weighting
- outside_action_advantages_unchanged = true
- finite policy loss
- exactly one optimizer update
- returned identity + actor-mask status fields present

If PASS:
`PURE_RLSD_METHOD_GATE_PASS`

If the fresh run still lacks the repaired evidence:
`PURE_RLSD_ACTOR_MASK_EVIDENCE_RETRY_EXHAUSTED`
STOP.

If any actual observation/nonresponse actor-loss mask is nonzero:
`PURE_RLSD_TRUE_ACTOR_MASK_BLOCKED`
STOP.

No further PURE_RLSD automatic retry.

## G. Continue after PASS

27. Run HINDSIGHT gate.
28. Run HINDSIGHT_RLSD gate with the same actor-mask evidence contract.
29. Seal `MONDAY_PILOT_METHOD_GATE_PASS`.
30. Immediately run seed17 train36 quartet.
31. Validate exports and run DEV6 evaluation.
32. Generate Monday result pack.

## Hard rules

- exact Qwen3-8B only
- no old/new rollout mixing
- no failed-gate weight continuation
- no Batch-3
- no blind
- no Terminal-Bench tuning
- no method-specific runtime divergence
- no weakening actor-mask or identity checks
- no new GPU run before read-only attribution + model-free evidence PASS
- storage guard remains 1.1 TB
