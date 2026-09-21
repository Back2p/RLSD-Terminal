# Formal v2.3 — Requalification Anomaly Triage After Shared Runtime r1

Date: 2026-09-22

## Trigger

Protocol 101 repaired the shared verifier runtime and passed the deterministic
8-task repair gate 8/8, including the former index-218 blocker.

The subsequent 86/86 single-runtime replay completed with the reported state:

- 81 `RUNTIME_QUALIFIED`
- 3 `RUNTIME_QUALIFICATION_FAILED`
- 2 `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`
- no target-model/Qwen calls
- no optimizer/critic/teacher/evaluation activity
- ordered_index 219+ not started

The two new external-verifier blockers are:

- `task_000000_bd9b4fcf` — original blind primary candidate, ordered_index 137
- `task_000000_ae44ef80` — original blind alternate candidate, ordered_index 151

This means the r1 repair is causally useful but not yet sufficient to freeze a
single-runtime clean pool.

The current task is TRIAGE ONLY.

---

## 1. Freeze current evidence before diagnosis

Before any targeted reproduction:

1. snapshot the completed 86-row repaired-runtime ledger;
2. record its file SHA256;
3. record the r1 runtime-manifest SHA256;
4. record the r1 relay-manifest SHA256;
5. record exact task/source/SIF/verifier hashes for all five anomalous rows;
6. do not rewrite or truncate the completed replay ledger.

If the stopped 86-row result has not yet been committed to GitHub, commit the
human-readable stopped-state summary and compact machine-readable evidence
before further diagnosis.

---

## 2. Do not continue Phase A

Until this triage is reviewed by the Supervisor:

- do not start ordered_index 219 or later;
- do not replace either blind blocker;
- do not change blind membership;
- do not start H8/H16;
- do not start Qwen difficulty screening;
- do not train.

The two blind identities may be inspected only through model-free runtime and
verifier diagnostics.

---

## 3. Triage the two external-verifier blockers

For each of:

- `task_000000_bd9b4fcf`
- `task_000000_ae44ef80`

collect and compare against a passing r1 row with the same canonical
`tests/test.sh` hash:

### 3.1 Failure boundary

Record:

- build status;
- pristine verifier status/reward;
- reference solution status;
- final verifier status;
- reset/teardown status;
- declared/effective verifier timeout;
- exact first failing command/stage;
- wall-clock time to failure;
- stdout/stderr hashes and sufficient excerpts;
- lifecycle/instance state after failure.

### 3.2 Relay/runtime use

Record:

- r1 runtime version + manifest SHA256;
- r1 relay version + manifest SHA256;
- actual PATH/HOME inside verifier environment;
- resolution and SHA256 of `apt-get`, `curl`, `env`, `uv`, `uvx`;
- whether the fail-closed apt-get shim received only an allowed invocation;
- whether any attempt was made to fall through to system apt or public APT;
- whether uv/uvx attempted to fetch an interpreter/package/artifact not present
  in the frozen local relay/cache;
- whether any relevant cache artifact was unreadable, missing, dangling, or
  permission-blocked;
- whether timeout occurred before, during, or after dependency setup.

### 3.3 Canonical task-specific comparison

Compare:

- `task.toml`;
- `tests/test.sh`;
- `tests/test_final_state.py`;
- `container.def` / Dockerfile when applicable;
- task-specific packages/files used by the verifier;
- SIF contents relevant to verifier dependencies.

Determine whether the blocker is caused by:

1. a dependency common to the shared verifier contract;
2. a dependency unique to that task but canonically declared;
3. a missing/unpinned external dependency;
4. runtime/cache non-determinism;
5. timeout/lifecycle behavior;
6. unknown cause.

---

## 4. Fixed model-free reproducibility probe

Do not change r1 runtime or relay.

For each of the two external-verifier blockers, run exactly **3 fresh full
model-free qualifications** under the identical frozen r1 runtime/relay.

Requirements:

- fresh runtime root each repetition;
- same canonical source;
- same SIF bytes;
- same r1 runtime/relay hashes;
- same task-declared timeout;
- no Qwen/model call;
- no retry inside a repetition;
- preserve all three outputs even if one succeeds.

This probe is diagnostic only. Do NOT replace the original 86-row replay
verdict with a successful repeat.

Classify the repeat pattern:

- `3/3 blocked`: deterministic blocker;
- `mixed pass/block`: runtime/verifier nondeterminism;
- `3/3 pass`: original replay was transient and r1 reproducibility is not yet
  proven.

Any mixed or 3/3-pass result is evidence that r1 is not sufficiently
deterministic for final manifest freeze.

---

## 5. Audit the three RUNTIME_QUALIFICATION_FAILED rows

Identify the three task IDs from the repaired 86-row ledger.

For each, compare pre-repair and r1 evidence.

Classify each as exactly one of:

- `STABLE_TASK_SPECIFIC_FAILURE`
  - same task-local failure class before and after repair;
  - no shared dependency/runtime signature;
- `REPAIRED_RUNTIME_RELATED_FAILURE`
  - failure is caused or plausibly caused by r1/shared infrastructure;
- `FAILURE_CLASS_CHANGED_REVIEW_REQUIRED`
  - pre/post root cause differs materially;
- `UNRESOLVED_FAILURE`.

Do not promote a failure to qualified based on inference alone.

A targeted single fresh model-free reproduction may be run for a failure only
if logs are insufficient to classify it. Preserve that output separately.

---

## 6. Aggregate decision classes

The final triage report must emit one aggregate status:

### `R1_INCOMPLETE_SHARED_RUNTIME_REPAIR_REQUIRED`

Use when at least one blocker/failure is caused by a shared relay/runtime
dependency not correctly covered by r1.

### `R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED`

Use when repeated identical r1 qualifications produce inconsistent pass/block
outcomes or other runtime nondeterminism.

### `TASK_SPECIFIC_EXCLUSIONS_ONLY`

Use only if:

- both blocker tasks are proven task-specific and reproducibly unsuitable under
  the canonical contract;
- all three failures are stable task-specific failures;
- no shared-runtime defect or nondeterminism remains.

This status does NOT itself authorize replacement/continuation.

### `REQUALIFICATION_ANOMALIES_UNRESOLVED`

Use when evidence is insufficient.

---

## 7. Important scientific interpretation

Do not use the 8/8 repair gate as proof that r1 is globally correct. It proved
that the repair fixed the sampled dependency path and index 218.

The 86-row replay is the broader consistency test. Two new external-verifier
blockers mean final single-runtime validity is not yet established.

Likewise, do not treat the 81/86 qualified ratio as the criterion for success.
The criterion is whether every non-qualified row is attributable to a
task-specific, reproducible cause rather than shared runtime behavior.

---

## 8. Forbidden actions

- no changes to r1 relay/runtime during this triage;
- no new shared-runtime repair implementation;
- no ordered_index 219+;
- no deterministic replacement yet;
- no Qwen/model inference;
- no blind-model calls;
- no H8/H16;
- no screening/training/optimizer;
- no critic/teacher;
- no formal evaluation;
- no process killing;
- no deletion/cleanup;
- no canonical task/verifier modification;
- no public-network package installation.

---

## 9. Deliverables

Create/commit/push:

1. `docs/102_FORMAL_V23_R1_REQUALIFICATION_ANOMALY_TRIAGE_RESULT.md`
2. machine-readable 86-row stopped-state summary;
3. per-blocker diagnostic evidence for the two external-verifier blockers;
4. six fixed reproduction outputs (3 per blocker);
5. pre/post classification evidence for the three runtime failures;
6. compact aggregate anomaly matrix.

Then STOP.

The Supervisor will decide whether the next task is:

- r2 shared-runtime repair + another single-runtime replay; or
- deterministic task-specific exclusion/replacement + continuation; or
- further diagnosis.
