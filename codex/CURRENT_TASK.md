# CURRENT TASK — Formal v2.1 Deterministic Materialization Phase 1: Ordered Universe + 12+2 Blind Freeze (NO MODEL)

> Canonical Supervisor instruction after `DEV_INTEGRATION_GATE_PASS` commit
> `1f4c03eeaa8a5dfa2b5617fb74598bc05a0d2cac`.
>
> The preregistration is frozen at
> `1a21cd6dd43c6941f709a9cc71aaad932713400b`.
>
> This task begins Formal-v2.1 confirmatory materialization.
> It must:
>
> 1. freeze the complete deterministic candidate ordering **before any candidate build outcome**;
> 2. structurally qualify candidates sequentially in that frozen order;
> 3. freeze exactly the first 12 structurally-qualified identities as blind primary and the next 2 as blind alternates;
> 4. STOP before any non-DEV Qwen/model rollout.
>
> No training-screen candidate window is selected in this task.

---

# 1. Frozen scientific inputs

TermiGen source:

`ucsb-mlsec/terminal-bench-env@03bddac74ada2fa344df0e93b4a3ace2034294d1`

Raw metadata-complete pool:
- total = 3566
- DEV-only permanent exclusions = 12
- preregistered untouched raw pool = 3554

Ordering salt:

`formal-v21-termigen-confirmatory-v1`

Frozen order key:

```text
SHA256(
  "formal-v21-termigen-confirmatory-v1\n"
  + source_commit + "\n"
  + task_id + "\n"
  + task_tree_sha256
)
```

Sort:
1. order_key ascending
2. task_id ascending tie-break

Frozen formal implementation baseline:
- project commit: `1f4c03eeaa8a5dfa2b5617fb74598bc05a0d2cac`
- verifier-isolated `TermiGenSifEnv`
- `TermiGenSkyRLEnv` exists but **must not be used for model inference in this task**

Validated Apptainer invocation:
`--ignore-subuid --fakeroot`

Current server free-space reference:
approximately 534 GB; measure fresh before work.

---

# 2. Hard prohibitions

This task is **model-free**.

Absolutely NO:

- Qwen3-8B student rollout;
- any target-model reward screening;
- Hindsight critic;
- privileged teacher;
- guideline generation;
- optimizer construction/update;
- backward pass;
- training;
- formal evaluation;
- training-screen window selection;
- manual task substitution;
- task-specific Dockerfile/dependency/test repair;
- source/task/verifier semantic edits;
- non-frozen DEV reuse as confirmatory;
- touching the old dirty server checkout;
- sudo/global installation;
- server registry/GHCR/apt/pip network dependency;
- deleting prior scientific experiment assets.

Candidate names/content/build outcomes may not alter ordering.

---

# 3. Phase A — freeze candidate-universe implementation

Create project-owned tooling, preferably:

- `scripts/formal_v21_freeze_ordered_universe.py`
- `tools/termigen/build_formal_v21_candidate.sh`
- `tools/termigen/import_formal_v21_candidate.sh`
- `scripts/formal_v21_structural_qualify.py`

Reuse previously validated hashing/build/import/adapter code where possible.

## A1. Tree/hash definition

Use the same deterministic task-tree hashing convention already used by the TermiGen inventory/DEV-freeze evidence.

For every metadata-complete Harbor task record at the pinned source commit, record at minimum:

- task_id;
- full task_tree_sha256;
- instruction.md SHA256;
- task.toml SHA256;
- environment/Dockerfile SHA256;
- full tests-tree SHA256;
- tests/test.sh SHA256;
- computed order_key.

Do not use Dockerfile hash, test.sh hash, task name, or runtime family for deduplication.

## A2. Exclusions

Mechanically exclude:

1. all 12 exact task IDs in `termigen_dev_freeze.json`;
2. any exact full task-tree SHA collision with those 12 DEV tasks;
3. any exact task-ID or full task-tree collision with a previously excluded project identity if found in the project evidence.

Shared subfile hashes (for example identical `tests/test.sh`) are NOT identity collisions.

## A3. Duplicate full task-tree hashes

Before any candidate build, calculate duplicate groups among the remaining pool.

If there are **no** duplicate full task-tree hashes:
- proceed.

If any duplicate full task-tree hash maps to multiple task IDs:
- do NOT silently choose a keeper;
- STOP `BLOCKED_ORDERING_AMBIGUITY`;
- commit the duplicate-group evidence;
- no candidate build may have started.

The preregistration did not specify a duplicate keeper tie-break, so this must fail closed rather than invent an outcome-dependent rule.

---

# 4. Phase B — PRE-BUILD ordered-universe freeze commit

Before building **any** Formal-v2.1 candidate image, create:

`docs/evidence/formal_v21/formal_v21_ordered_universe.json`

It must contain the full ordered candidate universe after exclusions.

Also create:

`docs/62_FORMAL_V21_ORDERED_UNIVERSE_AND_BLIND_MATERIALIZATION.md`

Initially record the pre-build freeze section.

The ordered-universe JSON must include:

- schema version;
- source commit;
- source inventory/hash algorithm identity;
- raw metadata-complete count;
- DEV exclusion count;
- global collision exclusion count;
- remaining count;
- duplicate-tree-group count;
- ordering salt;
- exact order-key formula;
- every ordered candidate with index and hashes;
- assertion:
  `candidate_builds_started=false`;
- assertion:
  `target_model_rollouts=0`.

**Commit and push this ordered universe before the first candidate build.**

Record:
- Git commit SHA;
- file SHA256;
- candidate count.

This pre-build commit is a hard scientific gate.

If GitHub push cannot be completed from the authenticated local checkout:
- STOP before any build.
- Do not rely only on an unpushed local file.

Server code sync may continue via complete Git bundle -> separate project-owned checkout.

---

# 5. Phase C — generic Formal-v2.1 candidate build/export

Process candidates strictly in frozen ordered-universe order, one at a time.

Local Mac is the build host.

For candidate index `i`:

1. verify source HEAD exactly equals pinned TermiGen commit;
2. recompute candidate full tree/Dockerfile/instruction/tests hashes;
3. require exact equality to ordered-universe manifest;
4. build unchanged Dockerfile as `linux/amd64`;
5. no task-specific build args or package edits;
6. internal Docker repository tag may be normalized to lowercase only;
7. inspect final image OS/arch;
8. export Docker archive + compact immutable manifest;
9. recompute archive SHA256/bytes.

Allowed local internet use:
- Docker base image/dependency acquisition required by the unchanged Dockerfile.

Forbidden:
- editing Dockerfile when a build fails;
- retrying with alternative dependency versions;
- choosing another candidate manually.

A build failure is a structural failure; record and continue to the next frozen index.

Do not build candidates in parallel.

---

# 6. Phase D — relay + offline server SIF import

For every successful local image build:

1. relay archive + manifest unchanged to a project-owned Formal-v2.1 scratch path, e.g.

`/mnt/data/ywj/formal_v21/materialization/relay/<order-index>_<task-id>/`

2. recompute server archive SHA256/bytes;
3. require exact local/server match;
4. build SIF using the validated project-owned Apptainer path and:

`--ignore-subuid --fakeroot`

5. NO server network;
6. record SIF SHA256/bytes.

Use a separate project-owned Git-bundle checkout based on the ordered-universe freeze commit.
Never modify the old dirty checkout.

An import failure is a structural failure.
Do not patch it task-specifically.

---

# 7. Phase E — model-free structural qualification

Use the verifier-isolated adapter from the frozen formal implementation.

A candidate becomes `STRUCTURALLY_QUALIFIED` only if **all** checks pass.

## E1. Student-phase isolation

Fresh episode:

```bash
test ! -e /tests/test.sh
test ! -e /logs/verifier/reward.txt
```

Require rc=0.

No verifier file may be visible before `verify()`.

## E2. Pristine verifier episode

Use a fresh episode with no task-solving action.

Call isolated `verify()` immediately.

Require:
- verifier runnable;
- numeric reward;
- exact reward = `0`.

This is the formal pristine-unsolved check.

If reward=1:
- classify `PRISTINE_ALREADY_SOLVED_OR_LEAKY`;
- candidate is NOT structurally qualified.

Do not inspect model behavior because no model is allowed.

## E3. Persistent-state episode

Use another fresh episode.

Turn 1:
```bash
printf 'formal-v21-structural-smoke\n' > /tmp/formal_v21_structural_marker
```

Turn 2:
```bash
test -f /tmp/formal_v21_structural_marker && cat /tmp/formal_v21_structural_marker
```

Require persistence.

Do not solve the task.

Run isolated verifier against the same episode state and require numeric reward.
The neutral marker should not be treated as a task solution; record actual reward.

After verify:
- `step()` must fail closed.

Teardown:
- zero candidate-owned instances.

## E4. Fresh reset

Fresh episode:

```bash
test ! -e /tmp/formal_v21_structural_marker &&
test ! -e /tests/test.sh &&
test ! -e /logs/verifier/reward.txt
```

Require rc=0.

Close cleanly.

## E5. Qualification criteria

PASS only if:

- source/artifact hashes exact;
- linux/amd64 image build PASS;
- archive integrity PASS;
- offline SIF import PASS;
- student verifier isolation PASS;
- pristine verifier reward=0;
- persistent state PASS;
- same-episode verifier runnable;
- post-verify step blocked;
- reset isolation PASS;
- teardown instances=0.

No target model involved.

---

# 8. Phase F — sequential blind reservation

Continue frozen order until exactly 14 candidates have status
`STRUCTURALLY_QUALIFIED`.

Reservation is automatic:

- qualified #1 through #12 -> `BLIND_PRIMARY`
- qualified #13 through #14 -> `BLIND_ALTERNATE`

Structural failures remain permanently recorded with:
- order index;
- task identity/hashes;
- failure stage;
- normalized failure class;
- compact log SHA256.

Do not let failure count/category influence selection beyond the preregistered
"first structurally-qualified in frozen order" rule.

If the entire ordered universe is exhausted before 14 qualifiers:
`BLOCKED_BLIND_POOL`.

---

# 9. Phase G — blind manifest freeze

Once qualified #14 completes:

STOP all candidate processing.

Do not build candidate #next for the training screen window.

Create:

`docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json`

Include:

- ordered-universe commit/hash;
- exact structural qualification code/tool hashes;
- materialization start/end timestamps;
- attempted candidate count;
- structural pass/failure count and failure breakdown;
- 12 blind-primary identities;
- 2 alternate identities;
- per blind identity:
  - frozen order index;
  - task ID/tree hash;
  - instruction/task.toml/Dockerfile/tests hashes;
  - archive hash/bytes;
  - SIF hash/bytes;
  - pristine verifier result;
  - isolation/persistence/reset/teardown evidence hashes;
- assertion:
  `target_model_rollouts_before_blind_freeze=0`;
- assertion:
  `blind_model_screening=0`;
- assertion:
  `blind_guidelines_generated=0`.

Commit and push the blind manifest.

Only after this commit exists is Formal-v2.1 allowed to later define the training-screen window.

---

# 10. Storage policy during this task

Measure server free bytes before each new candidate import.

Emergency floor:
`60,000,000,000` bytes.

Retain:
- SIFs for the final 12 primary + 2 alternate blind tasks;
- compact manifests/evidence/log hashes.

For candidates that fail structural qualification:
- current-task relay archives/SIFs are cleanup-eligible only after failure identity, hashes, stage, and regeneration provenance are sealed.
- these are not prior scientific assets.

For blind-qualified candidates:
- retain SIF;
- relay archive may be deleted after:
  - server archive hash matched local manifest;
  - SIF import succeeded;
  - SIF SHA/bytes recorded;
  - structural evidence sealed.

Local Docker candidate images and exported archives may be removed after corresponding server/evidence verification to avoid exhausting the Mac.

Never delete:
- Task16/Formal-v1/Formal-v2/fourway/historical results;
- DEV canary/breadth scientific evidence;
- final blind SIFs.

Do not perform broad/global cleanup.

---

# 11. Evidence/report

Complete append-only:

`docs/62_FORMAL_V21_ORDERED_UNIVERSE_AND_BLIND_MATERIALIZATION.md`

Create:

- `docs/evidence/formal_v21/formal_v21_ordered_universe.json`
- `docs/evidence/formal_v21/formal_v21_structural_qualification_ledger.jsonl`
- `docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json`

Do not commit large archives/SIFs.

Report clearly:

### Pre-build freeze
- ordered-universe commit/hash;
- candidate count;
- duplicate-tree groups;
- exclusions.

### Structural attrition
- attempted;
- built;
- imported;
- pristine reward0;
- fully structurally qualified;
- failure counts by frozen stage.

### Blind freeze
- 12 primary + 2 alternates;
- exact manifest hash/commit;
- no model outcome before freeze.

### Still not started
- training-screen window selection;
- Qwen screening;
- guidelines;
- optimizer/training;
- evaluation.

---

# 12. Allowed final statuses

Return exactly one:

### `BLIND_SET_FROZEN`

Only if:
- pre-build ordered universe was committed/pushed;
- no ordering ambiguity;
- 14 structural qualifiers obtained in frozen order;
- 12+2 blind manifest committed/pushed;
- zero non-DEV target-model rollouts;
- zero model screening/training/evaluation.

### `BLOCKED_ORDERING_AMBIGUITY`

Duplicate full task-tree identities make keeper selection under-specified.
Must occur before any build.

### `BLOCKED_BLIND_POOL`

Frozen universe exhausted without 14 structural qualifiers.

### `BLOCKED_STORAGE_GATE`

Cannot continue safely under preregistered storage constraints.

### `BLOCKED_ENGINEERING_GATE`

Unexpected generic integrity/tooling/source/Git synchronization failure that
cannot be handled without changing the frozen procedure.

---

# 13. Supervisor stop condition

Even on `BLIND_SET_FROZEN`, STOP.

Do NOT:

- select the 48 training-screen candidates;
- build the first post-blind candidate for screening purposes;
- run Qwen on any non-DEV task;
- create Formal-v2.1 privileged guidelines;
- run Hindsight/teacher on Formal-v2.1 tasks;
- construct optimizer;
- train;
- evaluate blind tasks.

The next Supervisor task will freeze the **next 48 structurally-qualified training-screen window** before any screening reward is observed.

---

# 14. Completion format

```text
Formal v2.1 ordered universe + blind materialization complete.

Commit: <sha>
Overall: BLIND_SET_FROZEN / BLOCKED_ORDERING_AMBIGUITY / BLOCKED_BLIND_POOL / BLOCKED_STORAGE_GATE / BLOCKED_ENGINEERING_GATE
Source commit: 03bddac74ada2fa344df0e93b4a3ace2034294d1
Raw untouched pool: 3554
Ordered-universe candidates after frozen exclusions/dedup: ...
Ordered-universe PRE-BUILD commit: ...
Duplicate full-tree groups: ...
Candidates structurally attempted: ...
Local linux/amd64 builds PASS: ...
Offline SIF imports PASS: ...
Pristine reward=0 PASS: ...
Fully structurally qualified: ...
Blind primary frozen: 12
Blind alternates frozen: 2
Blind manifest commit: ...
Non-DEV Qwen rollouts before blind freeze: 0
Training-screen window selected: NO
Optimizer updates: 0
Formal evaluation trajectories: 0
Files deleted from prior experiments: NONE
Server free before: ...
Server free after: ...
Report: docs/62_FORMAL_V21_ORDERED_UNIVERSE_AND_BLIND_MATERIALIZATION.md
Blind manifest: docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json
```
