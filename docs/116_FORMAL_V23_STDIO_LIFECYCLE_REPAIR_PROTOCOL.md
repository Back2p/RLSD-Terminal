# Formal v2.3 — Apptainer Background-Process Pipe Lifecycle Repair

Date: 2026-09-23

## 0. Incident classification

Formal H8 diversity-aware screening stopped after 24 canonical outcomes.

Preserved canonical outcomes:

- screen rank 1: 2/8 successes -> CORE_MIXED
- screen rank 2: 0/8 successes -> FLOOR
- screen rank 3: 0/8 successes -> FLOOR
- total canonical rows: 24

Blocked key:

- screen rank: 4
- rollout slot: 1
- task: frozen rank-4 task from the execution manifest
- cause: a student action started a background
  `python3 -m http.server ... &`
- the background descendant retained the stdout/stderr pipe inherited from
  `apptainer exec`;
- the foreground shell exited, but the host-side
  `subprocess.run(capture_output=True)` could not observe EOF;
- the 330-second outer lifecycle watchdog fired.

This is classified:

`FORMAL_SCREEN_ADAPTER_STDIO_LIFECYCLE_BLOCKER`

It is NOT:

- a task failure;
- reward=0;
- a parser failure;
- a reason to replace the task;
- a reason to change the seed;
- authorization for adaptive resampling.

The 24 existing canonical outcomes remain immutable.

---

## 1. Freeze incident evidence before code changes

Before editing the adapter, record and commit/push:

1. SHA256 of the current canonical screening JSONL;
2. exact 24 canonical keys and trajectory hashes;
3. rank-level rewards for ranks 1..3;
4. blocked rank-4/slot-1 event;
5. raw assistant-action journal for the blocked key;
6. exact student command that triggered the lifecycle blocker;
7. outer-watchdog event;
8. current model-call attempt count;
9. current GPU/process/storage state;
10. current runner, adapter, manifest, model, runtime, relay and bundle hashes.

The blocked key must NOT be appended as a canonical rollout row.

The incident ledger must distinguish:

- `canonical_valid_outcomes = 24`
- `target_model_call_attempts = 25` if the blocked rank-4/slot-1 action came
  from one completed target-model generation call.

Do not retroactively rewrite model-call counters to equal canonical row count.

---

## 2. Root cause in project-owned adapter

Current project-owned adapter:

`src/terminal_rlsd/termigen_env.py`

uses host-side capture:

`subprocess.run(..., capture_output=True, text=True)`

for `apptainer exec`.

A background process created by the student shell can inherit the exec process'
stdout/stderr pipe. Even after the foreground command shell exits, the host
capture pipe remains open in the background descendant. This makes
`subprocess.run(...).communicate()` wait for pipe EOF until the outer
watchdog fires.

The repair must address this I/O ownership problem generically.

---

## 3. Scientific invariants — absolutely unchanged

Do NOT change:

- student prompt;
- student raw command text;
- action parser;
- Qwen3-8B;
- H8;
- 4096 generation budget;
- sampling parameters;
- seeds;
- task SIF;
- task source;
- verifier;
- task timeout values;
- inner command timeout;
- 30-second outer watchdog grace;
- reward semantics;
- persistent-instance semantics;
- late verifier isolation;
- task ordering;
- rollout ordering;
- frozen family labels;
- difficulty bands.

Do NOT fix the problem by rewriting model commands, e.g. automatically adding:

- `>/dev/null`
- `2>&1`
- `nohup`
- `disown`

to the student's command.

---

## 4. Required adapter-level repair behavior

Implement generic exec-output isolation in the project-owned adapter.

The required semantic behavior is:

1. execute the exact student command unchanged inside the persistent instance;
2. command-level stdout and stderr must be captured through episode-local
   regular files (or an equivalently proven non-pipe mechanism), so that
   background descendants do NOT retain host capture pipes;
3. after the foreground shell/timeout wrapper returns, read the currently
   available stdout/stderr from those regular files and return them as the
   turn observation;
4. a background descendant may continue running in the same persistent
   instance after the foreground command returns;
5. future background output must not keep the host `apptainer exec` call
   alive;
6. later turns must be able to interact with that background service;
7. `close()` / owned-instance teardown must still terminate the instance and
   its descendants;
8. per-command capture files must be episode-local and uniquely named to avoid
   collisions;
9. no verifier material may become visible to the student;
10. command return code and inner-timeout classification must remain accurate.

A regular-file capture wrapper is acceptable if it preserves these semantics.

Avoid a solution that merely closes the host pipe while leaving the background
child writing to a broken pipe, because that can kill or corrupt the student's
background service.

---

## 5. Required tests before any model replay

Add regression tests for at least:

### A. foreground equivalence

A command that writes to stdout and stderr and exits nonzero must preserve:

- stdout text;
- stderr text;
- return code;
- no lifecycle timeout.

### B. background HTTP service

Within one persistent test instance:

1. run the exact pattern
   `python3 -m http.server <port> &`
   without explicit redirection;
2. the step must return promptly, well below the outer watchdog;
3. the adapter-owned instance remains active;
4. a subsequent step must successfully reach the HTTP server;
5. background service output must not block either step;
6. adapter close must leave no owned instance/background descendant.

### C. background writer

Run a background process that writes repeatedly to stdout/stderr after the
foreground shell exits. The foreground step must still return promptly and the
instance must remain usable.

### D. inner timeout preservation

A foreground command exceeding the frozen inner timeout must still:

- classify as command timeout;
- preserve the timeout marker;
- not become an unexplained outer-lifecycle failure.

### E. verifier isolation/regression

On a model-free already-exposed DEV/qualification task:

- pristine student phase has no verifier exposure;
- persistent filesystem behavior passes;
- late verifier staging passes;
- numeric reward remains readable;
- teardown leaves zero adapter-owned instances.

No target-model call is needed for these repair tests.

---

## 6. Repair scope gate

The repair commit must modify only what is necessary for lifecycle/output
plumbing plus tests/evidence.

If the repair changes parser, verifier, task bytes, timeout values, prompt,
sampling, model, or reward logic:

`FORMAL_SCREEN_REPAIR_SCOPE_VIOLATION`

STOP.

---

## 7. One exact retry of blocked canonical key

Only after all Section-5 tests pass and the repair commit is frozen:

authorize exactly ONE infrastructure replay for:

- screen rank 4;
- rollout slot 1;
- SAME task;
- SAME effective seed from the frozen execution manifest;
- SAME H8/model/generation/runtime contract.

This is an infrastructure retry of an unsealed canonical key, not reward
resampling.

Before retry, append an event:

`APPROVED_EXACT_INFRA_RETRY_AFTER_STDIO_REPAIR`

including:

- original failed attempt identity;
- repair commit;
- same task/slot/seed;
- prior valid canonical outcome exists = false;
- retry_count = 1.

If rank-4/slot-1 fails again for infrastructure/lifecycle reasons:

`FORMAL_SCREEN_INFRA_BLOCKED`

STOP. Do not perform a second retry.

If it completes, append exactly one canonical rollout row for rank-4/slot-1.

The original failed attempt remains in the incident/retry ledger and is never
converted into a reward outcome.

---

## 8. Attempt counters after retry

The screening evidence must separately track:

- canonical valid outcomes;
- target-model call attempts;
- infrastructure-failed attempts;
- exact infrastructure retries.

After a successful rank-4/slot-1 retry, expected counts are:

- canonical outcomes: 25
- target-model call attempts: 26
- infrastructure-failed attempts: 1
- infrastructure retries: 1

Do not use `len(canonical_rows)` as the model-call attempt counter after this
incident.

---

## 9. Resume policy

If the exact retry succeeds:

- resume from rank 4 / slot 2;
- preserve all previous canonical rows;
- continue frozen order;
- no completed key may be rerun;
- no task may be replaced;
- no seed may change.

Then continue the initial 96-task screening under Protocol 114.

The usual storage guard remains:

- stop before another batch if free space <1.1 TB.

Formal training and DEV training benchmark remain forbidden.

---

## 10. Required deliverables

Create/commit/push:

1. `docs/116_FORMAL_V23_STDIO_LIFECYCLE_REPAIR_RESULT.md`
2. incident evidence/ledger
3. adapter repair
4. regression tests
5. model-free repair-test results
6. exact-retry authorization event
7. updated screening runner counters/provenance support
8. resumed-screening evidence if the exact retry succeeds

Final repair gate status must be one of:

- `FORMAL_SCREEN_STDIO_REPAIR_PASS_RESUMED`
- `FORMAL_SCREEN_INFRA_BLOCKED`
- `FORMAL_SCREEN_REPAIR_SCOPE_VIOLATION`

If repaired and resumed, continue the already-authorized initial 96-task
screening. Do not begin training or DEV training benchmark automatically.
