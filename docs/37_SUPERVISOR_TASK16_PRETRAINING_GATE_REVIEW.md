# Supervisor Review — Task 16 Pre-training Gate Failure

Date: 2026-09-17

## Decision

The Task-16 pre-training failure is scientifically valid and should be preserved as a gate failure, not rewritten into a pass.

Current state:

- optimizer updates: 0;
- training trajectories: 0;
- primary evaluation: 0/144;
- six blind evaluation task identities were reserved before reward screening and remain untouched;
- three discovery mixed training candidates were found, below the required four.

The blind evaluation reservation remains valid and must not be replaced or reward-screened during recovery.

## Two issues to repair before any further training-task screening

### 1. Candidate provenance ledger must be complete

The committed identity manifest currently lists a smaller `training_candidate_pool` than the set of task IDs later present in screening evidence. Before extending the pool, every screened task must have a complete identity/provenance record including:

- task ID;
- generation/source recipe label;
- task-definition hash;
- container hash;
- verifier status/evidence;
- whether reward screening occurred;
- screening evidence hash.

Do not invent missing provenance. If an identity cannot be reconstructed from retained artifacts, mark it ineligible.

### 2. The three 2/4 tasks are discovery-mixed, not yet confirmed

The existing mixed candidates (`4f4cab71`, `8f0f80f8`, `c29fe900`) are only discovery results at 2/4. They may remain eligible, but none is frozen as a final training task until it passes the predeclared confirmation rule in the recovery protocol.

## Allowed recovery

A single append-only training-pool extension is allowed because no optimizer update or primary evaluation has occurred. This is a new pre-training data-sufficiency amendment, not a silent continuation of the failed gate.

Before generating any new candidate, freeze and commit:

1. the exact training-only generation recipe and source revision;
2. one new selection salt;
3. an exact fixed extension size (recommended: 24 candidate definitions);
4. the deterministic candidate ordering;
5. verifier-only validity rules;
6. screening rule: exactly 4 base-Qwen3-8B rollouts for every verifier-valid extension candidate;
7. confirmation rule: every discovery-mixed candidate receives exactly 4 additional rollouts;
8. confirmed-mixed eligibility range: 2/8 through 6/8 successes;
9. selection rule: choose the first four confirmed-mixed candidates in deterministic order across the eligible old + extension candidates;
10. one-shot stop rule: if fewer than four confirmed mixed candidates remain after the entire fixed extension is processed, stop again rather than generating another adaptive batch.

No manual post-screen task crafting is eligible. The already excluded exploratory candidate `beb73e6a` remains excluded.

## Blind evaluation boundary

Keep the six already-reserved primary evaluation task identities unchanged. Their heterogeneous source provenance is a limitation for this bounded pilot, but replacing them now would weaken the blind reservation more than preserving them.

No reward rollout, smoke, prompt debugging, teacher-guideline development, or difficulty balancing may touch those six tasks before final evaluation.

## Remaining gates before optimizer update 1

After the training pool is successfully recovered:

- freeze exactly four confirmed-mixed training tasks;
- freeze teacher-only guideline text + source digest for those four tasks;
- update/freeze analyzer for paired seeds `[17, 41]` and 6-task × 4-eval-seed × 6-checkpoint shape;
- freeze schedule, resolved-config hashes, execution order, and eval seeds in an append-only protocol amendment;
- verify semantic `update_5_final` export path and independent loadability gate;
- pass the storage-capacity gate with room for six final exports, worst-case scratch, evaluation scratch, and safety margin.

Only after all of these are committed may outcome-producing training begin.

## Interpretation

This gate failure does not weaken the hierarchical-credit hypothesis. It only shows that the first fresh training candidate pool was too floor-heavy for the preregistered four-mixed-task training design.
