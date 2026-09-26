# Weekend Execution Priority — Controlled Training, Then Terminal-Bench Mini

Date: 2026-09-26

Status: USER-PRIORITIZED WEEKEND EXECUTION PLAN

## 0. This weekend's actual objective

The purpose of this week is not merely to produce another mechanism pilot.

The objective is to establish a controlled comparison on one frozen task pool:

- same train set;
- same initialization;
- same rollout budget;
- same optimizer budget;
- same evaluation set;
- only the credit-assignment method changes.

The four trainable methods remain:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

BASE remains the untrained reference.

After the controlled training comparison, run a small external
Terminal-Bench sanity test if time remains.

A later research phase may upgrade both:

- the RLSD privileged teacher;
- the Hindsight scoring model;

to larger same-vocabulary models for OPD / stronger-teacher experiments.

That later phase must not begin until the current controlled baseline is
established.

---

## 1. Immediate priority: clear the method gate

The current SP2/SP4 recovery remains the only immediate blocker.

Do not spend GPU time on:

- Batch-3;
- new task screening;
- OPD;
- larger teacher models;
- Terminal-Bench before at least one complete four-method training quartet.

Finish the DEV4 method gate first.

Once all four method-gate arms pass, immediately enter controlled training.

---

## 2. Frozen training comparison

Use exactly the current frozen N=36 CORE_MIXED train set.

All trainable methods must share:

- exact Qwen3-8B initialization;
- identical train36 manifest;
- identical task order;
- identical rollout seed derivation;
- H8 environment;
- identical generation settings;
- identical optimizer settings;
- identical updates/trajectories;
- identical recovered SP/TP/offload runtime profile.

Do not let one method receive a different memory/runtime profile.

The current weekend schedule remains:

- 4 tasks/update;
- 4 rollouts/task;
- 16 trajectories/update;
- 9 updates/run;
- 144 training trajectories/method/run;
- every train36 task appears exactly once/run.

This is the fixed weekend training budget.

---

## 3. Paired training-seed execution priority

Formal paired seed order remains:

`17 -> 41 -> 73`

For each seed, the quartet order is frozen:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

### Priority A — seed17 quartet

Complete all four seed17 runs before doing any method comparison.

A partial quartet must not be presented as a controlled comparison.

After seed17:

- validate all four final exports;
- run the frozen DEV6 comparison for BASE + the four seed17 checkpoints;
- produce the first complete same-train/same-test method comparison.

This is the minimum weekend result that can support the Monday report.

### Priority B — seed41 and seed73

After seed17 completes, use measured wall-clock only to project the remaining
weekend runtime.

Run seed41 as a complete four-method quartet if feasible.

Then run seed73 as a complete four-method quartet if feasible.

Never decide to continue/stop based on which method is currently better.

Never report a partially completed extra seed as a paired comparison.

The scientific target remains all three paired seeds; the deadline fallback is
one or two complete paired quartets, explicitly labeled as such.

---

## 4. Internal evaluation

For every completed seed quartet, use the same frozen DEV6 evaluation task set
and evaluation seeds.

BASE is evaluated once under the same DEV6 protocol.

Do not choose checkpoints using DEV6 outcomes.

Primary weekend comparison table must contain, for every completed seed:

- method;
- train trajectories;
- completed optimizer updates;
- train wall time;
- final DEV6 success;
- teacher forward count;
- Hindsight critic call count;
- mechanism diagnostics.

If multiple seeds complete, report paired seed-level deltas rather than only
pooled success.

---

## 5. Terminal-Bench mini external sanity check

Terminal-Bench is now ALLOWED after at least:

- method gate PASS;
- complete seed17 quartet;
- validated seed17 exports.

It remains an external sanity check, not a method-selection or tuning set.

Before the first Terminal-Bench trained-checkpoint call:

1. verify the current official stable Terminal-Bench release;
2. freeze repository/version/commit identity;
3. deterministically freeze a small cross-domain subset;
4. reference-validate the selected tasks;
5. freeze exact agent/runtime/generation settings;
6. commit/push the mini-eval manifest.

Preferred mini size:

`10 tasks`

If the exact runtime estimate shows 10 tasks cannot finish before the Monday
deadline, a smaller deterministic subset may be frozen only BEFORE the first
Terminal-Bench model outcome, with the time-budget reason recorded.

Minimum useful subset:

`5 tasks`

Evaluate at minimum:

- BASE
- GRPO seed17
- PURE_RLSD seed17
- HINDSIGHT seed17
- HINDSIGHT_RLSD seed17

If additional complete training seeds exist and time permits, evaluate those
final checkpoints on the same frozen Terminal-Bench subset.

Do not change the Terminal-Bench subset after seeing any checkpoint outcome.

Do not tune on Terminal-Bench.

Do not claim leaderboard comparability from this mini subset.

---

## 6. Weekend scheduling rule

Once seed17 is complete, estimate:

- remaining complete seed quartet runtime;
- Terminal-Bench mini runtime;
- export/evaluation/report-pack overhead.

Priority ordering is:

1. seed17 complete quartet + DEV6;
2. additional COMPLETE paired seed quartets;
3. Terminal-Bench mini before the deadline;
4. presentation/report formatting.

If finishing another entire seed quartet would consume the remaining window
such that no external Terminal-Bench sanity check can reasonably be completed,
preserve the already-complete controlled comparison and reserve the remaining
window for the frozen Terminal-Bench mini.

This choice may depend only on measured wall-clock/resource estimates, never
method performance.

---

## 7. Monday deliverable target

The desired Monday result stack is:

### Best case
- 3 paired training seeds x 4 methods;
- same train36 / same DEV6;
- BASE reference;
- paired method deltas;
- Terminal-Bench mini external results.

### Acceptable deadline case
- 1–2 complete paired seed quartets;
- same train36 / same DEV6;
- BASE reference;
- explicit limited-seed caveat;
- Terminal-Bench mini external results.

### Not acceptable
- partial method quartet presented as a method comparison;
- changing train/test tasks between methods;
- reducing Qwen3-8B to another model;
- method-specific training budgets;
- choosing Terminal-Bench tasks after seeing model outcomes.

---

## 8. Next research phase after the weekend baseline

Only after the controlled baseline is established:

### Stronger RLSD teacher
Replace the current same-size/self teacher with a larger model from the same
tokenizer/vocabulary family so the exact sampled student token IDs remain
directly scoreable.

### Stronger Hindsight scorer
Replace the current scorer with a larger same-family model under the same
frozen turn-credit JSON contract.

### OPD
Study whether stronger privileged models improve:

- token-level distillation;
- turn-level credit;
- hierarchical turn+token credit.

The comparison must retain the current baseline to separate gains from:

- the credit method itself;
- stronger privileged teacher/scorer capacity.

This is the next phase, not a weekend prerequisite.
