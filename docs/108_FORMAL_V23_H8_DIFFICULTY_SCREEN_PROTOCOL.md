# Formal v2.3 — Formal H8 Freeze + Training-Screen Difficulty Protocol

Date: 2026-09-22

## 0. Accepted evidence

Accepted clean-pool seal:

- commit: `4d5d4720573160751cb14a664badfdeec5b81a4e`
- status: `PHASE_A_CLEAN_POOL_COMPLETE_FORWARD_ONLY`
- blind primary: 16
- blind alternate: 8
- training-screen candidates: 96
- all formal-pool model counters before screening: 0

Accepted DEV H8/H16 calibration seal:

- commit: `6780ec0660e2e3e1b910e3d1752472aefabdfffb`
- canonical DEV rollouts: 160/160
- positive control: 10/10 PASS
- H8: 27/80
- H16: 29/80
- paired transitions: 0->0 = 50, 0->1 = 3, 1->0 = 1, 1->1 = 26
- H8 floor tasks: 5
- H16 floor tasks: 5
- H8 horizon-hit fraction: 0
- H16 horizon-hit fraction: 0
- H8 parser-invalid turn fraction: 0.15665
- H16 parser-invalid turn fraction: 0.18616
- H8 command-timeout turn fraction: 0.00182
- H16 command-timeout turn fraction: 0.01074
- H16 conversation-context-limit events: 1
- lifecycle failures: 0
- diagnostic status: `DEV_HORIZON_INCONCLUSIVE`

The diagnostic label remains unchanged.

---

## 1. Formal horizon decision

Freeze the formal interaction horizon as:

`FORMAL_HORIZON = H8`

This is an experimental-design decision, not a reclassification of the DEV
diagnostic result.

### Rationale

The DEV experiment did not establish a material benefit for H16:

- success gain was only +2/80, below the predeclared +8/80 clear-support rule;
- none of the five H8 floor tasks became non-floor under H16;
- horizon-hit fraction was already 0 at H8, so H16 did not relieve observed
  horizon truncation pressure;
- H16 had slightly higher parser-invalid and command-timeout turn fractions;
- H16 produced one conversation-context-limit event;
- H16 consumes a larger interaction/context budget.

Protocol 106's fully-parser-valid >=80% health gate was not met by either arm.
Therefore do NOT rename the DEV result to `DEV_H8_SUFFICIENT`.

The scientifically preserved statement is:

`DEV_HORIZON_INCONCLUSIVE`

The forward experimental-design decision is:

`FORMAL_HORIZON_FROZEN_H8`

No future training-screen outcome may change this horizon.

---

## 2. Formal training-screen population

Use exactly the frozen 96-task training-screen manifest from Phase A:

`docs/evidence/formal_v23/phase_a/training_screen_96.json`

Do not add, remove, or replace identities based on model outcomes.

Do not touch:

- blind primary 16;
- blind alternate 8.

Blind model calls remain zero.

---

## 3. Frozen screening model/runtime contract

Use the exact Qwen3-8B artifact sealed by the DEV calibration:

`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`

All model/tokenizer/weight hashes must match the sealed DEV model identity.

Use the same H8 generation contract:

- max_turns = 8
- thinking = ON
- per-turn max generation = 4096
- max input length = 36608
- context limit = 40960
- temperature = 0.7
- top_p = 0.95
- min_p = 0
- top_k = -1
- stop strings:
  - `</command>`
  - `</action>`
- same prompt/action parser
- same command execution semantics
- same verifier/reward semantics

Use the r2 fully-offline verifier runtime:

- runtime: `formal-v23-forward-only-offline-runtime-20260922-r2`
- runtime manifest SHA256:
  `59c2a245379ae86564837c7f64b750e7b7381702826b0efc7cb9c5db25287032`
- relay manifest SHA256:
  `b472e6c911859fea4214706c1249da2881ef1ba45766b670e4354d02abb9dab1`
- offline bundle manifest SHA256:
  `d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08`

No verifier-time network dependency fetch.

---

## 4. Frozen screening schedule

For each of the 96 training-screen tasks:

- exactly 8 H8 rollout slots;
- total canonical trajectories = 96 * 8 = 768.

Let `screen_rank = 0..95` in the exact frozen training-screen manifest order.

Let `slot = 0..7`.

Effective seed:

`70000 + screen_rank * 8 + slot`

Thus the exact seed range is:

`70000..70767`

Each task receives its eight consecutive predeclared seeds.

No adaptive resampling based on reward.

No extra rollout merely because a task is near a category boundary.

---

## 5. Valid-outcome and infrastructure retry rule

Reward 0 is valid data.

Parser-invalid/model-generated bad actions are valid model outcomes and are not
retries.

A retry is allowed only when no usable model trajectory was sealed because of a
clearly external infrastructure failure.

For an infrastructure failure:

- retry the exact same task/slot/seed;
- at most 1 retry;
- record both attempts.

If the retry also fails, STOP:

`FORMAL_SCREEN_INFRA_BLOCKED`

Do not replace that task with another identity.

Do not retry to improve reward.

---

## 6. Difficulty categories — frozen before screening

After all eight valid rollouts for a task, let:

`s = number of reward-1 rollouts out of 8`

Classify exactly:

- `FLOOR`: s = 0
- `HARD_RESERVE`: s = 1
- `CORE_MIXED`: 2 <= s <= 6
- `NEAR_CEILING`: 7 <= s <= 8

These thresholds are frozen before observing any formal training-screen model
outcome.

Do not redefine the bands after seeing the distribution.

---

## 7. Frozen downstream train-pool selection rule

Primary train pool:

> include every `CORE_MIXED` task (2..6/8).

Hard reserve is not used when at least 16 CORE_MIXED tasks exist.

If CORE_MIXED count < 16:

1. append `HARD_RESERVE` tasks (1/8) in ascending frozen manifest rank;
2. stop when train-pool size reaches 16.

If CORE_MIXED + HARD_RESERVE still < 16, STOP:

`FORMAL_TRAIN_POOL_INSUFFICIENT`

Never use:

- FLOOR 0/8 tasks;
- NEAR_CEILING 7..8/8 tasks

to satisfy the minimum.

There is no upper cap on CORE_MIXED count in this screening protocol. If more
than 16 tasks are CORE_MIXED, retain all of them as the frozen candidate train
pool. Later training budgets must sample/control methods identically from this
same frozen pool.

No method-specific task selection is allowed.

---

## 8. Why 1/8 is reserve rather than core

The project hypothesis concerns long-horizon sparse-reward credit assignment.

A 1/8 task has evidence that the base policy can solve it, but its reward signal
is substantially sparser than the 2..6/8 mixed region.

Therefore:

- 2..6/8 is the main learnable mixed-signal region;
- 1/8 is preserved as a hard reserve only if needed for minimum task diversity;
- 0/8 is excluded because base solvability is not demonstrated;
- 7..8/8 is excluded because the task provides little learning headroom.

This rule is fixed before formal screening.

---

## 9. Required screening evidence

For every canonical trajectory record:

- task_id
- manifest rank / ordered_index
- slot
- effective_seed
- H8
- exact model identity/hash
- generation-config hash
- runtime/relay/bundle hashes
- task/source/SIF/verifier hashes
- raw assistant-output journal hash
- reward
- turn count
- termination reason
- parser class per turn
- parser-invalid count
- command-timeout count
- context-limit indicator
- generated-token totals
- lifecycle/infrastructure status
- retry provenance if any

For every task, emit:

- successes /8
- category
- inclusion/exclusion under frozen train-pool rule

---

## 10. Screening completion checks

Required:

- exactly 768 canonical model trajectories;
- exactly 8 valid outcomes per frozen training-screen task;
- no blind model calls;
- no task identity replacements;
- no reward-based resampling;
- optimizer updates = 0;
- critic calls = 0;
- teacher forwards = 0;
- privileged guideline uses = 0;
- formal evaluation trajectories = 0.

If these pass, freeze:

1. complete task difficulty table;
2. CORE_MIXED manifest;
3. HARD_RESERVE manifest;
4. final selected train-pool manifest according to Section 7.

Then status:

`FORMAL_H8_DIFFICULTY_SCREEN_COMPLETE`

and STOP.

---

## 11. Forbidden

- changing H8 after screening starts;
- H16 formal screening;
- blind primary/alternate model calls;
- changing difficulty bands;
- selecting tasks separately for GRPO/Hindsight/Hierarchical;
- optimizer/training;
- critic;
- teacher;
- privileged guideline use;
- formal evaluation;
- reward-based reruns;
- task replacement after model exposure;
- cleanup/deletion of existing evidence.

---

## 12. Deliverables

Create/commit/push:

1. `docs/108_FORMAL_V23_H8_DIFFICULTY_SCREEN_RESULT.md`
2. `docs/evidence/formal_v23/h8_training_screen/rollouts.jsonl`
3. `docs/evidence/formal_v23/h8_training_screen/task_difficulty.json`
4. `docs/evidence/formal_v23/h8_training_screen/summary.json`
5. `docs/evidence/formal_v23/h8_training_screen/core_mixed_manifest.json`
6. `docs/evidence/formal_v23/h8_training_screen/hard_reserve_manifest.json`
7. `docs/evidence/formal_v23/h8_training_screen/final_train_pool_manifest.json`
8. model/config/runtime identity evidence
9. infra-retry ledger, even if empty

Then STOP for Supervisor review.

Do not start training automatically.
