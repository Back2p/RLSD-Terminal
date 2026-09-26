# CURRENT TASK — Continue Monday N=36 Method Gates and Controlled Training

> Weekend controlled-training priority:
> `docs/140_WEEKEND_CONTROLLED_TRAINING_AND_TERMINAL_BENCH_PRIORITY.md`
>
> PURE_RLSD actor-mask evidence recovery:
> `docs/144_PURE_RLSD_ACTOR_MASK_EVIDENCE_RECOVERY.md`
>
> HINDSIGHT Ray socket-path correction:
> `docs/145_MONDAY_HINDSIGHT_RAY_SOCKET_PATH_CORRECTION.md`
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
path. HINDSIGHT remains the next active gate. Its first launcher stopped in
Ray initialization before any target-model request because the Unix socket
path was 110 bytes (Linux limit: 107); the append-only startup-failure record
is `docs/evidence/formal_v23/monday_n36_pilot/method_gates/hindsight_actor_mask_gate1_startup_failure.json`.
This is not a HINDSIGHT method-gate result and consumed zero model calls,
rollouts, critic calls, teacher forwards, or optimizer updates. A distinct
fresh attempt, `hindsight_actor_mask_startupfix1_dev4_20260926`, now uses only
the short temporary-path correction, passed model-free preflight, and has its
config and attempt manifest frozen in
`docs/evidence/formal_v23/monday_n36_pilot/method_gates/hindsight_actor_mask_startupfix1.*`.
The manifest records zero prelaunch counters; reverse-verify its GitHub main
hashes and the transferred runtime files before launching the HINDSIGHT gate.
HINDSIGHT_RLSD and seed17 train36 remain NOT_STARTED. Continue the frozen
order without re-running PURE_RLSD.

## Completed actor-mask evidence contract

Protocol 144's read-only attribution, model-free actor-loss-mask proof,
pre-optimizer attestation plumbing, and the single conditional PURE_RLSD
certification run are complete. See the protocol and append-only evidence
linked above. The fresh PURE_RLSD method gate passed; do not rerun it or reuse
its transient gate weights.

## Current execution sequence

1. Preserve the HINDSIGHT pre-model Ray socket-path failure exactly as recorded.
2. Apply only Protocol 145's short `RAY_TMPDIR` / `TMPDIR` / `TMP` / `TEMP`
   correction. Keep Qwen3-8B, DEV4, seed17, SP2, TP4, H8, 16 fresh rollouts,
   one-update target, common worker, and all method semantics unchanged.
3. Freeze a distinct `hindsight_actor_mask_startupfix1` config and attempt
   manifest with all new output paths. Commit and reverse-fetch/hash-verify
   before any model request. The failed gate1 outputs are immutable evidence.
4. Run the HINDSIGHT method gate. Require the frozen mechanism checks, 16
   fresh rollouts, finite training, and exactly one optimizer update. A
   startup exception before a generation request remains a pre-model
   infrastructure event, never reward zero.
5. Only after HINDSIGHT passes, freeze and run HINDSIGHT_RLSD gate using the
   same runtime profile and actor-mask evidence contract.
6. Only after all four method gates pass, seal
   `MONDAY_PILOT_METHOD_GATE_PASS`, then immediately execute the complete
   seed17 N=36 quartet, exports, DEV6 comparison, and preliminary result pack
   under Protocol 140.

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
