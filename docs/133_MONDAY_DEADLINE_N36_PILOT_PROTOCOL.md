# Formal v2.3 — Monday Deadline Pilot on Current 36 CORE_MIXED Tasks

Date: 2026-09-26

Status: TIME-BOXED PILOT, NOT THE FINAL CONFIRMATORY EXPERIMENT

## 0. Why this branch exists

The external reporting deadline is now the binding constraint.

After Batch-2:

- cumulative CORE_MIXED = 36;
- quantity gate >=32 passes;
- native-family diversity gate remains 4/6 and therefore the original
  confirmatory Protocol-109 screen is NOT complete;
- no Batch-3 target-model outcome has been observed.

Rather than spend the weekend on additional screening and risk having no
training result by Monday, freeze a separate deadline pilot now.

This decision is driven by wall-clock/reporting constraints, not by relative
method performance. No trained-method outcome exists yet.

The original Protocol-123 confirmatory experiment remains valid and may resume
after the deadline. Pilot outcomes MUST NOT be used to change its methods,
coefficients, blind set, formal training seeds, or scientific hypotheses.

---

## 1. Relationship to the formal experiment

This pilot is explicitly NOT:

- evidence that Protocol-109 diversity passed;
- the final 3-seed formal result;
- the primary blind result;
- a replacement for the later diversity-complete confirmatory experiment.

It IS:

- a controlled, same-task/same-budget mechanism pilot;
- intended to provide real training behavior and preliminary comparative
  evidence for the Monday report;
- isolated from the frozen blind set.

All Monday-facing plots/tables must label the result:

`PRELIMINARY SINGLE-SEED DEADLINE PILOT`

unless more complete paired seeds finish under the rules below.

---

## 2. Freeze the input pool now

Before any optimizer update:

1. seal Batch-2 from authoritative canonical/event ledgers;
2. reproduce cumulative CORE_MIXED = 36;
3. construct one immutable pilot train manifest containing ALL 36 current
   CORE_MIXED tasks from Batch-0/1/2.

Pilot train size:

`N = 36`

Do not perform Batch-3 screening before this pilot.

If a Batch-3 model-free qualification process has already started by the time
the executor reads this task:

- do not start any Batch-3 Qwen call;
- preserve its evidence;
- stop/defer at the next safe model-free checkpoint;
- do not use Batch-3 qualification outcomes to alter the N=36 pilot manifest.

The pilot manifest is determined solely from the already-complete
Batch-0/1/2 canonical screening results.

---

## 3. Pilot train-pool validity

All 36 tasks must:

- be CORE_MIXED under the unchanged 2..6/8 rule;
- have frozen family labels from the pre-Qwen manifests;
- be outside DEV;
- be outside blind primary and blind alternate;
- have immutable task/source/SIF identities.

Record the current diversity limitation exactly:

- Protocol-109 six-native-family gate has not passed;
- known native families with >=3 current CORE_MIXED tasks are Data,
  Archive, Scripting, Database;
- SYSTEM_TOOLING_OTHER does not count toward that gate.

Do not hide this limitation in the Monday report.

---

## 4. Methods

Pilot conditions remain exactly:

1. BASE
2. GRPO
3. PURE_RLSD
4. HINDSIGHT
5. HINDSIGHT_RLSD

Method semantics and coefficients are unchanged from Protocol 123.

No pilot-specific coefficient tuning.

---

## 5. Mandatory method/runtime gate before pilot training

Run the existing DEV engineering benchmark/mechanism gate first.

Freeze 4 exposed DEV tasks to maximize available frozen family coverage.

For each trainable arm:

- exact Qwen3-8B initialization;
- H8;
- 4 DEV tasks;
- 4 rollouts/task;
- exactly 1 optimizer update;
- same intended optimizer/runtime settings as the pilot;
- throw away benchmark-updated weights after validation.

BASE gets inference-only timing.

Require:

### GRPO
- no Hindsight critic;
- no RLSD teacher transform.

### PURE_RLSD
- no Hindsight redistribution;
- teacher target IDs equal student response IDs;
- nontrivial action-token reweighting;
- observations/non-action tokens zero actor credit.

### HINDSIGHT
- Hindsight turn redistribution occurs;
- no RLSD token transform.

### HINDSIGHT_RLSD
- Hindsight turn variation occurs;
- RLSD token variation occurs;
- sign source = A_turn;
- observations remain zero credit.

If any arm is not scientifically distinct:

`MONDAY_PILOT_METHOD_GATE_BLOCKED`

STOP before pilot optimizer update #1.

Record benchmark wall time, GPU memory, disk growth, export time.

---

## 6. Primary Monday pilot seed

Freeze the pilot training seed:

`17`

This is one of the already-frozen formal seeds and is shared across all four
trainable methods.

All four methods must use identical wherever applicable:

- base initialization;
- pilot N=36 task manifest;
- task order;
- rollout seeds/random schedule;
- generation settings;
- optimizer settings;
- update count;
- checkpoint/export policy.

No method-specific budget changes.

---

## 7. Pilot training schedule

N=36 is divisible by 4.

Use:

- tasks/update = 4
- rollouts/task/update = 4
- trajectories/update = 16
- updates/run = 9

Thus each of the 36 tasks appears exactly ONCE per pilot run.

Per trainable method:

`9 * 16 = 144 trajectories`

Across four trainable methods:

`576 trajectories`

This is intentionally smaller than the later formal 3-pass schedule.

Run order for seed17:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

Do not reorder based on interim reward.

Use a deterministic type-balanced round-robin ordering over the frozen 36-task
manifest, with global screen rank as deterministic tie-break.

---

## 8. Storage and export

For each pilot run:

- keep current resumable checkpoint only;
- keep compact metrics/provenance;
- export one final semantic checkpoint;
- run loadability validation;
- reclaim only superseded scratch after validated export.

Do not touch protected historical/fourway artifacts.

Before every run require:

- free space above existing 1.1 TB guard;
- enough projected space for the run plus >=25% safety margin.

---

## 9. Pilot evaluation for Monday

Do NOT touch the frozen blind primary/alternate tasks.

From the exposed DEV10:

- 4 tasks are used by the method/timing benchmark;
- freeze the remaining 6 DEV tasks as `MONDAY_PILOT_DEV_EVAL`.

Freeze pilot-eval seeds before evaluation:

`[311, 313]`

For each final checkpoint plus BASE:

- 6 DEV-eval tasks
- 2 eval seeds/task
- 12 trajectories/checkpoint
- H8
- same parser/verifier semantics
- optimizer updates = 0

Evaluate:

- BASE
- GRPO seed17 final
- PURE_RLSD seed17 final
- HINDSIGHT seed17 final
- HINDSIGHT_RLSD seed17 final

Total:

`5 * 12 = 60 pilot-eval trajectories`

This is an exposed DEV evaluation, not blind generalization evidence.

---

## 10. Monday deliverables

Generate at minimum:

1. frozen 36-task pilot manifest + family counts;
2. method-gate evidence;
3. per-method training curve over 9 updates;
4. final training success/reward summary;
5. mechanism diagnostics:
   - Hindsight turn variation;
   - RLSD token variation;
   - action-mask integrity;
6. final export/loadability result;
7. 6-task DEV pilot evaluation for BASE + 4 methods;
8. wall-clock time per method;
9. peak GPU/disk;
10. one concise comparison figure/table.

Report language must say:

- single training seed unless additional complete paired seeds are finished;
- exposed DEV evaluation, not blind;
- current train pool has 36 CORE_MIXED but only 4/6 native-family diversity
  gate;
- results are preliminary mechanism evidence.

Do not claim statistical significance.

---

## 11. Optional additional pilot seeds

Only AFTER the entire seed17 quartet plus pilot evaluation is complete:

use the measured wall time to decide whether a complete additional paired
quartet can finish before the reporting deadline.

If yes, run seed41 in the same four-method order and same 9-update schedule.

Only start seed41 if there is enough projected wall-clock budget to complete
ALL FOUR methods for seed41.

Likewise seed73 only after seed41 is complete and only if the full quartet can
finish.

This decision may use wall-clock/resource measurements only, NEVER interim
method performance.

Never report a partially completed seed as a paired comparison.

---

## 12. No blind and no Terminal-Bench in the deadline pilot

Forbidden before the formal confirmatory experiment:

- blind primary evaluation;
- blind alternate evaluation;
- Terminal-Bench as a method-selection signal;
- checkpoint selection by DEV result;
- hyperparameter changes from pilot reward.

The pilot must not consume the formal blind budget.

---

## 13. After Monday

After the reporting deadline, resume the original confirmatory path from the
frozen point:

Batch-3 deterministic expansion -> Protocol-109 diversity completion -> formal
balanced N selection -> DEV timing -> 3 seeds x 4 methods -> frozen blind eval.

Formal runs must reinitialize from the exact base Qwen3-8B, not continue from
pilot checkpoints.

Pilot outcomes cannot change:

- method definitions;
- coefficients;
- formal seeds [17,41,73];
- blind tasks/seeds;
- formal evaluation endpoint.

---

## 14. Immediate execution authority

The executor should proceed without further Supervisor round-trip through:

1. Batch-2 seal;
2. freeze N=36 pilot manifest;
3. freeze DEV4 benchmark + DEV6 pilot-eval split;
4. run method/runtime gate;
5. run seed17 four-method pilot;
6. validate exports;
7. run 60-trajectory DEV pilot evaluation;
8. generate Monday result pack.

STOP only for:

- method implementation invalid/non-distinct;
- task/hash/blind contamination;
- storage safety failure;
- repeated unresolved infrastructure failure.

Do NOT spend the weekend on Batch-3 before the seed17 Monday pilot is complete.
