# Formal v2.3 — r2 Fully-Offline Verifier Runtime Repair + Determinism Replay

Date: 2026-09-22

## Accepted evidence

Accepted r1 anomaly-triage commit:

`e834838`

Accepted aggregate status:

`R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED`

The r1 repair remains causally useful:

- index 218 was repaired;
- the fail-closed apt-get relay was selected correctly;
- the two original blocker tasks each passed 3/3 fresh r1 reprobes.

However, the diagnostic verifier stderr still showed:

`Downloading cpython-3.12.14-linux-x86_64-gnu (download) (32.6MiB)`

during successful r1 verifier runs.

Therefore r1 did not actually eliminate external dependency transport. The
canonical verifier command:

`uvx --python 3.12 --with pytest==8.4.1 pytest ...`

was still allowed to acquire a managed Python installation dynamically under
`/root/.local/share/uv/python`.

This is the leading causal explanation for the transient r1 blocker pattern.

The r2 objective is to remove **all verifier-time network dependency and
cross-task mutable uv state** while preserving canonical verifier semantics.

---

## 1. r2 scientific contract

r2 must preserve:

- canonical task source bytes;
- canonical `tests/test.sh`;
- canonical verifier Python tests;
- canonical reference solution;
- canonical SIF bytes;
- task-declared verifier timeout;
- r1 fail-closed apt-get semantics;
- r1 frozen curl/uv/uvx executable identity unless an explicitly documented
  wrapper change is required only to enforce offline behavior.

r2 may change only verifier dependency transport/state management.

No target-model call is authorized.

---

## 2. Freeze an r2 offline dependency bundle

Create a fresh project-owned r2 bundle. Do not mutate the r1 relay in place.

The bundle must contain and hash:

1. r1 apt-get shim;
2. r1 curl wrapper;
3. r1 `env`, `uv`, `uvx`, `uvx-real`;
4. an exact managed CPython installation satisfying `--python 3.12`;
5. the package/cache artifacts required for `pytest==8.4.1` and its resolved
   dependencies;
6. a canonical machine-readable manifest.

### 2.1 Managed Python

Freeze exactly:

`CPython 3.12.14 linux-x86_64-gnu`

or the exact managed-Python build demonstrated by the successful r1 verifier
evidence, if its more specific build identity can be recovered.

Preferred construction order:

1. reuse a preserved successful r1 managed-Python tree if an exact host-side
   copy exists and can be provenance-checked;
2. otherwise perform one bounded bootstrap acquisition into the new r2 bundle,
   pinned to Python 3.12.14 and platform, before the r2 bundle is frozen.

If bootstrap acquisition is needed:

- it is bundle construction only, not qualification;
- record exact command;
- record source/uv version;
- record every resulting file/tree hash;
- after bundle freeze, no qualification may depend on network.

The final managed-Python tree must have a canonical tree SHA256.

### 2.2 Offline uv state

Create an immutable `uv_cache_seed` containing all artifacts required by the
canonical command:

`uvx --python 3.12 --with pytest==8.4.1 pytest`

Before r2 qualification starts, prove this command can resolve and execute
with network disabled by configuration using only the frozen bundle.

Record:

- Python executable path and version;
- pytest version;
- uv version;
- uvx version;
- seed-cache tree hash;
- managed-Python tree hash.

---

## 3. Eliminate verifier-time network access

For every r2 verifier environment set and record:

- `UV_OFFLINE=1`
- `UV_PYTHON_DOWNLOADS=never`
- `UV_PYTHON_INSTALL_DIR=/root/.local/share/uv/python`
- `UV_CACHE_DIR=/root/.cache/uv`
- `HOME=/root`
- relay-first `PATH`

Bind the frozen managed-Python tree at:

`/root/.local/share/uv/python`

The verifier must not download Python, pytest, wheels, metadata, or any other
artifact.

Any verifier output indicating:

- `Downloading`;
- network fetch;
- missing offline artifact;
- attempted Python acquisition;

is an r2 infrastructure failure and must STOP the run.

Do not solve this by increasing timeouts.

---

## 4. Remove cross-task mutable uv-cache coupling

The r1 design used one shared uv cache. r2 must not allow one task's verifier
execution to mutate the dependency state seen by another task.

Create one immutable `uv_cache_seed`.

For each qualification attempt:

1. create a fresh task/attempt-specific writable uv cache derived from the
   same frozen seed;
2. use copy/reflink/snapshot semantics that preserve byte identity of the seed;
3. bind only that private attempt cache to `/root/.cache/uv`;
4. never bind the same writable uv cache into two distinct qualification
   attempts;
5. delete nothing after the run during this protocol; evidence roots remain.

Record for each attempt:

- seed hash;
- private-cache path;
- derivation method;
- pre-run cache hash/identity summary;
- post-run mutation summary.

The managed-Python bundle may be shared read-only because it is immutable.

---

## 5. r2 runtime/relay identity

Freeze new identities:

- `formal-v23-qualification-runtime-r2`
- `formal-v23-verifier-relay-r2`

Create manifests containing:

- source Git commit;
- all runtime script hashes;
- relay executable hashes;
- managed-Python tree hash;
- uv-cache-seed tree hash;
- environment contract;
- mount contract;
- timeout contract;
- offline/no-download policy;
- private-cache derivation policy.

No r2 qualification starts until both manifest hashes are frozen.

---

## 6. Static/regression gate

Before any task qualification:

- syntax/static checks PASS;
- all existing tests PASS;
- add tests proving:
  1. unsupported apt-get invocation fails closed;
  2. task-declared timeout is propagated;
  3. `UV_OFFLINE=1` is present;
  4. `UV_PYTHON_DOWNLOADS=never` is present;
  5. managed-Python install dir is bound from the frozen bundle;
  6. separate attempts receive distinct writable uv caches;
  7. no attempt can mutate the immutable seed;
  8. missing offline Python/package artifact fails rather than fetching it.

---

## 7. r2 determinism gate

Before replaying the full 86-row panel, execute the following fixed model-free
gate under r2.

### 7.1 Former blockers

For each of:

- ordered_index 137 — `task_000000_bd9b4fcf`
- ordered_index 151 — `task_000000_ae44ef80`

run exactly **5 fresh full qualifications**.

Each repetition uses:

- same canonical task/SIF;
- same frozen r2 runtime/relay manifests;
- fresh runtime root;
- fresh private uv cache derived from the same seed;
- task-declared timeout.

Required: 10/10 `RUNTIME_QUALIFIED`.

### 7.2 Representative prior-qualified panel

From the pre-r1 set of 82 qualified rows sorted by ordered_index, run the
predeclared ranks:

- 1
- 14
- 28
- 41
- 55
- 68
- 82

Also run index 218.

Required: 8/8 `RUNTIME_QUALIFIED`.

### 7.3 Offline invariants

Across all 18 gate qualifications:

- zero `Downloading` verifier events;
- zero public-network dependency fetches;
- zero shared-cache reuse across attempts;
- effective timeout equals task declaration;
- no unexplained lifecycle failure.

If any condition fails, STOP with:

`FORMAL_V23_R2_DETERMINISM_GATE_FAILED`

Do not replay the 86-row panel.

---

## 8. Full 86-row r2 single-runtime replay

If the 18-attempt r2 gate passes, replay all 86 historical Phase-A candidates
under one frozen r2 identity.

The three already-proven stable task-specific failures are:

- index 191 — `task_000000_17347837`
- index 206 — `task_000000_8ee6f46a`
- index 217 — `task_000000_da7d6415`

They must still be replayed.

### Acceptance condition

The full replay may proceed to continuation only if:

- exactly those three rows are non-qualified, with the same stable
  task-specific failure classes; and
- the remaining 83 rows are `RUNTIME_QUALIFIED`; and
- there is no external-verifier/shared-runtime/integrity blocker; and
- all 86 rows share identical r2 runtime/relay manifest hashes; and
- no verifier-time `Downloading` or network dependency event occurs.

If any additional row is non-qualified or any failure class changes, STOP with:

`FORMAL_V23_R2_SINGLE_RUNTIME_REPLAY_BLOCKED`

Do not retry failed rows to convert the formal replay.

---

## 9. Conditional Phase-A continuation

Only after the full 86-row r2 replay satisfies Section 8 may qualification
continue from ordered_index 219.

Use the exact same r2 runtime/relay and Protocol-99 deterministic replacement
rules.

Known stable exclusions at 191, 206, and 217 may now be treated as
candidate-specific failures for deterministic replacement accounting.

For every new task:

- task-specific reproducible failure -> record and continue replacement;
- shared/runtime/integrity blocker -> STOP immediately;
- no target-model call.

Continue until exactly:

- 16 qualified blind primary;
- 8 qualified blind alternates;
- 96 qualified training-screen candidates.

---

## 10. Final Phase-A freeze

If counts complete, freeze final manifests containing:

- task identity/order;
- source/SIF/verifier hashes;
- r2 runtime-manifest SHA256;
- r2 relay-manifest SHA256;
- managed-Python tree SHA256;
- uv-cache-seed SHA256;
- task-declared/effective timeout;
- qualification status;
- replacement provenance.

All final included tasks must have r2 evidence.

Then emit:

`PHASE_A_SINGLE_RUNTIME_COMPLETE_R2`

and STOP.

Do not start H8/H16 or any model screening.

---

## 11. Forbidden

- Qwen/model inference;
- blind model calls;
- H8/H16;
- difficulty screening;
- optimizer/training;
- critic/teacher;
- evaluation;
- changing task/verifier/reference bytes;
- increasing timeout beyond task declaration;
- public-network dependency access during qualification;
- sharing one writable uv cache across attempts;
- deleting old evidence;
- killing unrelated processes;
- modifying system/global packages.

---

## 12. Deliverables

Create/commit/push:

1. `docs/103_FORMAL_V23_R2_OFFLINE_RUNTIME_RESULT.md`
2. r2 runtime manifest;
3. r2 relay/offline-bundle manifest;
4. managed-Python provenance/hash evidence;
5. uv-cache-seed provenance/hash evidence;
6. 18-attempt determinism-gate evidence;
7. full 86-row r2 replay ledger if gate passes;
8. final continuation/frozen manifests if Phase A completes;
9. compact network/offline invariant summary;
10. exact counters.

Then STOP for Supervisor review.
