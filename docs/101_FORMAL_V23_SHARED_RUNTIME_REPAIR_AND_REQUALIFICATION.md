# Formal v2.3 — Shared Runtime Repair, Single-Runtime Requalification, and Phase-A Resume

Date: 2026-09-21

## Supervisor decision

Reviewed blocker triage:

- triage commit: `fa8c059f6d8efe9c95368cd28f100056896a7e2d`
- classification: `SHARED_RUNTIME_RELAY_OMISSION`
- blocked candidate: ordered_index 218, `task_000000_cfe02312`
- previous partial ledger: 86 rows
  - 82 `RUNTIME_QUALIFIED`
  - 3 candidate-specific failures
  - 1 shared-runtime blocker
- ordered_index 219+ untouched
- all model/training/evaluation counters remain zero

Supervisor accepts the classification.

The blocker is not a task-specific failure. The clean-pool stream must use one
consistent repaired runtime before final manifest freeze.

This protocol authorizes:

1. a minimal shared relay/runtime repair;
2. a model-free repair preflight;
3. requalification of all 86 previously attempted candidates under the same
   repaired runtime;
4. deterministic Phase-A continuation from ordered_index 219 only if the
   requalification consistency gate passes;
5. completion/freeze of Phase A;
6. DEV-only H8-vs-H16 calibration from Protocol 99 only after Phase A fully
   completes under the repaired runtime.

It does NOT authorize formal difficulty screening or training.

---

## 1. Repair scope

Two shared contract defects must be addressed.

### 1.1 Verifier dependency transport

The canonical verifier script shared by the first 86 candidates executes:

```bash
apt-get update
apt-get install -y curl
curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh
source "$HOME/.local/bin/env"
uvx --python 3.12 --with pytest==8.4.1 pytest /tests/test_final_state.py -v
```

The existing project-owned relay already provides the accepted user-space
`curl`, `uv`, `uvx`, `env`, and uv cache, but it does not deterministically
satisfy the preceding APT commands.

The repaired runtime MUST make this dependency path deterministic without
modifying canonical task/verifier bytes.

Allowed implementation choices are limited to a project-owned, local,
reproducible relay mechanism, for example:

- a fail-closed relay-side `apt-get` shim that recognizes only the exact
  canonical operations needed to establish the already-relayed `curl`
  dependency; or
- an equivalent local/offline APT mechanism with frozen artifacts.

Requirements:

- no public-network dependency is permitted for qualification;
- no canonical task source, `tests/test.sh`, reward logic, or reference
  solution may change;
- any shim MUST fail closed on unrecognized APT commands/options;
- the repair MUST NOT pretend arbitrary packages are installed;
- if using a shim for `apt-get install ... curl`, it must verify that the
  relay-provided `curl` implementation required by the canonical script is
  present/executable before returning success;
- all repair files and policy code must be hashed and included in a runtime
  manifest.

Do not broaden the repair to dependencies not observed or required by the
frozen verifier contract.

### 1.2 Verifier timeout contract

The shared qualifier must stop overriding a task-declared verifier timeout
with a shorter fixed value.

Repair policy:

- if `task.toml` declares `verifier.timeout_sec`, use that value as the
  effective verifier timeout;
- record both declared and effective timeout in machine evidence;
- only use the historical qualifier default when the canonical task has no
  declared verifier timeout;
- do not change unrelated timeouts.

For index 218 the expected declared/effective value is 300 seconds, not 240.

---

## 2. Freeze a repaired runtime identity before replay

Before any requalification, create a runtime manifest that records at minimum:

- repository commit;
- qualifier code SHA256;
- dependency relay root/path identity;
- deterministic relay manifest/tree hash;
- hashes of relay `apt-get`/curl/env/uv/uvx components used;
- uv-cache manifest hash or equivalent deterministic inventory;
- bind contract;
- HOME/PATH contract;
- timeout-policy code hash;
- source commit and dataset revision;
- Apptainer binary/version;
- relevant environment variables.

Assign one immutable runtime ID, e.g. `formal_v23_qualification_runtime_r1`.

The same runtime ID/hashes must be used for all replayed and subsequent Phase-A
qualification rows.

Do not overwrite the pre-repair raw ledger. Repaired evidence must be
append-only in a distinct ledger/root or explicitly versioned namespace.

---

## 3. Model-free repair preflight

Before replaying the full 86-row panel, run a deterministic four-task preflight.

Select:

1. index 218 blocker task;
2. the lowest-ordered previously `RUNTIME_QUALIFIED` task;
3. the median-ordered previously `RUNTIME_QUALIFIED` task, using lower median
   for an even count;
4. the highest-ordered previously `RUNTIME_QUALIFIED` task.

Selection is based only on the frozen pre-repair ledger, never on new outcomes.

For each require:

- canonical source/hash match;
- pristine verifier runnable and final reward = 0;
- official reference solution return code = 0;
- final verifier reward = 1;
- no verifier dependency transport fallback to public network;
- effective verifier timeout matches canonical task declaration when present;
- reset/teardown PASS.

Require 4/4.

If <4/4, STOP with:

`SHARED_RUNTIME_REPAIR_PREFLIGHT_FAILED`

No ordered-stream continuation is authorized.

---

## 4. Single-runtime requalification of all 86 attempted candidates

If the 4/4 preflight passes, replay all 86 previously attempted candidates
under the exact repaired runtime ID.

This includes:

- all 82 previously qualified candidates;
- all 3 previously candidate-specific failures;
- index 218.

Do not reuse pre-repair qualification status as final evidence.

### Required consistency gate

The repaired 86-row replay may proceed to stream continuation only if all are
true:

1. all 82 previously `RUNTIME_QUALIFIED` candidates are again
   `RUNTIME_QUALIFIED`;
2. index 218 becomes `RUNTIME_QUALIFIED`;
3. the 3 prior candidate-specific failures reproduce the same task-specific
   failure class/root-cause category under the repaired runtime;
4. no new shared-runtime/integrity blocker appears;
5. all 86 rows carry the same repaired runtime ID/hash set;
6. model/Qwen/training/evaluation counters remain zero.

If any of the 82 regress, STOP with:

`REPAIRED_RUNTIME_REQUALIFICATION_REGRESSION`

If index 218 remains blocked/fails unexpectedly, STOP with:

`INDEX218_REPAIR_NOT_VALIDATED`

If any of the three historical candidate-specific failures changes class
(including becoming qualified), STOP with:

`CANDIDATE_FAILURE_CLASSIFICATION_CHANGED_AFTER_REPAIR`

Do not silently reinterpret old failure classifications.

---

## 5. Phase-A deterministic resume

Only after the consistency gate passes may the Phase-A ordered stream resume
from ordered_index 219.

Use exactly the repaired runtime identity frozen above.

Continue Protocol-99 deterministic selection/replacement rules until final
model-free manifests contain exactly:

- blind primary: 16 qualified;
- blind alternate: 8 qualified;
- training-screen candidates: 96 qualified.

Rules remain:

- blind identities receive zero Qwen calls;
- training-screen identities receive zero Qwen calls in Phase A;
- candidate-specific failures are replaced only via the predeclared ascending
  ordered-index stream;
- any new non-task-specific runtime/integrity blocker triggers immediate STOP;
- no outcome-adaptive task choice.

At completion, freeze final manifest hashes and include the repaired runtime ID
in every record.

---

## 6. Phase-B H8 vs H16 authorization after Phase A only

If and only if Phase A completes and final manifests freeze successfully, the
DEV-only H8-vs-H16 calibration from Protocol 99 is authorized under the same
repaired relay/runtime contract.

Before Qwen calls:

- rerun 10/10 DEV positive controls under the repaired runtime;
- require pristine reward=0, reference final reward=1, reset/teardown PASS.

If 10/10 passes, the previously frozen schedule remains:

- 10 DEV-only tasks;
- H8 vs H16;
- 8 paired rollout slots per task;
- exactly 160 Qwen3-8B DEV trajectories;
- paired seeds 62000..62079;
- only horizon differs;
- no adaptive resampling.

All generation/model settings remain as frozen in Protocol 99.

If the DEV positive-control gate fails, make zero Qwen calls and STOP.

Even if H16 is supported, formal difficulty screening remains unauthorized.

---

## 7. Tests required for the shared repair

Before server replay, add/execute regression coverage for at least:

1. exact supported APT dependency path succeeds deterministically;
2. unknown APT package/command fails closed;
3. canonical curl/Astral relay path remains functional;
4. verifier timeout uses task-declared 300 seconds for index 218;
5. missing declared timeout falls back to the historical default;
6. task/verifier/reference bytes remain unchanged;
7. runtime-manifest hashing is deterministic.

Record test command, count, and result.

---

## 8. Forbidden

- modifying canonical task source or verifier semantics;
- using live public network as a hidden dependency during qualification;
- continuing 219+ before repaired 86-row consistency gate passes;
- Qwen calls before Phase A completes and DEV positive control passes;
- formal training-screen Qwen screening;
- blind-task Qwen calls;
- GRPO/Hindsight/Hierarchical training;
- optimizer updates;
- critic/teacher;
- privileged guideline;
- formal evaluation;
- deletion of old ledgers/SIFs/checkpoints;
- killing unrelated or historical Apptainer/AgentWorld/apt/build processes;
- system/global package installation.

---

## 9. Required deliverables

Create/commit/push:

1. `docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_RESULT.md`
2. repaired runtime manifest JSON under `docs/evidence/formal_v23/`
3. four-task repair preflight evidence;
4. 86-row repaired requalification summary/evidence;
5. final Phase-A qualification/frozen manifest evidence if continuation succeeds;
6. H8/H16 DEV result evidence if Phase B is reached;
7. regression-test evidence;
8. deterministic helper/runtime changes required by the repair.

The report must clearly separate:

- pre-repair historical observations;
- repaired-runtime requalification;
- Phase-A continuation;
- Phase-B DEV calibration, if reached.

Then STOP.

Formal Qwen difficulty screening and all training remain unauthorized pending
Supervisor review.
