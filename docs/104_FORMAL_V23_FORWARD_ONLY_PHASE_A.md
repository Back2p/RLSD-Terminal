# Formal v2.3 — Streamlined r2 Qualification and Forward-Only Clean-Pool Completion

Date: 2026-09-22

## Supervisor correction

This protocol supersedes the mandatory full-panel replay requirement in
Protocol 103.

The previous plan was intentionally conservative, but it is unnecessarily
expensive for the actual scientific purpose of Phase A.

Phase A is a **task qualification/filtering stage**, not a model-outcome
experiment. The correct objective is:

> identify enough reproducible, verifier-valid tasks for blind and
> training-screen pools, then move forward deterministically.

We do NOT need to repeatedly rescue or replay every historical candidate.

Accepted evidence:

- r1 anomaly triage commit: `e834838`
- 81 candidates already have successful model-free qualification evidence;
- 3 candidates are stable task-specific failures and may be excluded;
- two transient external-verifier blockers later passed 3/3 identical r1
  reprobes;
- the r1 verifier still performed dynamic CPython download, so a small r2
  fully-offline runtime repair is still scientifically useful.

No target-model/Qwen outcome has been observed.

---

## 1. What changes from Protocol 103

DO NOT:

- replay all 86 historical candidates again;
- require 83/86 under one new runtime before continuing;
- re-run the three stable task-specific failures.

Instead:

1. make the verifier dependency path fully offline in r2;
2. validate r2 on a small fixed model-free gate;
3. resolve only the two previously transient blind blockers under r2;
4. preserve the 81 historical qualified candidates as valid task-quality
   evidence;
5. exclude the three stable task-specific failures;
6. continue forward from ordered_index 219 using r2;
7. replace failures deterministically until the required pool counts are
   filled.

Qualification runtime version is provenance metadata. It is not the scientific
independent variable of the later model experiment. All later formal model
rollouts will use one separately frozen runtime contract.

---

## 2. Minimal r2 runtime repair

Keep the r2 objective from Protocol 103:

- no verifier-time Python download;
- no public-network dependency fetch during qualification;
- frozen CPython 3.12 managed-Python tree;
- `UV_OFFLINE=1`;
- `UV_PYTHON_DOWNLOADS=never`;
- immutable dependency seed;
- fresh attempt-local writable uv cache;
- task-declared verifier timeout;
- fail-closed apt-get shim.

Do not modify canonical task/verifier/reference-solution bytes.

Freeze r2 runtime/relay/bundle manifests and hashes.

---

## 3. Small fixed r2 validation gate

Run exactly one fresh r2 qualification on each of these five tasks:

- ordered_index 137 — `task_000000_bd9b4fcf`
- ordered_index 151 — `task_000000_ae44ef80`
- ordered_index 218 — `task_000000_cfe02312`
- the lowest-ordered previously qualified candidate
- the highest-ordered previously qualified candidate before 218

Required for all five:

- pristine reward = 0;
- reference solution succeeds;
- final reward = 1;
- reset/teardown PASS;
- zero verifier-time `Downloading`;
- zero public-network dependency fetch;
- correct task-declared timeout.

If 5/5 pass, r2 is accepted for **forward qualification use**.

If any fails for shared/runtime reasons, STOP with:

`R2_FORWARD_RUNTIME_GATE_FAILED`

Do not expand into a full historical replay.

---

## 4. Treatment of existing 86 candidates

### 4.1 Preserve the 81 previously qualified rows

The 81 r1 `RUNTIME_QUALIFIED` rows remain valid task-quality evidence.

Do not replay them.

Their provenance must remain explicit:

- qualification runtime = r1
- task/source/SIF/verifier hashes preserved

The final pool manifest may contain qualification evidence from r1 and r2,
provided:

- task identity is unchanged;
- no target-model outcome was used for selection;
- later formal model experiments use one separately frozen runtime.

### 4.2 Three stable task-specific failures

Exclude permanently from the clean pool:

- index 191 — `task_000000_17347837`
- index 206 — `task_000000_8ee6f46a`
- index 217 — `task_000000_da7d6415`

No more retries.

Use deterministic replacements.

### 4.3 Two transient blind blockers

For indices 137 and 151:

- if their one r2 validation-gate qualification passes, treat them as
  `RUNTIME_QUALIFIED_WITH_TRANSIENT_R1_HISTORY`;
- preserve the original r1 blocker and 3/3 r1 reprobe evidence;
- do not hide that history.

If either fails again under r2 for a shared/runtime reason, exclude it from the
clean pool and promote/replace deterministically; do not keep debugging that
individual candidate inside Phase A.

---

## 5. Forward-only qualification policy from index 219

Continue from ordered_index 219 using frozen r2.

For each new candidate:

### Case A — first attempt qualifies

Accept immediately.

No repeat required.

### Case B — task-specific deterministic failure

Exclude immediately and continue to the next deterministic candidate.

No repeat required unless the failure cannot be classified from logs.

### Case C — infrastructure / verifier-transport / lifecycle blocker

Use a bounded retry rule:

- at most 2 additional fresh attempts;
- same task/SIF;
- same r2 runtime/relay;
- fresh runtime root;
- fresh private uv cache.

Decision:

- if both retry attempts qualify: mark
  `RUNTIME_QUALIFIED_AFTER_TRANSIENT_INFRA_RETRY` and accept;
- otherwise: mark
  `EXCLUDED_UNSTABLE_RUNTIME_CANDIDATE` and move on.

Do not keep retrying beyond this rule.

### Case D — integrity/hash mismatch

STOP immediately.

Do not skip integrity failures.

---

## 6. Deterministic replacement

Continue strictly in ascending clean ordered_index.

Do not inspect target-model outcomes.

Fill exactly:

- blind primary: 16
- blind alternate: 8
- training-screen candidates: 96

Known exclusions and any new excluded candidates are replaced by the next
eligible candidate in order.

---

## 7. Final Phase-A acceptance rule

Phase A completes when all required pool counts are filled and every included
task has:

- canonical source/task identity;
- source/SIF/verifier hashes;
- a valid model-free qualification status;
- qualification provenance/runtime version;
- no target-model exposure.

Allowed included qualification statuses:

- `RUNTIME_QUALIFIED`
- `RUNTIME_QUALIFIED_WITH_TRANSIENT_R1_HISTORY`
- `RUNTIME_QUALIFIED_AFTER_TRANSIENT_INFRA_RETRY`

Excluded statuses must never enter final pools.

Final status:

`PHASE_A_CLEAN_POOL_COMPLETE_FORWARD_ONLY`

Then STOP.

---

## 8. What Phase A is not trying to prove

Phase A does NOT need to prove:

- every Endless task is runnable;
- every selected candidate passes under every historical runtime version;
- the runtime is mathematically deterministic;
- historical qualification results are byte-identical.

It only needs to construct enough clean, auditable, model-free-qualified tasks
without model-based cherry-picking.

The later H8/H16 and formal model experiments will have their own frozen
runtime contract.

---

## 9. Still forbidden

- Qwen/model inference;
- blind model calls;
- H8/H16;
- difficulty screening;
- training/optimizer;
- critic/teacher;
- formal evaluation;
- changing task/verifier/reference bytes;
- unlimited retries;
- deletion/cleanup;
- killing unrelated processes;
- system/global package mutation.

---

## 10. Deliverables

Create/commit/push:

1. `docs/104_FORMAL_V23_FORWARD_ONLY_PHASE_A_RESULT.md`
2. r2 minimal runtime/bundle manifests;
3. 5-task r2 validation-gate evidence;
4. append-only forward qualification ledger from index 219 onward;
5. final blind primary / blind alternate / training-screen manifests;
6. exclusion/retry ledger;
7. exact counters.

Then STOP for Supervisor review.
