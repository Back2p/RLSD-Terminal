# Emergency Report-First N20 Execution

Date: 2026-09-27

Status: IMMEDIATE EXECUTION; NO MORE RECOVERY REDESIGN BEFORE REPORT

## 0. Current authoritative state

The post-incident N20 fallback is ready:

- deterministic N20 manifest frozen;
- 20/20 original surviving SIF identities retained;
- 20/20 source/SIF hashes frozen;
- 20/20 model-free runtime qualification PASS;
- pristine verifier 0 / reference solution / final verifier 1 / reset / teardown PASS;
- N20 model calls = 0;
- N20 optimizer updates = 0.

Therefore exact-N36 SIF recovery is no longer on the critical path for the
Monday report.

Do not spend more deadline time on N36 SIF recovery before the report.

## 1. Reporting objective

The highest-value minimum deliverable is a same-environment controlled
comparison between:

- GRPO baseline
- HINDSIGHT_RLSD full proposed method

on the frozen N20 common-survivor environment.

The four-arm result remains the desired full deliverable.

## 2. Prospectively freeze report-first arm order

Before any N20 model call, replace the prior execution order with:

1. GRPO
2. HINDSIGHT_RLSD
3. HINDSIGHT
4. PURE_RLSD

Reason:

- deadline survivability only;
- chosen before any N20 outcome/model call;
- ensures that if the deadline interrupts later ablations, the primary
  baseline-vs-full-method comparison exists.

No method hyperparameter, task, seed, rollout budget, or environment differs
across arms.

Record this order change before launch.

## 3. Frozen N20 training budget

For every arm:

- exact Qwen3-8B fresh initialization;
- seed17;
- same frozen N20 tasks/order;
- H8;
- 4 tasks/update;
- 4 rollouts/task;
- 5 updates;
- 80 trajectories;
- no outcome-based stopping.

Do not shrink N20 again before the report unless a hard infrastructure blocker
makes the run impossible.

## 4. Immediate launch

Launch GRPO immediately after config/prelaunch identity checks.

After each arm:

- validate completed update count = 5;
- preserve final checkpoint/export;
- write compact metrics summary immediately;
- record wall time;
- free superseded intermediate checkpoint state when safe;
- begin the next arm without Supervisor round-trip.

Do not wait for DEV6, plotting, or a polished report between arms.

## 5. Report-pack process runs concurrently

While GPU training runs, use CPU-only work to prepare the Monday report pack.

Prepare now:

- experiment design diagram;
- incident/recovery timeline;
- method-gate table;
- N20 task/family table;
- placeholders for training curves/final success.

As soon as GRPO + HINDSIGHT_RLSD finish, produce a minimum report table from
those two same-N20 arms.

Continue HINDSIGHT and PURE_RLSD training while the report pack is being built.

## 6. Deliverable tiers

### Tier 1 — minimum valid report

Available once GRPO + HINDSIGHT_RLSD N20 finish.

May report:

- four method implementations/gates validated;
- post-incident N20 controlled environment;
- same seed/init/budget baseline-vs-full-method result;
- single-seed preliminary result;
- HINDSIGHT/PURE ablations still running if incomplete.

Do NOT claim a four-arm decomposition if the last two are unfinished.

### Tier 2 — desired report

All four N20 arms complete.

Report:

- GRPO
- PURE_RLSD
- HINDSIGHT
- HINDSIGHT_RLSD

with training curves and final metrics.

### Tier 3 — optional after Tier 2

- DEV6
- Terminal-Bench
- extra seed
- blind

None of these may delay Tier 1/2 before the report.

## 7. Existing evidence already reportable

Independently of N20 final outcomes, the report may already state:

- GRPO method gate PASS;
- PURE_RLSD method gate PASS;
- HINDSIGHT method gate validated with strict critic path;
- HINDSIGHT_RLSD method gate validated with strict critic + RLSD path;
- critic output budget issue was repaired before formal N20;
- RLSD token identity / actor-mask evidence path passed;
- original N36 GRPO and PURE_RLSD each completed 9/9 updates before the
  storage incident;
- those pre-incident N36 endpoints are not mixed into the post-incident N20
  controlled primary comparison;
- storage/SIF incident was isolated and a common-environment N20 fallback was
  frozen model-independently.

This is meaningful engineering/research progress even if all four N20 arms are
not finished by presentation time.

## 8. Hard reporting cutoff behavior

Do not fabricate missing results.

If only two N20 arms finish by report time:

label:
PRELIMINARY N20 BASELINE-VS-HIERARCHICAL RESULT

If three finish:
show the three-arm controlled table and mark the fourth RUNNING/NOT_COMPLETE.

If four finish:
show the full four-arm controlled table.

No result from a different N/task environment may be inserted into the same
controlled comparison table.

## 9. No more nonessential work before report

Until Tier 2 is complete, do not run:

- DEV6
- blind
- Terminal-Bench
- Batch3
- extra seeds
- N36 SIF recovery
- storage cleanup
- cosmetic long-form evidence audits

Only hard scientific/runtime failures may interrupt training.
