# CURRENT TASK — Weekend: Finish Controlled Training, Then Terminal-Bench Mini

> Weekend priority:
> `docs/140_WEEKEND_CONTROLLED_TRAINING_AND_TERMINAL_BENCH_PRIORITY.md`
>
> Current PPO-OOM recovery:
> `docs/136_MONDAY_POST_ROLLOUT_PPO_OOM_RECOVERY.md`
>
> Weekend-priority commit:
> `65938fbccb8cc2ac76018499551147fa9ca42626`

## Current objective

This weekend's target is:

1. finish the method gate;
2. train GRPO / PURE_RLSD / HINDSIGHT / HINDSIGHT_RLSD on the SAME frozen
   train36 set with identical budgets;
3. evaluate them on the SAME frozen DEV6 set;
4. complete as many FULL paired training seeds as time permits in order
   17 -> 41 -> 73;
5. run a frozen Terminal-Bench mini external sanity check before the Monday
   deadline if feasible.

Do not restart Batch-3.

Do not begin OPD / larger privileged models yet.

## A. Finish method gate first

Continue the already-authorized long-context policy-memory recovery.

Current next step is SP2 GRPO gate under the frozen Stage-B1 profile.

If SP2 policy-OOMs, follow Protocol 136 to SP4.

Once GRPO passes:

- freeze the successful recovered runtime profile;
- use the SAME profile for PURE_RLSD, HINDSIGHT, HINDSIGHT_RLSD;
- require one valid optimizer update and all mechanism diagnostics for each.

Only after all four pass:

`MONDAY_PILOT_METHOD_GATE_PASS`

## B. Controlled train36 training

Use exact Qwen3-8B and the immutable train36 manifest.

Per method/run:

- H8
- 4 tasks/update
- 4 rollouts/task
- 16 trajectories/update
- 9 updates
- 144 trajectories
- each of the 36 tasks exactly once

Fixed method order within every seed:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

Paired seed order:

`17 -> 41 -> 73`

### Seed17 is mandatory

Complete all four seed17 runs.

Do not present a partial quartet as a controlled comparison.

Validate all four final exports.

Then run frozen DEV6 evaluation for:

- BASE
- GRPO seed17
- PURE_RLSD seed17
- HINDSIGHT seed17
- HINDSIGHT_RLSD seed17

This is the first complete weekend comparison.

### Additional paired seeds

After seed17 + DEV6, use measured wall clock only.

If feasible, run the COMPLETE seed41 quartet.

Then, if feasible, run the COMPLETE seed73 quartet.

Never start an extra seed based on method performance.

Never present a partial extra seed as paired evidence.

## C. Terminal-Bench mini

Terminal-Bench is no longer forbidden after the seed17 quartet is complete.

Before the first trained-checkpoint Terminal-Bench call:

1. verify current official stable release/version;
2. freeze exact repository/version/commit;
3. freeze a deterministic cross-domain mini subset;
4. reference-validate it;
5. freeze exact generation/runtime config;
6. commit/push the mini manifest.

Preferred subset = 10 tasks.

If measured deadline runtime cannot support 10, a deterministic 5-task minimum
is allowed ONLY if frozen before any Terminal-Bench model outcome and the
time-budget reason is recorded.

Evaluate at minimum on the exact same frozen subset:

- BASE
- GRPO seed17
- PURE_RLSD seed17
- HINDSIGHT seed17
- HINDSIGHT_RLSD seed17

If seed41/73 complete and time remains, evaluate those final checkpoints too.

Terminal-Bench is an external sanity check only:

- no tuning on it;
- no checkpoint selection from it;
- no subset changes after outcomes;
- no leaderboard claim from the mini subset.

## D. Deadline scheduling

Priority:

1. method gate PASS;
2. seed17 complete quartet + DEV6;
3. additional complete paired seed quartets;
4. Terminal-Bench mini;
5. report formatting.

However, after seed17, use measured runtime projection so an additional seed
quartet does not consume the entire remaining window and eliminate all chance
of the requested Terminal-Bench mini.

This decision may use wall-clock/resource estimates only, never method
performance.

## E. Future phase — not now

After this controlled baseline is established:

- upgrade the RLSD teacher to a larger same-vocabulary model;
- upgrade the Hindsight scorer to a larger same-family model;
- run OPD / stronger-privileged-model experiments against the frozen baseline.

Do not mix that change into the current weekend comparison.

## Hard rules

- exact Qwen3-8B only
- same train36 for every method
- same DEV6 for every method
- same rollout/optimizer budget
- same recovered runtime profile across methods
- no Batch-3
- no partial quartet presented as a comparison
- no Terminal-Bench tuning
- no larger teacher/scorer until baseline comparison is established
- storage guard remains 1.1 TB
