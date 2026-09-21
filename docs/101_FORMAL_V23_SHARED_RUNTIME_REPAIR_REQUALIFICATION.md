# Formal v2.3 — Shared Verifier Runtime Repair + Single-Runtime Requalification

Date: 2026-09-21

## Trigger and accepted diagnosis

Accepted triage commit:

`fa8c059f6d8efe9c95368cd28f100056896a7e2d`

Accepted classification:

`SHARED_RUNTIME_RELAY_OMISSION`

Blocked candidate:

- ordered_index: 218
- task_id: `task_000000_cfe02312`
- role: `TRAINING_SCREEN_PROPOSAL`

The first 86 Phase-A rows were produced under a shared qualification runtime in
which:

- all 86 tasks used the same canonical `tests/test.sh` hash;
- the canonical verifier executes `apt-get update` and
  `apt-get install -y curl` before the already-relayed Astral/uv path;
- the current project-owned relay contains user-space curl/uv/uvx assets but
  does not deterministically satisfy the preceding APT commands;
- the qualifier uses a fixed 240-second verifier timeout while the task
  contract at index 218 declares 300 seconds.

The prior 82 qualified rows remain historical observations only. They are not
eligible for a final frozen clean-pool manifest until requalified under one
repaired runtime version.

No Qwen/model contamination has occurred.

---

## 1. Repair objective

Create exactly one new shared Formal-v2.3 qualification runtime version that:

1. preserves canonical task/verifier/reference-solution bytes;
2. does not require live public APT/network transport for the canonical
   verifier dependency sequence;
3. satisfies only the frozen verifier dependency operations needed by the
   project-owned contract;
4. honors each task's declared verifier timeout;
5. is hashed, versioned, regression-tested, and used for every final Phase-A
   qualification row.

Do not modify task source, verifier semantics, reward semantics, or canonical
SIF bytes to make tasks pass.

---

## 2. Dependency repair contract

### 2.1 Project-owned apt-get relay shim

Extend the project-owned dependency relay with a hashed executable named
`apt-get` in the relay-first executable directory already mounted as:

`/root/.local/bin`

The shim must be fail-closed.

It may return success only for the exact canonical dependency operations
observed in the frozen verifier contract:

- `apt-get update`
- `apt-get install -y curl`

Equivalent whitespace is allowed. If the canonical script is observed to use
an exactly equivalent argument order, normalize only that explicitly observed
form and record it.

For `apt-get update`:

- do not contact public network;
- return success only as the formal runtime's explicit declaration that no
  external APT metadata is required by the locally satisfied curl dependency.

For `apt-get install -y curl`:

- require that the project-owned relay curl wrapper exists, is executable, and
  matches the frozen expected SHA256;
- return success only after verifying that the relay-first PATH resolves
  `curl` to that exact project-owned artifact.

For any other apt-get invocation:

- fail non-zero;
- do NOT fall through to `/usr/bin/apt-get`;
- do NOT access public network;
- record the unsupported invocation.

This repair changes dependency transport only. It must not rewrite
`tests/test.sh`.

### 2.2 Existing curl / uv relay

Preserve the existing accepted relay semantics for:

- frozen Astral installer URL;
- `env`;
- `uv`;
- `uvx`;
- `uvx-real`;
- project-owned uv cache.

Record SHA256 for every relay executable used by the verifier, including the
new apt-get shim.

### 2.3 Relay version identity

Create a machine-readable relay manifest containing at minimum:

- relay version label;
- all executable relative paths;
- SHA256 and bytes;
- allowed apt-get command forms;
- frozen curl URL behavior;
- uv-cache identity summary;
- mount contract;
- HOME/PATH contract.

Compute a canonical SHA256 for this relay manifest.

No unrecorded mutation to the relay is permitted after the repair gate begins.

---

## 3. Timeout contract repair

The qualification runner must no longer hard-code the verifier timeout to 240
seconds when the canonical task declares a verifier timeout.

For each task:

1. parse the canonical task metadata;
2. read the declared verifier timeout;
3. pass that exact value to the verifier runtime;
4. record both declared and effective timeout in the qualification row.

For index 218, the expected declared/effective verifier timeout is 300 seconds.

If a task has no declared verifier timeout:

- do not invent a new value silently;
- use the project's previously documented fallback only if one exists and
  record that it was a fallback;
- otherwise STOP for Supervisor review.

Do not globally inflate timeouts beyond task declarations.

---

## 4. Engineering validation before any requalification

Before replaying the 86-row panel:

1. syntax/static checks for all changed scripts;
2. regression tests for:
   - exact accepted apt-get commands;
   - fail-closed rejection of any other apt-get command;
   - curl wrapper hash enforcement;
   - no public apt fallback;
   - task-declared verifier timeout propagation;
3. record code diffs and hashes;
4. create a fresh runtime root; do not overwrite old Phase-A evidence.

No Qwen/model inference is authorized.

---

## 5. Model-free repair positive-control gate

Before full-panel requalification, run a deterministic 8-task model-free repair
gate.

The gate must include:

- index 218; and
- 7 pre-repair `RUNTIME_QUALIFIED` tasks selected deterministically from the
  existing 82 qualified rows before any repaired-runtime outcome is observed.

Selection rule for the 7 prior-qualified rows:

- sort the 82 pre-repair qualified rows by ordered_index ascending;
- choose ranks 1, 14, 28, 41, 55, 68, and 82.

For all 8:

- source/task/SIF hashes must match pre-repair evidence;
- pristine verifier reward = 0;
- official reference solution succeeds;
- final verifier reward = 1;
- reset/teardown PASS;
- no public-network APT path is used;
- effective verifier timeout equals the canonical task declaration.

Required: 8/8.

If <8/8, STOP with:

`FORMAL_V23_SHARED_RUNTIME_REPAIR_GATE_FAILED`

Do not requalify the full panel and do not advance to index 219.

---

## 6. Single-runtime replay of the complete pre-blocker panel

If the 8/8 repair gate passes, replay **all 86 existing Phase-A candidates**
under the same frozen repaired relay/runtime version:

- the 82 previously qualified rows;
- the 3 previously candidate-specific failure rows;
- index 218.

Do not reuse old runtime verdicts as final verdicts.

The new ledger must preserve links to the old row/evidence but produce a new
append-only repaired-runtime qualification record for every one of the 86.

Expected interpretation:

- previously qualified rows may remain qualified;
- prior candidate-specific failures must be re-evaluated honestly and may
  remain failures or change classification based only on repaired-runtime
  evidence;
- index 218 must no longer be treated as a blocker if the shared repair
  correctly resolves the dependency contract.

### 6.1 Consistency gate

After the 86-row replay:

PASS only if:

- no shared dependency/runtime blocker remains;
- no unexplained integrity/lifecycle failure exists;
- every final row records the same repaired relay-manifest SHA256 and repaired
  runtime-version identity;
- counters for model/Qwen/training remain zero.

If any shared blocker remains, STOP with:

`FORMAL_V23_SINGLE_RUNTIME_REQUALIFICATION_BLOCKED`

---

## 7. Conditional continuation of Phase A

Only if Sections 5 and 6 pass, resume deterministic Phase-A qualification from
ordered_index 219 using the **same repaired runtime version**.

Continue the Protocol-99 deterministic role/replacement rules until exactly:

- 16 qualified blind primary tasks;
- 8 qualified blind alternate tasks;
- 96 qualified training-screen tasks

are available under the single repaired runtime.

For any new candidate-specific failure:

- record and continue according to the predeclared deterministic replacement
  rule.

For any new shared/integrity/runtime blocker:

- STOP immediately;
- do not skip it.

Do not change the relay/runtime version mid-stream. Any required shared-runtime
change invalidates the final-manifest freeze and requires another Supervisor
review.

---

## 8. Final Phase-A freeze requirements

If the clean-pool counts are completed, produce final immutable model-free
manifests for:

- blind primary 16;
- blind alternate 8;
- training-screen 96.

Every final included record must have:

- canonical task/source identity;
- source tree hash;
- SIF hash;
- verifier/test hashes;
- relay manifest SHA256;
- runtime version;
- declared/effective verifier timeout;
- qualification status;
- replacement provenance where applicable.

The manifests must contain zero target-model outcomes.

---

## 9. Phase B remains blocked

Even if Phase A completes under the repaired runtime:

- do NOT start H8/H16;
- do NOT start Qwen difficulty screening;
- do NOT call blind tasks with Qwen;
- do NOT train.

A new Supervisor review is required after the final Phase-A repaired-runtime
freeze.

---

## 10. Process/storage safety

No cleanup is authorized.

Do not:

- kill the previously observed Apptainer processes;
- kill unrelated AgentWorld/apt/build processes;
- delete old Phase-A evidence;
- delete SIFs/checkpoints/models/caches;
- modify system/global package state.

Use a fresh project-owned runtime/evidence root for repaired-runtime replay.

---

## 11. Scientific counters

Throughout this task:

- target-model/Qwen calls = 0;
- target-model reward rollouts = 0;
- optimizer updates = 0;
- critic calls = 0;
- teacher forwards = 0;
- privileged guideline uses = 0;
- formal evaluation trajectories = 0.

---

## 12. Deliverables

Create/commit/push:

1. `docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_REQUALIFICATION_RESULT.md`
2. repaired relay manifest + SHA256 evidence;
3. repair positive-control evidence;
4. complete 86-row repaired-runtime replay ledger;
5. if continuation succeeds, final Phase-A qualification ledger;
6. final blind primary / blind alternate / training-screen manifests if counts
   are completed;
7. code/regression-test changes and their hashes;
8. a clear final status.

Allowed final statuses:

- `PHASE_A_SINGLE_RUNTIME_COMPLETE`
- `FORMAL_V23_SHARED_RUNTIME_REPAIR_GATE_FAILED`
- `FORMAL_V23_SINGLE_RUNTIME_REQUALIFICATION_BLOCKED`
- `CLEAN_POOL_RUNTIME_QUALIFICATION_INCOMPLETE`

Then STOP for Supervisor review.
