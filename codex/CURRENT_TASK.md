# CURRENT TASK — Recover Post-Rollout PPO OOM, Then Finish Monday Pilot

> Monday pilot:
> `docs/133_MONDAY_DEADLINE_N36_PILOT_PROTOCOL.md`
>
> Teacher-only guideline freeze:
> `docs/134_FROZEN_TEACHER_GUIDELINE_DERIVATION_POLICY.md`
>
> Previous engineering recovery:
> `docs/135_MONDAY_METHOD_GATE_ENGINEERING_RECOVERY.md`
>
> Post-rollout OOM amendment:
> `docs/136_MONDAY_POST_ROLLOUT_PPO_OOM_RECOVERY.md`
>
> Amendment commit:
> `280590ea1955a9e666a3e0eb4794857a92408e9e`
>
> Stage-A failure evidence freeze and Stage-B1 config profile:
> `docs/139_MONDAY_STAGE_A_PPO_OOM_EVIDENCE_AND_SP2_PROFILE.md`

## Current state

GRPO Stage-A DEV4 gate completed all 16 frozen rollouts but failed inside
`ppo_train()` before optimizer update #1.

Observed:

- rollout trajectories = 16 / 16
- reward1 / reward0 = 8 / 8
- target-model generation requests = 107
- critic calls = 0
- teacher forwards = 0
- optimizer updates = 0
- DEV evaluation = 0
- seed17 training = NOT_STARTED

OOM evidence:

- allocation request ~= 9.90 GiB
- GPU0 free at failure ~= 7.16 GiB
- failure occurred after rollout completion during policy training

This satisfies the corrected Stage-B trigger.

Do NOT interpret the failed-attempt reward as method evidence.

## Execute now

### A. Freeze Stage-A failure evidence

1. Preserve:
   `.../logs/dev4_gate/grpo.stageA-tmpfix5-03470ef.log`
2. Verify SHA256:
   `2293539b91e2b7d69579c24911c69923634332aadcd899883c3328d9c1750076`
3. Verify resolved Stage-A GRPO config SHA256:
   `379c750a0efaef6c446e01710abbbcdbcee2241ea2839895078655340001fff1`;
   preserve the accounting-ledger hash, exact OOM stack, and memory snapshot
   in doc 139.
4. Do not overwrite any failed-attempt artifacts.

### B. Implement Stage-B1 policy sequence parallel

5. Fetch latest main.
6. Change the Monday config materializer for ALL four trainable arms and both
   gate/seed17 phases to:
   `trainer.policy.sequence_parallel_size=2`
7. Explicitly retain:
   - `trainer.sequence_parallel_backend=ulysses`
   - `trainer.policy.fsdp_config.cpu_offload=true`
   - `trainer.policy.fsdp_config.reshard_after_forward=true`
   - `trainer.gradient_checkpointing=true`
   - `trainer.policy.gradient_checkpointing=true`
   - policy/ref GPUs = 4/4
   - micro train/forward batch = 1/1
   - vLLM TP = 4
   - exact Qwen3-8B
8. Do NOT change H8, generation budget, task/seed schedule, optimizer, reward,
   parser/verifier, credit coefficients, or rollout count.
9. Regenerate all four DEV4 gate configs and hashes.
10. Run config validation / py_compile / focused tests / git diff --check.
11. Commit/push Stage-B1 runtime amendment before GPU rerun.

### C. Rerun GRPO gate once under SP2

12. Start from clean Ray/GPU state.
13. Run exactly the frozen DEV4 one-update GRPO gate once.
14. Require:
    - 16 exact trajectories
    - finite action log-probs / policy loss / grad norm when reported
    - exact one completed optimizer update
    - no task/seed replacement
15. Record:
    - SP size
    - DP size
    - accumulation steps
    - training microbatch count
    - optimizer-step count
16. If optimizer accounting differs from the intended one-update gate:
    STOP `MONDAY_PILOT_SP_ACCOUNTING_MISMATCH`.

If GRPO SP2 passes:
- freeze SP2 as the common runtime profile;
- run PURE_RLSD -> HINDSIGHT -> HINDSIGHT_RLSD;
- do NOT try SP4.

### D. Stage-B2 only if SP2 still policy-OOMs

17. Preserve SP2 failure evidence.
18. Set ONLY policy sequence parallel:
    `trainer.policy.sequence_parallel_size=4`
19. Keep vLLM TP=4 and all other fields unchanged.
20. Regenerate/hash/commit configs.
21. Verify optimizer accounting.
22. Retry GRPO gate once.

If SP4 still policy-OOMs:

STOP:
`MONDAY_PILOT_LONG_CONTEXT_POLICY_MEMORY_BLOCKED`

Do not reduce model size/N/H8/rollouts/generation budget/task count without a
new explicit user/Supervisor decision.

### E. Finish method gate and Monday pilot

23. Once GRPO passes, use the SAME recovered SP profile for all arms.
24. Complete one valid optimizer update for:
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
25. Require all existing mechanism diagnostics.
26. Commit/push gate evidence and record:
    `MONDAY_PILOT_METHOD_GATE_PASS`
27. Immediately run seed17 N=36:
    - 9 updates/method
    - 144 trajectories/method
    - fixed order GRPO -> PURE_RLSD -> HINDSIGHT -> HINDSIGHT_RLSD
28. Validate exports.
29. Run frozen DEV6 evaluation.
30. Generate Monday result pack.

## Hard rules

- No Batch-3 before Monday result pack.
- No blind.
- No Terminal-Bench.
- No Qwen3-1.7B.
- No scientific-budget changes.
- No method-specific SP/runtime profile differences.
- No using failed gate reward for scientific conclusions.

Storage guard remains 1.1 TB.
