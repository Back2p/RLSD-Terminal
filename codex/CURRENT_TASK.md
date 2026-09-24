# CURRENT TASK — Execute Formal v2.3 End-to-End Controlled Experiment

> Master experiment protocol:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`
>
> Master protocol commit:
> `54835faaf94ec3bf296e58771aca856a91842bc6`
>
> Continue to obey all earlier screening/qualification/source/runtime repair
> protocols where they are more specific.

## Immediate state

Batch-1 model-free qualification is complete:

- 32 RUNTIME_QUALIFIED
- exclusions: ordered_index 264 and 272
- Batch-1 target-model calls = 0
- current Batch-1 pre-Qwen freeze is not yet committed

## Execute now

1. Commit/push Batch-1 qualification + family + source-resolution + screening
   execution manifests and ledgers to GitHub main.
2. Verify the pre-Qwen freeze from main.
3. Run Batch-1 H8 screening: ranks 97..128, seeds 70768..71023, 32x8.
4. Seal Batch-1.
5. If Protocol-109 quantity/diversity gates are unmet, automatically continue
   deterministic +32 qualification -> freeze -> H8 screening batches up to the
   256-candidate cap.
6. When screening succeeds, freeze:
   - full CORE_MIXED pool
   - deterministic balanced candidate subsets N=32/40/48/56/64 where feasible.
7. Run the DEV-only five-condition benchmark:
   - BASE
   - GRPO
   - PURE_RLSD
   - HINDSIGHT
   - HINDSIGHT_RLSD
8. Use measured runtime to select the largest feasible N:
   - preferred projected full experiment <=72h
   - hard maximum <=96h
   - preserve 3 paired training seeds [17,41,73]
   - do not remove methods/seeds merely to fit time.
9. Freeze exact formal training configs/manifests and method-equivalence gates.
10. If all scientific/runtime/storage gates pass, run all 12 formal training
    runs:
    - 4 trainable methods x 3 paired seeds.
11. Validate all final exports.
12. Freeze and run primary blind evaluation:
    - 16 blind-primary tasks
    - eval seeds [211,223,227,229]
    - BASE + 12 final trained checkpoints
    - 832 nominal evaluation trajectories.
13. Generate the pre-registered final figures:
    - Figure 1: blind success by method, seed dots + mean/variability
    - Figure 2: paired mechanism deltas
    - Figure 3: task-family generalization
    - supporting run/metric table.
14. Produce the final scientific report.

## Paired training seeds

Exactly:

`[17, 41, 73]`

Every trainable method uses all three seeds.

## Method definitions

- BASE: frozen original Qwen3-8B, no training
- GRPO: trajectory/outcome credit only
- PURE_RLSD: GRPO episode advantage + RLSD action-token reweighting only
- HINDSIGHT: GRPO episode advantage + Hindsight turn credit only
- HINDSIGHT_RLSD: Hindsight turn credit + RLSD action-token refinement

No method-specific task pool, schedule, rollout budget, optimizer budget, or
blind set.

## Time/task rule

Candidate N:

`32,40,48,56,64`

Select the largest available balanced CORE_MIXED N whose measured projected
full experiment fits <=72h.

If none, use largest <=96h.

If N=32 exceeds 96h:

`FORMAL_MAIN_EXPERIMENT_TIME_BUDGET_BLOCKED`

STOP.

## Hard STOP conditions

Stop for review on:

- scientific identity/hash mismatch
- blind contamination/exposure before formal eval
- method implementation/equivalence gate failure
- N=32 projected >96h
- storage safety failure
- repeated unresolved infrastructure failure
- any new decision that would depend on observed formal-training/blind outcomes

Healthy deterministic progression through the frozen gates does NOT require
another Supervisor round-trip.

Do not select checkpoints/methods based on blind outcomes.
