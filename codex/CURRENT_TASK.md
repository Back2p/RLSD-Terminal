# CURRENT TASK — Repair PURE_RLSD Metadata Handoff, Finish Method Gate, Then Train

> Weekend controlled-training priority:
> `docs/140_WEEKEND_CONTROLLED_TRAINING_AND_TERMINAL_BENCH_PRIORITY.md`
>
> PURE_RLSD metadata recovery:
> `docs/141_PURE_RLSD_TEACHER_IDENTITY_METADATA_RECOVERY.md`
>
> Metadata repair commit:
> `0396c4f56bd72390488af6bfbab9ef7e5478dec1`
>
> Metadata tests commit:
> `d526a7fdeae63cd87735cc362755392d532bce0a`
>
> Recovery protocol commit:
> `9bc17e9ac028a97e951c34a35ccce9463afb984b`

## Current state

GRPO DEV4 gate under SP2 has PASSed.

PURE_RLSD SP2 first attempt completed 16/16 rollout trajectories but failed
before teacher forward and before optimizer update during identity-metadata
validation.

Attempt-local counters:

- target generation requests = 118
- completed rollouts = 16 / 16
- reward = 8 / 16
- optimizer updates = 0
- critic calls = 0
- teacher forwards = 0
- DEV evaluation = 0

Failure:

`teacher target IDs differ from student response IDs`

Repository inspection indicates the active runtime omitted only
`teacher_target_response_ids` metadata even though teacher construction uses
the same sampled `response_ids`.

The authoritative main now contains a metadata-only, fail-closed repair.

HINDSIGHT and HINDSIGHT_RLSD have not started.

Seed17 controlled training, DEV6 evaluation, and Terminal-Bench have not
started.

## A. Synchronize authoritative repair without relying on server GitHub auth

1. Use the connected GitHub plugin as authoritative source of latest main.
2. Verify latest main contains:
   - `0396c4f`
   - `d526a7f`
   - `9bc17e9`
3. The GPU server may remain on clean base `e8bac946...`.
4. Materialize the exact authoritative
   `scripts/turn_credit_pilot_train.py` in the executor environment and
   transfer it to the GPU server over the already-working executor/server
   channel.
5. Record:
   - server base HEAD
   - authoritative commit
   - local file SHA256
   - remote file SHA256
6. Require exact SHA256 equality before launch.
7. Treat this as an explicit verified runtime overlay; do not claim the server
   git HEAD itself equals latest main.
8. Do not copy unrelated dirty/untracked files.

## B. Run model-free repair preflight

9. Run:
   - `tests/test_monday_teacher_identity_metadata.py`
   - existing terminal-RLSD alignment tests
   - py_compile on the modified adapter
   - git diff / overlay hash verification
10. Re-verify prompt isolation.
11. Require:
   - missing identity metadata is filled from exact
     `generator_output["response_ids"]`
   - matching metadata is accepted
   - real mismatching metadata still fails closed

If any preflight fails:

`PURE_RLSD_METADATA_REPAIR_PREFLIGHT_BLOCKED`

STOP.

## C. Authorized fresh PURE_RLSD gate retry

12. Preserve the first PURE_RLSD failed attempt and its logs/accounting.
13. Do NOT reuse or merge its 16 rollout objects.
14. Run exactly ONE fresh PURE_RLSD DEV4 gate attempt with:
   - exact same DEV4
   - exact same seed/sampling derivation
   - H8
   - 4 rollouts/task = 16 fresh trajectories
   - exact Qwen3-8B
   - SP2 policy sequence parallel
   - vLLM TP4
   - same CPU offload / gradient checkpointing / reshard profile
   - same teacher guideline manifest
   - exactly one optimizer update target
15. Require:
   - 16/16 fresh rollouts
   - teacher forward reached
   - teacher target IDs == exact sampled student response IDs
   - missing-oracle ratio = 0
   - no Hindsight redistribution
   - nontrivial action-token RLSD reweighting
   - zero observation/non-action actor credit
   - finite policy loss
   - exactly one optimizer update completes

If target-ID mismatch recurs:

STOP:
`PURE_RLSD_TRUE_TOKEN_IDENTITY_BLOCKED`

Preserve exact student/teacher token diff; do not weaken the check.

## D. Finish the four-arm method gate

16. After PURE_RLSD PASS, run HINDSIGHT under the SAME SP2 runtime profile.
17. Then run HINDSIGHT_RLSD under the SAME SP2 runtime profile.
18. HINDSIGHT_RLSD must pass the same exact teacher-target identity check.
19. Once GRPO / PURE_RLSD / HINDSIGHT / HINDSIGHT_RLSD each have exactly one
    valid optimizer update, record:
    `MONDAY_PILOT_METHOD_GATE_PASS`

## E. Immediately run controlled train36

20. Do not wait for another Supervisor round-trip.
21. Start seed17 complete quartet:
    - GRPO
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
22. Same train36, same Qwen3-8B init, same SP2 runtime, same optimizer/rollout
    budget.
23. Per method:
    - 9 updates
    - 144 trajectories
24. Validate all four final exports.
25. Run frozen DEV6 evaluation for BASE + all four seed17 checkpoints.
26. Then use measured wall time to decide complete seed41 / seed73 quartets and
    reserve time for the frozen Terminal-Bench mini under Protocol 140.

## Hard rules

- failed PURE_RLSD attempt is engineering evidence only
- no old/new rollout mixing
- no Batch-3
- no model downgrade
- no method-specific runtime profile changes
- no blind
- no Terminal-Bench tuning
- no larger teacher/scorer before the controlled baseline is established
- storage guard remains 1.1 TB
