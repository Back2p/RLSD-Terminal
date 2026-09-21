# Formal v2.2 — DEV-Only Horizon 4 vs 8 Scaffold Calibration

Date: 2026-09-21

## Supervisor decision

Parent repair result:

- commit: `e0d67d24a43fc3ea01de5da78ba77996a1038c68`
- status: `POSITIVE_CONTROL_RUNTIME_REPAIRED_8_OF_8_PASS`
- repaired screening/verifier runtime: project-owned dependency relay propagated into the SkyRL/TermiGen path
- model-free reference positive control: 8/8 reward=1
- previous 144 Formal-v2.2 screening outcomes remain `INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`
- remaining 624 old screening keys remain unauthorized

The reward path is now considered repaired for the purpose of the next
diagnostic.

The next unresolved scaffold question is the interaction horizon.

The failed screen audit observed:

- 131/144 = 90.97% trajectories reached horizon 4;
- among horizon-hit trajectories, 104/131 = 79.39% ended while still issuing a valid command;
- only 104/144 = 72.22% full rollouts were parser-valid, below the frozen 80% mechanical gate;
- historical Task-10 Endless difficulty screening used `max_turns=8`.

Therefore the next step is a **DEV-only paired horizon calibration**. This is
not a formal screen and must not touch the frozen blind tasks.

---

## 1. Research question

Holding task identity, model, prompt/action contract, generation budget,
sampling, runtime, verifier, and seeds fixed:

> Does increasing Terminal interaction horizon from 4 to 8 materially improve
> task completion / mixed-reward observability without introducing a new
> action-format or context-path pathology?

This experiment is diagnostic only. It does not test Hindsight, RLSD, or
Hierarchical Credit.

---

## 2. DEV task set — historical and permanently excluded

Use exactly these six already-exposed historical Task-10 Endless candidates:

1. `task_000000_4b6539fe`
2. `task_000000_283f8836`
3. `task_000000_06845958`
4. `task_000000_56187cec`
5. `task_000000_02c27199`
6. `task_000000_511e8746`

Historical context only:

- prior Task-10 totals under its historical `max_turns=8` screen were
  respectively 2/8, 1/8, 3/8, 5/8, 2/8, and 7/8;
- those old numbers are NOT pooled with this diagnostic;
- all six identities are permanently excluded from fresh formal use.

Source task artifacts should be reconciled against the historical Task-10
manifest under:

`/mnt/data/ywj/rlsd_terminal_runtime10/tasks`

Before any model call, verify task/source/SIF/test/reference hashes where
available and record them in the DEV manifest.

No Formal-v2.2 blind-primary, blind-alternate, or current training-screen task
may be used.

---

## 3. Frozen model/runtime contract

Use the repaired Formal-v2.2 screening runtime from commit
`e0d67d24a43fc3ea01de5da78ba77996a1038c68`.

Freeze all settings to the current Formal-v2.2 screen except the horizon:

- model: Qwen3-8B;
- thinking: ON;
- per-turn max generation: 4096;
- max input length: 36608;
- model context length: 40960;
- temperature: 0.7;
- top_p: 0.95;
- min_p: 0;
- top_k: -1;
- stop strings: `</command>`, `</action>`;
- exact same system/task/action formatting;
- exact same parser;
- exact same repaired dependency relay / HOME / PATH / writable apt cache;
- exact same verifier code path;
- no early task stopping other than normal environment `done`;
- no reward-conditioned resampling.

Conditions:

- H4: `max_turns=4`
- H8: `max_turns=8`

No other setting may differ.

---

## 4. Paired rollout schedule

Use exactly 8 rollout slots per task per condition.

Total:

- 6 tasks × 8 slots × 2 horizons = 96 model trajectories.

Use paired effective seeds:

`61000 + (task_index - 1) * 8 + (slot - 1)`

where `task_index` is 1..6 in the frozen order above and `slot` is 1..8.

Thus both H4 and H8 for a given task/slot use the same effective seed.

Do not reuse Formal-v2.2 screening seeds 42000..42767.

Record canonical DEV keys as:

`(task_id, slot, horizon)`

and seal raw assistant output metadata before environment execution using the
same integrity principle as the formal runner.

---

## 5. Pre-model positive-control gate

Before Qwen starts, run model-free positive controls for all six DEV tasks
through the repaired runtime:

1. pristine verifier runnable and reward=0;
2. official reference solution return code=0;
3. final verifier reward=1;
4. reset/teardown pass.

Required: 6/6.

If <6/6, STOP with:

`DEV_HORIZON_DIAGNOSTIC_POSITIVE_CONTROL_FAILED`

No model calls are authorized after a failed positive-control gate.

---

## 6. Required per-trajectory evidence

For every H4/H8 trajectory record:

- task_id;
- slot;
- effective seed;
- horizon;
- model/runtime/config hashes;
- raw-output journal hash;
- turn count;
- per-turn parser class;
- command return code;
- generated-token count;
- finish reason / structured stop cause;
- command timeout flag;
- context/input token length if available;
- input truncation flag if available;
- termination reason;
- final verifier reward.

Do not omit zero-reward trajectories.

Do not retry a sealed model output because of reward.

Only the previously frozen exact infra-recovery rules may be used for a known
runtime failure class; no new adaptive recovery policy is authorized here.

---

## 7. Primary analysis

Report H4 and H8 separately and paired.

### Reward / difficulty

For each task and horizon:

- successes / 8;
- class:
  - floor: 0/8
  - mixed: 1..6/8
  - near-ceiling: 7..8/8.

Aggregate:

- total successes / 48;
- number of mixed tasks;
- paired rollout transitions:
  - H4=0 -> H8=1
  - H4=1 -> H8=0
  - both 0
  - both 1.

Do not combine these results numerically with the historical Task-10 totals.

### Horizon pressure

For each condition:

- turn-count distribution;
- horizon-hit fraction;
- done-before-horizon fraction;
- among horizon-hit trajectories:
  - final action valid command;
  - valid done;
  - parser invalid.

### Action-format health

Use the same frozen mechanical thresholds:

- fully parser-valid rollout fraction >= 80%;
- parser-invalid turn fraction <= 20%;
- near-cap turn fraction <= 20%;
- command-timeout turn fraction <= 5%;
- unexplained lifecycle failures = 0.

Also report:

- valid command turn fraction;
- valid done turn fraction;
- generated-token distribution;
- context/input truncation fraction when measurable.

---

## 8. Pairwise prefix diagnostic

Because H4 and H8 use paired seeds and identical settings up to the horizon,
compare the first four turns of paired trajectories where both sides reach the
same turn.

Report:

- exact assistant-output prefix match rate;
- exact parsed-action prefix match rate;
- exact observation-hash prefix match rate.

This is diagnostic, not a hard scientific validity gate, because batched model
serving can introduce nondeterminism. Any large divergence should nevertheless
be documented before interpreting paired success transitions causally.

---

## 9. Interpretation statuses

After all 96 trajectories, emit exactly one status.

### `DEV_HORIZON8_CLEAR_SUPPORT`

Use only if all are true:

1. 6/6 positive controls pass;
2. H8 passes all frozen action-format mechanical gates;
3. H8 total success exceeds H4 by at least 4/48 trajectories;
4. H8 horizon-hit fraction is at least 20 percentage points lower than H4,
   OR H8 converts at least two additional tasks into the 1..6/8 mixed band.

### `DEV_HORIZON8_DIRECTIONAL_SUPPORT`

Use if:

- positive control passes;
- no H8 mechanical gate is catastrophically broken;
- H8 shows better completion/mixed-reward behavior than H4, but does not meet
  the clear-support threshold.

### `DEV_HORIZON8_NOT_SUPPORTED`

Use if:

- positive control passes;
- H8 does not improve reward/mixed-reward observability and does not materially
  relieve horizon pressure.

### `DEV_SCAFFOLD_STILL_UNHEALTHY`

Use if:

- positive control passes, but H8 itself fails core action-format/runtime health
  badly enough that a horizon choice cannot be trusted.

### `DEV_HORIZON_DIAGNOSTIC_INFRA_BLOCKED`

Use for an infrastructure failure that prevents the frozen comparison.

These labels are diagnostic only. Even a CLEAR_SUPPORT result does NOT
authorize a formal screen restart automatically.

---

## 10. Formal-v2.2 contamination boundary

The old 144 screen rows remain:

`INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`

Do not:

- resume them;
- overwrite them;
- mix them into this DEV diagnostic;
- use their task outcomes to choose DEV tasks;
- touch the remaining 624 old keys.

Do not make any decision in this task about whether the future Formal-v2.2
restart will:

- reuse untouched training-screen identities;
- replace the 18 exposed identities;
- refreeze all 96 training-screen tasks;
- preserve or rebuild the blind split.

That is a later Supervisor decision after this DEV calibration.

---

## 11. Scientific counters

During this DEV diagnostic:

- Qwen model trajectories: exactly 96 if the positive-control gate passes;
- optimizer updates: 0;
- RL training trajectories: 0;
- critic calls: 0;
- teacher forwards: 0;
- privileged guideline uses: 0;
- Formal-v2.2 blind model calls: 0;
- formal evaluation trajectories: 0.

This is DEV model calibration, not training/evaluation.

---

## 12. Deliverables

Create and commit/push:

- `docs/95_FORMAL_V22_HORIZON_4_VS_8_DEV_RESULT.md`
- `docs/evidence/formal_v22/endless_v22_horizon_4_vs_8_dev.json`

Add deterministic analysis/helper code only if required.

The result report must include:

- positive-control result;
- exact frozen config/hashes;
- task-level H4/H8 table;
- aggregate reward table;
- horizon-pressure table;
- action-format table;
- paired transition table;
- prefix diagnostic;
- final diagnostic status;
- explicit statement that no formal restart is authorized.

Then STOP and wait for Supervisor review.
