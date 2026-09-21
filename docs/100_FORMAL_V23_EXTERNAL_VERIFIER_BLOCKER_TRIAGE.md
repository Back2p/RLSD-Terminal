# Formal v2.3 — External Verifier Dependency Blocker Triage

Date: 2026-09-21

## Trigger

Phase A clean-pool qualification stopped at:

- ordered_index: 218
- task_id: `task_000000_cfe02312`
- role: `TRAINING_SCREEN_PROPOSAL`
- status: `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`

Observed partial counts at stop:

- raw qualification rows: 86
- `RUNTIME_QUALIFIED`: 82
- candidate-specific failures: 3
- external verifier dependency blockers: 1
- model calls: 0
- target-model reward rollouts: 0
- optimizer updates: 0
- critic calls: 0
- teacher forwards: 0
- formal evaluation trajectories: 0

The runner stopped correctly. This status MUST NOT be converted into a task
failure and the ordered stream MUST NOT advance beyond index 218 until this
triage is complete.

## Goal

Determine which of the following classes applies:

### Class A — TASK_SPECIFIC_UNREPRODUCIBLE_EXTERNAL_DEPENDENCY

The task/verifier intrinsically requires an external service or dependency that
is not pinned, vendored, reproducibly relayable, or otherwise compatible with
the frozen offline/reproducible experiment contract.

Consequence:

- mark this task ineligible for the clean formal pool;
- preserve the exact blocker evidence;
- do not alter the shared runtime;
- a later Supervisor amendment may authorize deterministic replacement and
  resumption from the same ordered stream.

### Class B — SHARED_RUNTIME_RELAY_OMISSION

The task's verifier dependency is declared/pinned/reproducible, but the
project-owned repaired dependency relay or runtime qualification environment
failed to provide something it is intended to provide.

Consequence:

- do NOT resume the stream yet;
- propose the minimal relay/runtime repair;
- identify exactly which previously qualified tasks could be affected;
- propose a single-runtime requalification plan before final manifest freeze.

### Class C — TASK_SPECIFIC_DECLARED_DEPENDENCY_WITH_SAFE_LOCALIZATION

The dependency is task-specific and reproducible, and can be made available by
a task-local, deterministic mechanism already implied by the canonical task
definition without changing verifier semantics or broad shared runtime
behavior.

Consequence:

- propose the minimal task-local qualification accommodation;
- do NOT apply it or resume without Supervisor review.

### Class D — UNKNOWN / INTEGRITY BLOCKED

The evidence is insufficient to determine whether the dependency is
task-specific or shared.

Consequence:

- remain stopped.

## Required diagnosis

Read-only / non-model investigation only.

For `task_000000_cfe02312`, collect:

1. canonical task source tree hash and staged tree hash;
2. `container.def`, task metadata, verifier/test files, and reference solution
   dependency declarations relevant to the failure;
3. exact failing command;
4. exact missing dependency/service/path/module/package;
5. whether the dependency is:
   - declared in canonical source,
   - pinned/versioned,
   - available in the task container/SIF,
   - expected from the project-owned dependency relay,
   - fetched from public network at runtime,
   - dependent on an external service;
6. build log and qualification/verifier log excerpts sufficient to prove the
   root cause;
7. whether the pristine verifier, reference solution, or final verifier is the
   first point of failure;
8. whether the same dependency name/path appears in any of the 82 previously
   qualified tasks or the 3 candidate-specific failures;
9. whether any shared runtime/relay mutation would change the environment seen
   by already-qualified tasks.

## Safety / scientific boundary

Allowed:

- read source/config/logs;
- inspect SIF contents read-only;
- inspect relay contents read-only;
- reproduce the failing verifier step without Qwen if it does not mutate shared
  system/global state;
- create isolated temporary diagnostic files under the Formal-v2.3 task root.

Forbidden:

- continue to ordered_index 219 or later;
- classify index 218 as task-specific without evidence;
- Qwen inference;
- formal screening;
- optimizer/training;
- critic/teacher;
- formal evaluation;
- blind-task model calls;
- killing existing Apptainer/AgentWorld/apt/build processes;
- deleting files/checkpoints/SIFs/caches;
- adding arbitrary internet-installed dependencies to the shared runtime;
- modifying the canonical task source;
- silently changing verifier semantics.

## Deliverable

Create/commit/push:

- `docs/100_FORMAL_V23_EXTERNAL_VERIFIER_BLOCKER_TRIAGE_RESULT.md`
- machine-readable blocker evidence JSON under
  `docs/evidence/formal_v23/`

The report must emit exactly one classification:

- `TASK_SPECIFIC_UNREPRODUCIBLE_EXTERNAL_DEPENDENCY`
- `SHARED_RUNTIME_RELAY_OMISSION`
- `TASK_SPECIFIC_DECLARED_DEPENDENCY_WITH_SAFE_LOCALIZATION`
- `EXTERNAL_VERIFIER_DEPENDENCY_UNRESOLVED`

Also report:

- whether the existing 82 qualified rows remain valid under the current runtime;
- whether a runtime-version change would require requalification before final
  manifest freeze;
- the minimal proposed next action.

Then STOP and wait for Supervisor review.
