# Formal v2.2 — Positive-Control Failure Root-Cause and Runtime Repair Gate

Date: 2026-09-21

## Supervisor decision

Parent audit:

- commit: `594e2dbd010b537aec3e0f180714d584d6c02992`
- status: `SCREENING_HEALTH_FAIL_POSITIVE_CONTROL_RESTART_REQUIRED`
- paused canonical outcomes: 144/768
- observed reward: 144/144 = 0
- model-free positive control: 0/4 final reward=1
- action-format full-rollout pass: 104/144 = 72.22%
- horizon-4 hit rate: 131/144 = 90.97%

Decision:

> The current 768-key Formal v2.2 screening run is TERMINATED as a valid
> difficulty-characterization run. Do not resume from key 145.

The 144 sealed outcomes remain immutable failure evidence. They are not to be
deleted, rewritten, or counted as valid difficulty-screen outcomes in a future
restart.

The immediate blocker is the failed model-free positive control. Before any
new Qwen request, determine why tasks that were previously
`RUNTIME_QUALIFIED` with reference-solution reward=1 now produce reward=0
through the screening runtime path.

This task authorizes **model-free root-cause diagnosis and an engineering-only
runtime repair**, if and only if a precise cause is demonstrated.

It does NOT authorize Qwen inference, horizon experiments, training, critic,
teacher, or blind evaluation.

---

## 1. Primary question

For the first four training-screen tasks:

- screen rank 1: `task_000000_7f5e2ef2`
- screen rank 2: `task_000000_f6529d5b`
- screen rank 3: `task_000000_cd25eca8`
- screen rank 4: `task_000000_5b2cfec6`

answer:

> Why did the original runtime-qualification path certify reference-solution
> reward=1, while the screening positive-control path returns reward=0 for the
> same task/SIF/source identity?

Do not speculate. Produce differential evidence.

---

## 2. Reconcile historical qualification evidence first

For each of the four tasks, locate its original append-only runtime
qualification record from the 120-task materialization/qualification process.

Record:

- task_id;
- original ordered index / qualified rank;
- source-tree hash;
- SIF path / bytes / SHA256;
- qualification runner commit/hash;
- `TermiGenSifEnv` source hash;
- runtime policy;
- instance binds;
- instance environment;
- dependency relay paths + hashes;
- `umask`;
- verifier timeout;
- reference-solution return code;
- final verifier return code;
- final reward;
- any verifier-recovery metadata.

Gate:

- historical evidence must genuinely show final reward=1 for all four tasks;
- task/source/SIF identity must match the current screening positive-control
  identity.

If identity does not match, STOP with:

`POSITIVE_CONTROL_ROOT_CAUSE_IDENTITY_DRIFT`

Do not repair anything automatically.

---

## 3. Reproduce both paths side-by-side

For each of the four tasks, run fresh model-free diagnostic episodes under two
explicit paths.

### Path Q — original qualification contract

Execute the task using the exact runtime contract that originally qualified the
task, including:

- same Apptainer binary/version;
- same fakeroot mode;
- same instance binds;
- same instance environment;
- same dependency relay;
- same verifier staging behavior;
- same reference-solution invocation semantics;
- same verifier invocation semantics.

Expected:

- pristine reward=0;
- reference solution return code=0;
- final reward=1.

### Path S — current screening runtime contract

Execute the same reference-solution positive control using the exact runtime
construction used by the screening runner.

Expected current reproduction:

- pristine reward=0;
- reference solution return code=0;
- final reward=0.

Do not share writable state between Q and S episodes.

Preserve complete verifier stdout/stderr for this diagnosis; do not truncate
away the information needed to identify the cause. If compact evidence is
committed, raw verbose logs may remain server-side with SHA256 anchors.

---

## 4. Runtime differential capture

Before reference solution and before final verifier, capture for Q and S:

### Identity

- task/source/SIF hashes;
- `tests/test.sh` SHA256;
- all verifier test-file hashes;
- `solution/solve.sh` SHA256;
- `TermiGenSifEnv` code hash;
- runner code hash.

### Process/runtime

- uid/gid;
- working directory;
- `umask`;
- PATH;
- selected executable paths for:
  - `bash`
  - `sh`
  - `curl`
  - `env`
  - `uv`
  - `uvx`
  - `python`
  - `python3`
  - `pip` where present;
- relevant environment variables;
- Apptainer start/exec command;
- bind mounts;
- writable-tmpfs/fakeroot flags.

### Dependency/runtime state

- relay-file hashes and selected paths;
- apt/cache path configuration;
- Python executable used by verifier;
- Python version;
- `python -m pip --version`;
- `python -m pip list` hash/count where applicable;
- `uv --version`;
- verifier-created environment path(s);
- any network/dependency command and return code.

### Filesystem state

Before and after the reference solution, record hashes/existence of all files
that the verifier later checks, but do NOT commit task answer contents if they
would expose reference solutions. Use path + metadata/hash-only summaries.

After verifier, record:

- verifier stdout/stderr hash + server-side path;
- return code;
- reward.txt content;
- reward value;
- test-level pass/fail summary if available.

---

## 5. Required causal standard

Do not call something the root cause merely because Q and S differ.

A valid root cause requires all of:

1. a concrete runtime difference is identified;
2. the difference plausibly changes verifier semantics/state;
3. changing ONLY that engineering difference in an isolated diagnostic
   S-derived path converts the positive control from reward=0 to reward=1;
4. task/source/SIF/verifier/reference-solution bytes remain unchanged.

If these are not all satisfied, status is:

`POSITIVE_CONTROL_ROOT_CAUSE_UNRESOLVED`

and STOP.

---

## 6. Engineering repair authorization

If and only if Section 5 is satisfied, implement the minimal runtime repair.

Allowed examples:

- propagate the already-frozen qualification-time instance binds/environment;
- restore the accepted project-owned dependency relay;
- restore required PATH/umask/runtime wrapper semantics;
- correct a runner-to-environment adapter omission that changes only runtime
  plumbing.

Forbidden:

- modify task;
- modify reference solution;
- modify verifier/test semantics;
- modify expected reward;
- weaken tests;
- inject answer state;
- use blind tasks;
- change Qwen prompt/model/parser/horizon/sampling;
- start new Qwen inference.

Record every changed code line/file as engineering-only.

---

## 7. Repair validation gate

After the minimal repair, run model-free positive controls on exactly these 8
training-screen tasks:

- screen ranks 1..8.

For each:

1. fresh episode;
2. pristine verifier runnable and reward=0;
3. official reference solution;
4. same repaired screening verifier path;
5. final verifier reward=1;
6. reset/teardown pass.

Required gate:

> 8/8 final reward=1.

Also verify:

- original task/source/SIF hashes unchanged;
- verifier/reference solution hashes unchanged;
- no blind task touched;
- model calls=0.

If <8/8:

`POSITIVE_CONTROL_REPAIR_VALIDATION_FAILED`

and STOP.

Do not iterate multiple ad-hoc repairs after seeing task outcomes. One
root-cause-supported minimal repair attempt is authorized. If it fails, return
to Supervisor.

---

## 8. Treatment of the invalid 144-screen run

The existing 144 Qwen outcomes are permanently retained as:

`INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`

They must not be:

- deleted;
- overwritten;
- silently resumed;
- mixed into the next difficulty distribution;
- reused as valid task success/failure counts.

The original Boundary A blind identities remain untouched and frozen.

No decision on whether the future restart reuses or replaces the 96
training-screen identities is made in this task.

---

## 9. Horizon/action-format issue remains separate

The health audit also found:

- only 72.22% fully parser-valid rollouts;
- 90.97% hit horizon=4;
- 79.39% of horizon-hit trajectories ended while still issuing a command;
- historical Endless calibration used max_turns=8.

These are material concerns, but DO NOT change horizon or generation settings
inside this task.

After the positive-control path is repaired and validated, Supervisor will
freeze a separate DEV-only scaffold calibration (likely paired horizon 4 vs 8)
before any formal screening restart.

---

## 10. Deliverables

Create:

- `docs/94_FORMAL_V22_POSITIVE_CONTROL_ROOT_CAUSE_RESULT.md`
- `docs/evidence/formal_v22/endless_v22_positive_control_root_cause.json`

If code is changed, also record:

- changed files;
- before/after SHA256;
- exact causal hypothesis;
- validation results;
- tests.

Raw diagnostic logs may remain under `/mnt/data/ywj`, but compact evidence
must record exact paths + SHA256.

Final status must be exactly one of:

- `POSITIVE_CONTROL_RUNTIME_REPAIRED_8_OF_8_PASS`
- `POSITIVE_CONTROL_ROOT_CAUSE_IDENTITY_DRIFT`
- `POSITIVE_CONTROL_ROOT_CAUSE_UNRESOLVED`
- `POSITIVE_CONTROL_REPAIR_VALIDATION_FAILED`
- `POSITIVE_CONTROL_DIAGNOSTIC_INFRA_BLOCKED`

---

## 11. Scientific counters

Must remain zero:

- new Qwen/model screening calls;
- optimizer updates;
- RL training trajectories;
- critic calls;
- teacher forwards;
- privileged guideline uses;
- blind-primary model calls;
- blind-alternate model calls;
- formal evaluation trajectories.

Reference-solution diagnostic episodes are model-free engineering controls and
must be counted separately.

---

## 12. Mandatory STOP

Commit/push all diagnosis/repair evidence and STOP.

Do not resume screening.

Do not start the horizon 4-vs-8 diagnostic automatically.

Wait for Supervisor review.
