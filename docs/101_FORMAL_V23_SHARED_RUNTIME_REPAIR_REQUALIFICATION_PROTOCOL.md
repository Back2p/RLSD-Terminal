# Formal v2.3 — Shared Verifier Runtime Repair + Single-Runtime Requalification

Date: 2026-09-21

## Supervisor decision

Reviewed triage commit:

`fa8c059f6d8efe9c95368cd28f100056896a7e2d`

Accepted classification:

`SHARED_RUNTIME_RELAY_OMISSION`

The blocker is shared, not task-specific. Index 218 MUST NOT be excluded merely
to make the pool progress.

Two shared-contract defects are accepted:

1. the project relay does not deterministically satisfy the canonical verifier's
   leading `apt-get update && apt-get install -y curl` path;
2. the shared qualifier uses 240 s while the canonical task declares a 300 s
   verifier timeout.

Because the repair changes the qualification runtime, the final clean-pool
manifest must use one repaired runtime version. Pre-repair rows remain
historical evidence only.

This task authorizes repair + model-free requalification only.
No Qwen/model call is authorized.

---

## 1. Repair principle

Preserve canonical task/verifier/reward semantics.

Do NOT edit:

- canonical task source;
- `tests/test.sh`;
- `tests/test_final_state.py`;
- reference solution;
- reward definition.

The repair must occur in the project-owned qualification runtime / dependency
relay.

The repaired runtime must make the canonical verifier dependency path
reproducible without depending on live public-network success during formal
qualification.

The repair must be minimal, deterministic, hashable, and shared across all
requalified candidates.

---

## 2. Required shared fixes

### 2.1 APT/curl dependency path

Implement a project-owned deterministic mechanism that satisfies the exact
canonical verifier sequence:

`apt-get update`
`apt-get install -y curl`
`curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh`
`uvx --python 3.12 --with pytest==8.4.1 ...`

The existing frozen Astral/uv relay may be reused.

The APT portion must no longer rely on uncontrolled live external transport.

Acceptable implementations include a project-owned local APT relay/cache/mirror
or another shared runtime interception that preserves the observable semantics
of the canonical commands.

Do not simply remove/bypass the canonical commands.

Record all package/index/artifact versions and hashes.

### 2.2 Verifier timeout contract

The qualifier must honor the task-declared verifier timeout when present.

For the current canonical tasks, the effective verifier timeout must be 300 s,
not the previous fixed 240 s.

Do not globally increase unrelated lifecycle timeouts unless separately
justified.

Record the effective timeout per task in machine-readable evidence.

---

## 3. Repaired-runtime identity

Create a versioned repaired-runtime identity including hashes of at least:

- dependency relay tree/artifacts;
- APT relay/cache/mirror metadata and packages;
- qualifier code/config;
- effective timeout policy;
- Apptainer binary/version;
- relevant runtime wrapper/config.

Emit a single runtime fingerprint/hash used by every new qualification row.

Do not overwrite the pre-repair raw ledger. Preserve it as historical evidence.

Create a new append-only repaired-runtime qualification ledger.

---

## 4. Positive-control gate before panel replay

Before requalifying the panel, run a model-free positive control that exercises
the same canonical verifier dependency path under the repaired runtime.

Use task 218 as the mandatory dependency-path control because it exposed the
shared omission.

Require:

- build/SIF integrity PASS;
- pristine verifier runs and reward = 0;
- official reference solution succeeds;
- final verifier completes within the task-declared timeout and reward = 1;
- reset/teardown PASS;
- no live-network dependency required for success.

Also run at least one previously qualified canonical task through the same
repaired path and require the same 0 -> reference -> 1 lifecycle.

If either control fails:

`REPAIRED_RUNTIME_POSITIVE_CONTROL_FAILED`

STOP. Do not replay the panel and do not continue 219+.

---

## 5. Single-runtime replay boundary

If the repaired positive controls pass, requalify ALL 86 already-attempted
identities (through ordered_index 218) under the exact same repaired runtime.

This includes:

- the 82 previously qualified rows;
- the 3 prior candidate-specific failures;
- index 218.

Reason: a shared runtime change can alter both success and failure
classification, so the final ledger must not mix runtime versions.

For each identity record:

- pre-repair status;
- repaired-runtime status;
- runtime fingerprint;
- all source/task/SIF/verifier hashes;
- effective verifier timeout;
- lifecycle evidence;
- classification delta.

Do not silently preserve a pre-repair failure classification without replay.

### Replay acceptance

The repaired panel is healthy if:

- every previously qualified task either requalifies or has an explained,
  task-specific reproducible failure;
- index 218 reaches a resolved status;
- there are zero unexplained shared dependency/runtime failures;
- all model/Qwen/training/eval counters remain zero.

If any new shared/infrastructure blocker appears, STOP before 219+.

---

## 6. Resume rule after replay

Only if the repaired 0..218 attempted panel is healthy may Phase A resume from
the next not-yet-attempted ordered candidate.

Continue the deterministic selection/replacement rules from Protocol 99 under
the same repaired runtime fingerprint until the required final roles are filled:

- blind primary: 16 runtime-qualified;
- blind alternates: 8 runtime-qualified;
- training-screen candidates: 96 runtime-qualified.

All post-218 candidates must use the identical repaired runtime fingerprint.

If another shared/integrity blocker appears, STOP immediately.

Candidate-specific failures may use the deterministic replacement rule already
frozen in Protocol 99.

---

## 7. Final Phase-A freeze

When counts are complete, generate final immutable manifests for:

- clean blind primary 16;
- clean blind alternates 8;
- clean training-screen candidates 96.

Every included row must come from the repaired single-runtime ledger.

Record manifest hashes and runtime fingerprint.

Pre-repair qualification rows remain historical evidence and MUST NOT be used
as final membership evidence.

---

## 8. Phase B remains blocked

Do NOT start H8/H16 calibration in this task.

After repaired Phase A completes, STOP for Supervisor review.

The Supervisor will separately decide whether Protocol 99 Phase B may begin.

---

## 9. Counters / forbidden actions

Required counters throughout this task:

- model_calls = 0
- target_model_reward_rollouts = 0
- optimizer_updates = 0
- critic_calls = 0
- teacher_forwards = 0
- formal_evaluation_trajectories = 0

Forbidden:

- Qwen/model inference;
- formal difficulty screening;
- H8/H16 model rollout;
- training/optimizer updates;
- critic/teacher;
- formal evaluation;
- blind-task model calls;
- canonical task/verifier/reward modification;
- deletion of historical evidence;
- killing unrelated existing processes;
- uncontrolled system/global package installation.

---

## 10. Deliverables

Create/commit/push:

1. `docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_REQUALIFICATION_RESULT.md`;
2. repaired-runtime fingerprint/manifest;
3. positive-control evidence;
4. new append-only repaired-runtime qualification ledger;
5. pre/post classification comparison for all first 86 attempted identities;
6. final Phase-A manifests if the deterministic pool completes;
7. helper scripts/configs required for the deterministic shared repair.

Report exactly one terminal status:

- `PHASE_A_REPAIRED_SINGLE_RUNTIME_COMPLETE`
- `REPAIRED_RUNTIME_POSITIVE_CONTROL_FAILED`
- `REPAIRED_PANEL_REQUALIFICATION_BLOCKED`
- `PHASE_A_REPAIRED_STREAM_BLOCKED`
- `CLEAN_POOL_RUNTIME_QUALIFICATION_INCOMPLETE`

Then STOP.
