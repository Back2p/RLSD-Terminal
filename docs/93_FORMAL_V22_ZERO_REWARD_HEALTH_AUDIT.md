# Formal v2.2 — Interim Zero-Reward Screening Health Audit

Date: 2026-09-21

## Supervisor decision

The frozen Formal v2.2 Endless difficulty screen has produced at least 128
finalized canonical trajectories with zero positive reward observed so far.

This pattern is sufficiently abnormal relative to historical Endless evidence
to justify a **diagnostic pause**.

This document authorizes a health/integrity audit only.

> PAUSE screening at the next safe canonical-key boundary.
> Do NOT start another Qwen request after the pause point.
> Do NOT discard, overwrite, resample, or reinterpret any already sealed
> canonical trajectory.

This is not a reward-conditioned task replacement decision. It is a pipeline /
scaffold validity check.

No optimizer update, critic call, teacher forward, privileged-guideline use, or
blind evaluation is authorized.

---

## 1. Safe pause procedure

When this task is received:

1. If no canonical key is in progress, stop immediately.
2. If a model request has started but model output is not yet sealed:
   - allow that exact request to finish or fail under the existing integrity
     rules;
   - do not start a replacement key.
3. If model output is already sealed:
   - finish the exact same trajectory/environment/verifier finalization if
     possible;
   - do not regenerate.
4. After the current canonical key reaches a terminal evidence state, stop
   Qwen/vLLM screening execution cleanly.
5. Record the exact pause ledger position:
   - finalized canonical outcomes N;
   - current/last screen rank;
   - current/last slot;
   - requests started;
   - aborted pre-output requests;
   - verifier-only recoveries.

The audit population is **all canonical outcomes finalized at this safe pause
point**, not only the first 128 if additional keys completed before the pause.

---

## 2. Preserve the frozen experiment

The following remain immutable:

- Boundary A manifest;
- 96-task training-screen population;
- task order;
- seeds;
- parser;
- prompts/chat template;
- stop strings;
- sampling;
- all existing raw outputs;
- all existing rewards;
- all existing environment journals.

Do not:

- retry zero-reward trajectories;
- replace tasks;
- change horizon;
- change Thinking mode;
- change G;
- inspect blind task difficulty;
- use reference solutions inside a student/Qwen context.

---

## 3. Audit A — canonical-key and identity integrity

Mechanically verify across the paused ledger:

- every finalized canonical key is unique;
- task ID / screen rank / slot / seed matches the frozen execution manifest;
- seed formula is unchanged;
- model/tokenizer/chat-template/config hashes match the authorized screen;
- no blind-primary or blind-alternate model calls occurred;
- no post-seal model resampling occurred;
- any pre-output retry is explicitly classified and preserves identical
  canonical key + seed + config;
- all raw model outputs were sealed before environment execution.

Any violation is:

`SCREENING_HEALTH_FAIL_INTEGRITY_RESTART_REQUIRED`

and the audit must STOP.

---

## 4. Audit B — action-format / generation health

Compute over the paused trajectories:

- rollout count;
- total assistant turns;
- fully parser-valid rollout fraction;
- parser-invalid turn fraction;
- valid_command turn count/fraction;
- valid_done turn count/fraction;
- near-cap turn fraction;
- finish_reason distribution;
- think-open / think-closed counts if available;
- generated-token count distribution;
- command-timeout fraction;
- unexplained lifecycle-failure count.

Compare explicitly against the already frozen Stage 0A.1 mechanical gate:

- fully parser-valid rollout fraction >= 0.80;
- parser-invalid turn fraction <= 0.20;
- near-cap turn fraction <= 0.20;
- command-timeout fraction <= 0.05;
- unexplained lifecycle failures = 0.

Do not change these thresholds post hoc.

If the current screen fails one or more mechanical gates, classify:

`SCREENING_HEALTH_FAIL_ACTION_FORMAT_RESTART_REQUIRED`

Do not resume the 768-key screen.

---

## 5. Audit C — horizon-pressure diagnostic

Compute:

- trajectories ending after 1 / 2 / 3 / 4 turns;
- fraction reaching the frozen horizon of 4 turns;
- among horizon-hit trajectories:
  - fraction whose final parsed action is `command`;
  - fraction whose final parsed action is `done`;
  - fraction parser-invalid;
- fraction of all trajectories that emit `done` before horizon;
- reward by trajectory length;
- distribution of command count per trajectory.

For every completed screen rank at the pause point, produce one deterministic
representative trajectory summary using slot 1 only:

- task ID;
- turn count;
- parsed action types;
- command return codes;
- whether horizon was hit;
- final action type;
- verifier runnable/result.

Do not expose reference solution text in this table.

The goal is to distinguish:

1. model gives malformed/non-actions;
2. model acts normally but fails the task;
3. model appears still actively working when horizon=4 truncates interaction.

This section is diagnostic. It does not authorize changing horizon.

---

## 6. Audit D — environment-state and reward plumbing

For every paused canonical trajectory verify from retained journals:

- environment reset occurred;
- student commands were actually executed;
- command return codes/observations were recorded;
- final verifier ran on the post-student episode state;
- reward=0 came from the verifier result, not from an exception/default/fallback;
- verifier timeout/dependency incidents, if any, are separately classified;
- no reward value was coerced to zero because of parser or runner exception
  unless that behavior is exactly the frozen contract and explicitly recorded.

Any evidence that student state changes are not visible to the final verifier,
or that verifier exceptions are silently converted into reward=0, is:

`SCREENING_HEALTH_FAIL_REWARD_PATH_RESTART_REQUIRED`

---

## 7. Audit E — model-free positive control on the SAME screening runtime

Run a strictly model-free positive control on the first **4 training-screen
tasks by frozen screen rank**.

For each task, in a separate fresh diagnostic episode:

1. use the same SIF/runtime/verifier adapter used by the screen;
2. confirm pristine verifier is runnable and reward=0;
3. execute the frozen official reference solution;
4. invoke the same final-verifier code path used by screening;
5. require final reward=1;
6. teardown/reset cleanly.

Rules:

- Qwen/model calls = 0;
- do not alter any canonical screening ledger;
- do not copy reference solution text into any student prompt/artifact;
- do not modify task/verifier/reference solution;
- preserve task/SIF/source hashes;
- record only hashes, status, return codes, and reward in the compact evidence.

Gate:

- 4/4 must return final reward=1 through the screening verifier path.

Any failure is:

`SCREENING_HEALTH_FAIL_POSITIVE_CONTROL_RESTART_REQUIRED`

and screening must not resume.

---

## 8. Audit F — historical scaffold-difference audit

Compare current Formal v2.2 screening configuration with retained historical
Endless evidence used for Task 10 / Task 14 / Task 16.

At minimum record, where evidence exists:

- model identity;
- Endless dataset revision;
- task-source/selection method;
- max turns / horizon;
- generation budget;
- thinking mode;
- parser/action contract;
- stop strings;
- task screening/selection policy.

Explicitly verify the known historical fact:

- historical Task-10 Endless difficulty screen used `max_turns=8`;
- current Formal v2.2 screen uses `horizon=4`.

Do not silently infer unknown historical settings. Mark unavailable fields
`NOT_VERIFIED`.

Also summarize historical mixed-reward evidence without reusing those tasks:

- Task-10 24-task calibration distribution;
- Task-14 four mixed training tasks;
- Task-16 pretraining floor-heavy gate and later mixed-task recovery.

The purpose is to determine whether current zero reward could plausibly be a
scaffold/difficulty-distribution shift rather than an algorithm result.

---

## 9. Audit G — qualitative sanity sample

Read-only inspect exactly 16 sealed trajectories:

- slot 1 from screen ranks 1..16, if all are finalized at pause;
- otherwise the first 16 completed ranks with slot 1 finalized.

For each, summarize in one or two sentences:

- whether the model's commands are task-relevant;
- whether it makes observable progress;
- whether it is still actively debugging/acting at the final turn;
- whether failure looks like:
  - malformed action;
  - obvious misunderstanding;
  - insufficient-turn truncation;
  - plausible task attempt but unsolved;
  - verifier/runtime anomaly.

Do not use this qualitative review to select or replace tasks.

---

## 10. Decision categories

After all audits, emit exactly one status.

### A. `SCREENING_PIPELINE_HEALTHY_REWARD_STARVED`

Use only if:

- integrity PASS;
- Stage0A.1 mechanical action-format gates PASS;
- reward-path audit PASS;
- 4/4 positive controls PASS;
- no evidence of systematic state/verifier malfunction.

This means the observed zeros are credible outcomes. Screening still remains
PAUSED pending Supervisor decision.

### B. `SCREENING_SCAFFOLD_MISMATCH_REVIEW_REQUIRED`

Use if pipeline integrity/plumbing pass, but evidence shows a material scaffold
mismatch likely to suppress success, especially strong horizon pressure under
the current 4-turn cap relative to the historical 8-turn Endless calibration.

Do not resume. Supervisor will decide whether to terminate this screen and run
a dedicated 4-vs-8-turn DEV diagnostic before restarting Formal v2.2.

### C. `SCREENING_HEALTH_FAIL_*_RESTART_REQUIRED`

Use for any integrity, action-format, reward-path, or positive-control failure.

Do not resume the screen.

---

## 11. Deliverables

Create:

- `docs/93_FORMAL_V22_ZERO_REWARD_HEALTH_AUDIT_RESULT.md`
- `docs/evidence/formal_v22/endless_v22_interim_health_audit.json`

If a helper analyzer is needed, add it under `scripts/` with deterministic
inputs and no model calls.

The result report must include:

1. exact safe-pause position;
2. reward count and distribution observed at pause;
3. audits A-G;
4. Stage0A.1 gate comparison;
5. 4-task positive-control result;
6. horizon-pressure statistics;
7. historical scaffold-difference table;
8. qualitative 16-trajectory classification;
9. one final decision category;
10. all scientific counters.

Required counters:

- optimizer_updates = 0
- RL_training_trajectories = 0
- critic_calls = 0
- teacher_forwards = 0
- privileged_guideline_uses = 0
- blind_primary_model_calls = 0
- blind_alternate_model_calls = 0
- formal_evaluation_trajectories = 0

---

## 12. Mandatory STOP

After committing/pushing the audit artifacts:

STOP.

Do NOT automatically resume screening, even if status is
`SCREENING_PIPELINE_HEALTHY_REWARD_STARVED`.

Wait for Supervisor review.
