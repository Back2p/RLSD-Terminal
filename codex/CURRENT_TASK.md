# CURRENT TASK — Repair PURE_RLSD Row Alignment, Retry Once, Then Finish Gate

> Weekend controlled-training priority:
> `docs/140_WEEKEND_CONTROLLED_TRAINING_AND_TERMINAL_BENCH_PRIORITY.md`
>
> Common-worker identity protocol:
> `docs/142_RLSD_WORKER_IDENTITY_EVIDENCE_RECOVERY.md`
>
> PURE_RLSD row-alignment recovery:
> `docs/143_PURE_RLSD_ROW_ALIGNMENT_RECOVERY.md`
>
> Row-alignment recovery commit:
> `1dc7aafdcc866919e4939646b65ae4e58c1cbee5`

## Current state

Latest fresh PURE_RLSD DEV4 gate completed:

- 16 / 16 fresh rollouts
- target generation requests = 111
- critic calls = 0
- recorded teacher forwards = 0
- completed optimizer updates = 0

It failed before token-value comparison in the common-worker pre-optimizer
identity guard:

`teacher tensor batch does not align with target identity rows`

Classification:

`RLSD_BATCH_ROW_ALIGNMENT_BLOCKED`

This is NOT evidence of a true token mismatch.

Do not report token-value disagreement.

The failed attempt remains isolated engineering evidence.

HINDSIGHT, HINDSIGHT_RLSD, and seed17 training remain NOT_STARTED.

## A. Repair only row-aligned metadata transport

1. Fetch latest main.
2. Verify pinned SkyRL remains:
   `fc591709e31e215c0147db748cb03208bb1c9e8b`
3. Inspect the ACTIVE runtime imported by Ray workers, not merely the committed
   patch file.
4. Verify whether active `TensorBatch.chunk()` still copies metadata unchanged.
5. Apply the existing committed Monday metadata-slicing semantics or an
   equivalent project-owned runtime overlay.
6. Do not modify tensors, ordering, masks, advantages, loss math, teacher
   guidelines, model, H8, SP2, TP4, seeds, or optimizer settings.
7. Do not weaken or bypass the identity guard.

Required row-aligned keys include at least:

- uids
- turn_metadata
- teacher_target_response_ids
- turn_credit_records when present
- turn_credit_values when present

## B. Mandatory model-free 16 -> 8 -> 1 proof

8. Construct 16 distinguishable synthetic rows.
9. Prove exact DP-equivalent chunking:
   - 16 global rows
   - shard0 rows0..7
   - shard1 rows8..15
   - tensors and all row metadata remain identical by row identity.
10. Then chunk every 8-row shard at microbatch size1.
11. For every resulting microbatch require:
    - teacher tensor rows = 1
    - student tensor rows = 1
    - turn_metadata rows = 1
    - teacher_target rows = 1
    - exact task/rollout/sample identity match.
12. Repeat with turn_credit_records / turn_credit_values populated.
13. Add a deliberate misalignment negative test and require fail closed.
14. Record:
    `MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS`

## C. Prove active runtime identity

15. Record SHA256 of active runtime:
    - training_batch.py
    - worker_utils.py
    - authoritative Monday adapter
16. Record exact overlay/diff implementing row slicing.
17. Commit/push evidence and reverse-verify from GitHub main.
18. Model-free GRPO regression:
    - tensors/shapes unchanged
    - no teacher/critic path
    - scientific/optimizer config unchanged.
19. If the repair touches anything beyond metadata transport, STOP and rerun
    GRPO before PURE_RLSD.

## D. Exactly one fresh PURE_RLSD retry is authorized

20. After A-C PASS, reinitialize exact Qwen3-8B.
21. Run ONE completely fresh PURE_RLSD DEV4 gate.
22. Same:
    - frozen DEV4
    - frozen guidelines
    - common-worker SP2/TP4 profile
    - H8
    - 16 fresh rollouts
    - one optimizer-update target
23. Do not reuse any prior PURE_RLSD rollouts or weights.

For every actual RLSD microbatch require before parent training:

- teacher tensor row count == target metadata row count == turn metadata row count
- metadata target IDs == sampled response IDs
- teacher tensor target IDs == sampled response IDs
- student tensor response IDs == sampled response IDs

Persist identity evidence before teacher/loss/optimizer path.

## E. PASS / STOP

PURE_RLSD PASS additionally requires:

- teacher forward actually executed
- critic calls = 0
- finite teacher/student log-probs
- nontrivial finite token reweighting > 0
- observation/non-action actor-credit zero
- finite policy loss
- exactly one completed optimizer update
- all identity attestations returned = 1

If row alignment fails again:

STOP:
`PURE_RLSD_ROW_ALIGNMENT_RETRY_EXHAUSTED`

If rows align but token values truly differ:

STOP:
`PURE_RLSD_TRUE_TOKEN_IDENTITY_BLOCKED`

Do not weaken either check.

## F. Continue immediately after PURE_RLSD PASS

24. Run HINDSIGHT method gate.
25. Run HINDSIGHT_RLSD method gate under the same common-worker profile.
26. HINDSIGHT_RLSD must also pass row/token identity proof.
27. Once all four arms PASS:
    `MONDAY_PILOT_METHOD_GATE_PASS`
28. Immediately run seed17 N=36 quartet:
    - GRPO
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
29. 9 updates / 144 trajectories per method.
30. Validate final exports.
31. Run frozen DEV6 evaluation.
32. Generate Monday result pack.

## Hard rules

- exact Qwen3-8B only
- no old/new rollout mixing
- no continuation from failed-gate weights
- no Batch-3
- no blind
- no method-specific runtime profile changes
- no identity-guard weakening
- no silent retry beyond the single authorized fresh PURE_RLSD retry
- global_step labels are not optimizer-update evidence
- storage guard remains 1.1 TB
