# CURRENT TASK — Run the Monday N=36 Deadline Pilot Before Batch-3

> Deadline-pilot protocol:
> `docs/133_MONDAY_DEADLINE_N36_PILOT_PROTOCOL.md`
>
> Pilot protocol commit:
> `a3c9ffdc7364b2d5cfd7287228d4af5e1e9c70bf`
>
> Original confirmatory path remains:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`
> and
> `docs/132_FORMAL_V23_BATCH2_SEAL_AND_BATCH3_EXPANSION.md`

## Priority change

The immediate priority is now the Monday reporting deadline.

Do NOT spend the weekend completing Batch-3 before producing a real training
result.

Batch-3 is deferred, not deleted.

The Monday pilot is explicitly preliminary and does not claim that the
Protocol-109 diversity gate passed.

## Current scientific state

After Batch-2:

- cumulative canonical outcomes = 1280
- cumulative target-model attempts = 1282
- historical infra failures/retries = 2 / 2
- cumulative CORE_MIXED = 36
- quantity gate >=32 = PASS
- native-family diversity gate = 4 / 6 = FAIL
- optimizer/critic/teacher/blind/formal evaluation = 0

No formal trained model exists yet.

## Execute now

### A. Seal Batch-2

1. Seal Batch-2 from authoritative canonical/event ledgers.
2. Verify:
   - 256 canonical
   - 256 target-model attempts
   - 65 reward=1
   - 191 reward=0
   - 0/0 Batch-2 infra failure/retry
3. Reproduce the cumulative 36 CORE_MIXED pool and family counts.
4. Commit/push the compact Batch-2 seal.

### B. Freeze Monday pilot

5. Freeze ALL 36 current CORE_MIXED tasks as the immutable N=36 pilot train
   manifest.
6. No Batch-3 task/outcome may enter this pilot.
7. Verify no DEV/blind overlap.
8. Freeze deterministic type-balanced task order.

### C. Freeze exposed DEV split

9. From the existing exposed DEV10:
   - freeze 4 tasks for the method/runtime benchmark, maximizing family span;
   - freeze the remaining 6 as MONDAY_PILOT_DEV_EVAL.
10. Pilot-eval seeds = [311,313].
11. Do NOT touch blind primary/alternate.

### D. Mandatory method/runtime gate

12. Run BASE inference timing plus one DEV optimizer update for each:
    - GRPO
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
13. Verify all four trainable methods are scientifically distinct exactly as
    Protocol 133 requires.
14. If any method is invalid/aliased:
    STOP `MONDAY_PILOT_METHOD_GATE_BLOCKED`.

### E. Seed17 pilot training

15. Reinitialize exact Qwen3-8B for every method.
16. Use seed17 for all four methods.
17. Use the exact same N=36 task manifest/order/budget.
18. Schedule:
    - 4 tasks/update
    - 4 rollouts/task
    - 16 trajectories/update
    - 9 updates/run
    - each task appears exactly once/run
    - 144 trajectories/method
19. Run in fixed order:
    1. GRPO
    2. PURE_RLSD
    3. HINDSIGHT
    4. HINDSIGHT_RLSD
20. Do not reorder or stop based on performance.
21. Validate one final semantic export per method.

### F. Monday pilot evaluation

22. Evaluate BASE + four seed17 final checkpoints on:
    - the frozen 6 DEV-eval tasks
    - seeds [311,313]
    - 12 trajectories/checkpoint
23. Total pilot eval = 60 trajectories.
24. No optimizer, critic, or teacher during evaluation unless needed only for
    the trained inference path; normally none are needed.
25. Do not call blind or Terminal-Bench.

### G. Monday result pack

26. Produce:
    - training curves
    - final training summary
    - method mechanism diagnostics
    - DEV6 success comparison
    - wall time
    - peak GPU/disk
    - export/loadability status
    - concise figure/table for Monday
27. Label all results:
    `PRELIMINARY SINGLE-SEED DEADLINE PILOT`
    unless a complete extra seed quartet is finished.

## Optional additional seeds

Only after seed17 quartet + DEV pilot evaluation are fully complete:

- use measured wall clock only to decide whether a COMPLETE seed41 quartet can
  finish before the reporting deadline;
- if yes, run all four methods for seed41 under the same 9-update schedule;
- seed73 is treated the same after seed41.

Never begin an extra seed if only part of the four-method paired quartet is
likely to finish.

Never use interim method reward to make this decision.

## Batch-3 handling

If Batch-3 has not started:

- do not start it before the seed17 Monday pilot result pack is complete.

If only model-free Batch-3 qualification has already started:

- preserve all evidence;
- do not start Batch-3 Qwen screening;
- stop/defer at the next safe model-free checkpoint;
- do not use Batch-3 qualification outcomes in the pilot manifest.

After Monday, resume Protocol 132/123 from the frozen point.

## Hard rules

- Pilot N=36 is NOT the final formal N.
- No blind evaluation.
- No Terminal-Bench method selection.
- No coefficient tuning from pilot outcomes.
- No checkpoint selection by DEV performance.
- No continuation of pilot checkpoints into later formal runs.
- Formal runs later reinitialize from exact base Qwen3-8B.
- Pilot outcomes cannot change the already-frozen formal hypotheses/method
  definitions/seeds/blind protocol.

Storage hard guard remains 1.1 TB.

Healthy pilot execution does not require another Supervisor round-trip.
