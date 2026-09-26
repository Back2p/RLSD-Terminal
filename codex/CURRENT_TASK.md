# CURRENT TASK — Certify RLSD Identity in Common Worker, Finish Gate, Then Train

> Weekend controlled-training priority:
> `docs/140_WEEKEND_CONTROLLED_TRAINING_AND_TERMINAL_BENCH_PRIORITY.md`
>
> Worker identity recovery:
> `docs/142_RLSD_WORKER_IDENTITY_EVIDENCE_RECOVERY.md`
>
> Common-worker code commit:
> `74c5b8efc7eeeece122fd2c18af1e890f4907112`
>
> Worker-identity tests commit:
> `af69be5c3a8be6892baf26cfafc5e1e7a07e437e`
>
> Recovery protocol commit:
> `06f6b6a3a948c3e2ea2dd22b8ed4b3ce7ce5c491`

## Current state

GRPO previously passed under the old default-worker path.

PURE_RLSD certification attempt #2 completed:

- target generation requests = 106
- rollouts = 16 / 16
- reward1 / reward0 = 8 / 8
- critic calls = 0
- teacher forward = reached
- teacher-logp evidence shards = 32
- nontrivial finite token reweighting = 392 / 2048 positions
- optimizer updates = exactly 1

The attempt then failed because the trainer did not receive the required
worker-returned identity attestation:

`terminal_rlsd/teacher_target_ids_equal_student`

This is classified as:

`METHOD_GATE_EVIDENCE_CONTRACT_INCOMPLETE`

There is currently no evidence of a true token mismatch.

HINDSIGHT and HINDSIGHT_RLSD have not started.

Seed17 controlled training, DEV6 evaluation, and Terminal-Bench have not
started.

## A. Synchronize authoritative common-worker repair

1. Use GitHub plugin authoritative main.
2. Verify latest main contains:
   - `74c5b8e`
   - `af69be5`
   - `06f6b6a`
3. If GPU server git authentication remains unavailable, use the already
   authorized verified runtime-overlay transfer flow.
4. Transfer the exact authoritative
   `scripts/turn_credit_pilot_train.py` and required tests/protocol metadata.
5. Record:
   - server base HEAD
   - authoritative commit
   - local SHA256
   - remote SHA256
6. Require exact SHA256 equality before GPU launch.

## B. Model-free common-worker preflight

7. Run:
   - `tests/test_monday_teacher_identity_metadata.py`
   - `tests/test_monday_worker_identity.py`
   - existing terminal-RLSD alignment/credit tests
   - py_compile on the Monday adapter
8. Verify prompt isolation remains PASS.
9. Verify the Monday `_setup_trainer` uses the project custom policy worker
   for ALL four methods, including GRPO and PURE_RLSD.
10. Verify worker-side identity evidence is persisted BEFORE
    `super().training_step(...)`.
11. Verify the worker directly compares:
    - metadata target IDs
    - actual teacher tensor target suffix
    - actual student tensor response region
    against the sampled rollout response IDs.
12. Verify real mismatches fail closed.

If any fail:

`MONDAY_COMMON_WORKER_IDENTITY_PREFLIGHT_BLOCKED`

STOP.

## C. Revalidate GRPO on the common-worker path

13. Reinitialize exact Qwen3-8B.
14. Run ONE fresh GRPO DEV4 gate:
    - same frozen DEV4
    - SP2 policy sequence parallel
    - vLLM TP4
    - H8
    - 16 fresh trajectories
    - exactly one optimizer update target
15. GRPO must have:
    - no teacher forward
    - no critic call
    - finite policy training
    - exactly one optimizer update
16. Do not merge with the earlier GRPO gate.
17. If PASS, freeze the common-worker runtime path.

## D. Fresh PURE_RLSD certification attempt

18. Reinitialize exact Qwen3-8B.
19. Run ONE fresh PURE_RLSD DEV4 gate under the SAME common-worker/SP2/TP4
    profile.
20. Do not reuse either earlier PURE_RLSD attempt's rollouts or updated weights.
21. Require:
    - 16 / 16 fresh rollouts
    - pre-optimizer identity evidence persisted
    - metadata target IDs == sampled response IDs
    - actual teacher tensor target IDs == sampled response IDs
    - actual student tensor response IDs == sampled response IDs
    - teacher forward reached
    - missing-oracle ratio = 0
    - critic calls = 0
    - nontrivial finite RLSD token reweighting
    - observation/non-action actor-credit mask zero
    - finite policy loss
    - exactly one optimizer update
    - all returned identity attestations = 1

If a true token/tensor mismatch occurs:

STOP:
`PURE_RLSD_TRUE_TOKEN_IDENTITY_BLOCKED`

Preserve exact token rows/diff; do not weaken the check.

## E. Finish remaining method gate

22. After PURE_RLSD PASS, run HINDSIGHT under the SAME common-worker SP2
    profile.
23. Then run HINDSIGHT_RLSD under the SAME profile.
24. HINDSIGHT_RLSD must satisfy the same pre-optimizer tensor identity proof.
25. Require one valid optimizer update and all existing mechanism diagnostics
    for each.
26. Once all four methods PASS, record:
    `MONDAY_PILOT_METHOD_GATE_PASS`

## F. Immediately run controlled train36

27. Do not wait for another Supervisor round-trip.
28. Start seed17 complete quartet:
    - GRPO
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
29. Same train36, same Qwen3-8B initialization, same common-worker SP2/TP4
    runtime, same rollout/optimizer budget.
30. Per method:
    - 9 updates
    - 144 trajectories
31. Validate all four final exports.
32. Run frozen DEV6 evaluation for BASE + all four seed17 checkpoints.
33. Then use measured wall time to decide complete seed41 / seed73 quartets and
    reserve time for the frozen Terminal-Bench mini under Protocol 140.

## Hard rules

- failed attempts are engineering evidence only
- no old/new rollout mixing
- no continuation from failed-gate updated weights
- exact Qwen3-8B only
- no Batch-3
- no method-specific worker/runtime profile differences
- no blind
- no Terminal-Bench tuning
- no larger teacher/scorer before controlled baseline
- storage guard remains 1.1 TB
