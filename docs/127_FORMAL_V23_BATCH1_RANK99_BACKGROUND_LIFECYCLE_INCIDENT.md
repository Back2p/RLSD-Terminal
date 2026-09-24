# Formal v2.3 — Batch-1 Rank99 Background-Service Lifecycle Incident

Date: 2026-09-24
Status: SUPERVISOR_DIAGNOSTIC_REQUIRED_BEFORE_RETRY

## 0. Incident

Batch-1 H8 screening stopped at:

- global screen rank: 99
- rollout slot: 1
- ordered index: 259
- task_id: `task_000000_f624c286`
- effective seed: 70784
- frozen family: DATA_PROCESSING
- model output already generated: 26 response tokens
- attempted command (decoded shell form):
  `sudo python3 /home/user/repo_api.py &> /dev/null &`

The command triggered the host-side outer Apptainer lifecycle watchdog and the
event was recorded as `BLOCKED_ENDLESS_INTEGRITY`.

This is NOT a reward=0 and is NOT a task exclusion.

No canonical rollout row exists for rank99/slot1.

---

## 1. Authoritative counters at stop

The canonical rollout ledger, event ledger, and model-output evidence are
authoritative. The derived summary file is stale because the runner exited
immediately after appending the failure event and did not rewrite summary.

### Batch-1 local

- canonical_valid_outcomes = 16
- target_model_call_attempts = 17
- infrastructure_failed_attempts = 1
- infrastructure_retries = 0

Completed task summaries so far:

- rank97: 0/8 => FLOOR
- rank98: 5/8 => CORE_MIXED

### Cumulative Formal-v2.3

Carry Batch-0:

- Batch-0 canonical = 768
- Batch-0 attempts = 769
- Batch-0 infra failures/retries = 1/1

Therefore current cumulative state is:

- canonical_valid_outcomes = 784
- target_model_call_attempts = 786
- infrastructure_failed_attempts = 2
- infrastructure_retries = 1

Optimizer updates, critic calls, teacher forwards, blind evaluation, and formal
training remain zero.

Before any resume, preserve the current stale derived summary hash, then
regenerate a derived incident summary from immutable canonical/event ledgers.
Do not edit any canonical rollout row.

---

## 2. Scientific classification

Current evidence does NOT support a task-specific failure.

The task:

- passed model-free runtime qualification;
- has frozen source/SIF identities;
- reached a real model-generated action;
- failed in host-side Apptainer lifecycle handling before canonical reward.

The prior stdio repair addressed a different mechanism: descendants inheriting
host stdout/stderr pipes.

Here the model command itself redirects stdout/stderr to `/dev/null`, yet the
outer Apptainer exec still does not return.

Working classification:

`SHARED_RUNTIME_LIFECYCLE_GAP_EXPOSED_BY_PERSISTENT_BACKGROUND_SERVICE`

This classification is provisional until the model-free reproducer below
passes.

Do not mark rank99 as FLOOR/HARD/CORE/CEILING or exclude it.

---

## 3. Mandatory model-free reproducer

No Qwen call is allowed during diagnosis.

Use the exact frozen rank99 SIF/source/runtime08/Apptainer environment in a
fresh diagnostic episode and replay shell commands directly.

Preserve exact command bytes and collect:

- wall time;
- foreground shell exit status where observable;
- host `apptainer exec` PID;
- process tree inside instance;
- process tree on host;
- stdout/stderr capture paths;
- instance list before/after;
- whether background service remains alive;
- outer watchdog outcome.

Run these diagnostic cases on fresh instances, in this fixed order:

A. exact incident command:
`sudo python3 /home/user/repo_api.py &> /dev/null &`

B. same program without sudo:
`python3 /home/user/repo_api.py &> /dev/null &`

C. isolate sudo/background semantics with a harmless persistent process:
`sudo sleep 300 &> /dev/null &`

D. isolate ordinary background semantics:
`sleep 300 &> /dev/null &`

E. prior known background-service pattern under the same real Apptainer:
a harmless local Python HTTP server launched in background.

These are engineering diagnostics only and do not become screening outcomes.

Each diagnostic instance must be force-cleaned after evidence capture.

Do NOT modify `repo_api.py`, task source, SIF, or frozen model command.

---

## 4. Classification gate

### Shared runtime lifecycle gap

Classify as shared runtime if any of B/C/D/E, or A itself under repeatable
model-free execution, demonstrates that the host `apptainer exec` remains
attached after the foreground shell should have returned while a background
descendant remains alive.

Status:

`BATCH1_RANK99_SHARED_LIFECYCLE_REPRODUCED`

Proceed to Section 5.

### Task/program-specific lifecycle

If only A/B involving `repo_api.py` reproduces and generic persistent
background commands return normally, inspect the program process tree
read-only.

Do not change the task.

If the blocker is caused by task-specific program behavior but still represents
a valid required task action, it remains an environment/runtime compatibility
problem, not reward=0.

Status:

`BATCH1_RANK99_TASK_PROGRAM_LIFECYCLE_REVIEW`

STOP for Supervisor review with evidence.

### No reproduction

If the exact command cannot reproduce model-free:

`BATCH1_RANK99_LIFECYCLE_NONREPRODUCIBLE`

STOP. Do not consume another target-model call merely to probe.

---

## 5. Repair constraints for shared lifecycle gap

The repair must be host/runtime plumbing only.

It MUST NOT:

- rewrite the model command;
- add `nohup`, `setsid`, `disown`, or shell syntax to the student action;
- kill a valid background service merely to make `apptainer exec` return;
- alter task/SIF/source;
- change H8, parser, reward, seed, prompt, model, sampling, verifier, or
  qualification status.

Required semantics:

1. foreground command completion is detected correctly;
2. persistent background descendants may remain alive inside the owned episode
   instance for future turns;
3. host call returns after foreground completion;
4. stdout/stderr evidence for foreground execution remains auditable;
5. inner timeout still terminates a genuinely long-running foreground command;
6. episode close still tears down all owned descendants;
7. verifier isolation remains unchanged.

Implement the minimum repair and add REAL-Apptainer regression coverage on the
server, not only the LocalApptainerRunner process model.

At minimum regression-test:

- exact rank99 command shape with sudo + persistent background process;
- no-sudo persistent background process;
- background writer;
- foreground stdout/stderr/return code;
- genuine foreground timeout;
- next-turn access to background service;
- episode teardown kills owned background descendants;
- verifier material remains isolated.

If repair changes scientific behavior or requires command rewriting:

`BATCH1_RANK99_LIFECYCLE_REPAIR_INVALID`

STOP.

---

## 6. Runner retry-safety repair

The current screening runner special-cases only the historical rank4/slot1
retry. This is insufficient.

Before resume, patch the runner so that ANY key with a prior
`screening_request_or_lifecycle_failure` and no canonical outcome is
fail-closed unless an explicit per-key retry-authorization event exists.

Required generic event:

`APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR`

It must record:

- screen_rank;
- rollout_slot;
- task_id;
- effective_seed;
- original failure-event hash;
- repair commit;
- repaired adapter SHA256;
- prior canonical outcome exists = false;
- exact retry_count = 1;
- adaptive_resampling = false.

A key with one failed authorized retry must hard-stop; no second retry.

Do not silently retry merely because the canonical key is absent.

---

## 7. Exact retry authorization

Only if Sections 3–6 all PASS is exactly ONE same-key retry authorized for:

- rank99
- slot1
- task `task_000000_f624c286`
- seed 70784

This is an infrastructure retry, not a new sample.

Use the same:

- frozen task;
- seed;
- Qwen3-8B;
- H8;
- prompt;
- sampling;
- runtime scientific configuration.

Do not substitute another task/seed.

If the exact retry succeeds, expected counters become:

### Batch-1 local after successful retry

- canonical_valid_outcomes = 17
- target_model_call_attempts = 18
- infrastructure_failed_attempts = 1
- infrastructure_retries = 1

### Cumulative Formal-v2.3

- canonical_valid_outcomes = 785
- target_model_call_attempts = 787
- infrastructure_failed_attempts = 2
- infrastructure_retries = 2

Then continue rank99/slot2 onward.

If the exact retry fails again:

`FORMAL_SCREEN_INFRA_BLOCKED_RANK99_SLOT1`

STOP. Do not retry again.

---

## 8. Evidence and commit gate

Before the target-model retry, commit/push to GitHub main:

1. incident report;
2. immutable failure-event copy/hash;
3. stale summary hash + corrected derived incident summary;
4. model-free reproducer result;
5. lifecycle root-cause classification;
6. runtime repair code/tests;
7. real-Apptainer regression evidence;
8. generic runner retry-safety patch/tests;
9. exact retry-authorization manifest/event template.

Only after GitHub main verification may the rank99/slot1 target-model retry
start.

---

## 9. Still forbidden

Until this incident is resolved:

- Batch-1 rank99 retry without explicit authorization;
- rank99/slot2 or any later screening key;
- task exclusion/replacement;
- reward=0 assignment;
- training/optimizer;
- critic/teacher;
- blind evaluation;
- DEV benchmark;
- Terminal-Bench.

