# Formal v2.3 — Clean-Pool Qualification + DEV H8/H16 Calibration

Date: 2026-09-21

## Supervisor decision

Reviewed inputs:

- clean-pool rebuild commit: `336df6a77f432f04fa8a4bec27a04c653ff90dc4`
- live read-only storage audit commit: `20cd21b108ceadb3a7dc73ee58d1d4cbe7c5db48`
- parent runtime repair: `e0d67d24a43fc3ea01de5da78ba77996a1038c68`

Supervisor review result:

`CLEAN_POOL_REBUILD_PROTOCOL_GATE_PASS`

The clean-pool proposal is accepted as the basis for the next gate because:

- selection is deterministic and model-free;
- old invalidated rewards were not used for task selection;
- blind identities precede the training-screen window;
- historical/exposed identities are conservatively excluded from the clean formal stream;
- no Qwen/training/critic/teacher/evaluation call was made during rebuild;
- current server inventory is available and no GPU/model workload is running.

The 47 old Apptainer processes are NOT authorized for termination in this task.
They are a read-only attribution item only and are not a blocker unless they
conflict with the runtime roots / instance namespace required below.

This protocol authorizes two bounded activities:

1. model-free runtime qualification and deterministic freezing of the new clean blind/training-screen candidate manifests;
2. a paired DEV-only Qwen3-8B H8-vs-H16 horizon calibration on already-exposed DEV identities.

It does NOT authorize formal difficulty screening or training.

---

## 1. Historical boundary remains frozen

The previous 144 Formal-v2.2 Qwen screening outcomes remain permanently:

`INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`

The remaining 624 old screening keys remain:

`NOT_RESUMED`

Do not revive, overwrite, pool, or use either set as formal difficulty evidence.

Do not reuse the old Formal-v2.2 screening runner/path unless it is the repaired
relay-backed path established by the positive-control repair.

---

## 2. Clean selection basis

Use the committed clean-pool evidence from commit `336df6a...`.

Frozen ordered-universe basis:

- dataset: `obiwan96/endless-terminals`
- dataset revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- ordered-universe SHA256:
  `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2e2a7281c34cc1dfc`
- conservative historical-boundary exclusion remains in force.

Initial clean roles are frozen BEFORE any new model outcome:

- blind primary proposal: ordered_index 133..148 (16 tasks)
- blind alternate proposal: ordered_index 149..156 (8 tasks)
- training-screen proposal: ordered_index 157..252 (96 tasks)

No Qwen call may ever be made on the blind primary/alternate identities in this
task.

---

## 3. Phase A — model-free runtime qualification

### 3.1 Qualification contract

For every selected blind/training candidate, record task/source/SIF/test/reference
hashes where available and run the repaired model-free runtime qualification.

Required per task:

1. required source files present;
2. SIF/materialization succeeds;
3. pristine verifier runs and final reward = 0;
4. official reference solution returns successfully;
5. final verifier reward = 1;
6. reset/teardown passes;
7. no unexplained dependency-relay/runtime failure.

No Qwen inference is permitted in Phase A.

### 3.2 Deterministic replacement rule

Runtime qualification failures are infrastructure/task-contract evidence, not
model difficulty outcomes. Replacement is therefore allowed only by this
predeclared deterministic rule.

Blind:

- qualify the frozen 16 primary + 8 alternate identities first;
- if a blind primary fails qualification, promote the lowest-ordered qualified
  alternate;
- replenish the alternate reserve from the clean ordered stream beginning at
  the first eligible candidate after ordered_index 252;
- scan strictly in ascending clean ordered_index;
- do not inspect any model outcome because none is authorized.

Training:

- qualify ordered_index 157..252;
- for each failed training candidate, continue the same replacement stream
  after any blind-reserve replenishment;
- scan ascending clean ordered_index until exactly 96 runtime-qualified
  training-screen candidates exist.

Any candidate assigned to blind may not also be assigned to training.

If the deterministic replacement stream cannot produce:

- 16 qualified blind primary,
- 8 qualified blind alternates,
- 96 qualified training-screen candidates,

STOP with:

`CLEAN_POOL_RUNTIME_QUALIFICATION_INCOMPLETE`

### 3.3 Freeze artifacts

If Phase A succeeds, create immutable machine-readable manifests for:

- final blind primary 16;
- final blind alternates 8;
- final training-screen candidates 96.

Record:

- task IDs;
- ordered indices;
- all available source/task/SIF/verifier hashes;
- qualification evidence;
- selection/replacement provenance;
- manifest SHA256.

After freeze, blind membership may not be changed based on later Qwen outcomes.

---

## 4. Pre-model stale-process safety check

Before Phase B model inference, perform a READ-ONLY attribution of the 47
previously observed old Apptainer processes.

Record enough command/root/instance ownership information to determine whether
they collide with:

- the DEV calibration runtime roots;
- instance names;
- mounts;
- ports;
- Ray/vLLM resources.

Do NOT kill, stop, signal, or modify any existing process.

If a collision cannot be avoided without process mutation, STOP Phase B with:

`DEV_H8_H16_INFRA_COLLISION_BLOCKED`

Unique new instance/runtime names may be used when they do not change the
scientific environment semantics.

---

## 5. Phase B — DEV-only H8 vs H16 calibration

### 5.1 DEV identities

Use exactly the 10 already-exposed, runtime-qualified tasks in:

`docs/evidence/formal_v22/meeting_108_109_clean_pool/formal_v22_dev_manifest_proposal.json`

Do not use the excluded verifier-failure task.

These DEV identities remain permanently excluded from clean formal train/eval.

### 5.2 Positive-control gate

Before any Qwen call, rerun the repaired model-free positive control on all 10
DEV tasks.

Require 10/10:

- pristine final reward = 0;
- official reference solution succeeds;
- final reward = 1;
- reset/teardown PASS.

If <10/10, STOP with:

`DEV_H8_H16_POSITIVE_CONTROL_FAILED`

and make zero Qwen calls.

### 5.3 Frozen paired rollout schedule

If the 10/10 gate passes:

- H8: `max_turns=8`
- H16: `max_turns=16`
- 10 tasks
- 8 rollout slots per task
- 2 horizons
- exactly 160 Qwen trajectories

Paired effective seeds:

`62000 + task_index * 8 + slot`

where:

- `task_index = 0..9` in manifest order;
- `slot = 0..7`.

Thus the 80 paired seed values are exactly `62000..62079`, and each seed is
used once in H8 and once in H16 for the same task/slot.

No adaptive resampling.

### 5.4 Frozen model/generation contract

Use the exact Qwen3-8B initialization and model artifact used by the repaired
Formal-v2.2 screening scaffold. Record model path/revision/hash.

Hold all previous Formal-v2.2 generation/runtime settings fixed except horizon:

- Qwen3-8B;
- Thinking ON;
- per-turn max generation = 4096;
- max input length = 36608;
- model context length = 40960;
- temperature = 0.7;
- top_p = 0.95;
- min_p = 0;
- top_k = -1;
- stop strings: `</command>`, `</action>`;
- same prompt/action contract;
- same parser;
- same timeout semantics;
- same repaired dependency relay;
- same verifier/reward path.

The upstream Endless 16-turn configuration motivates H16 as a candidate
interaction envelope; this protocol does not copy upstream optimizer,
advantage estimator, model initialization, or other training settings.

### 5.5 Required trajectory evidence

For every trajectory record:

- task_id;
- slot;
- effective seed;
- horizon;
- model/config/runtime hashes;
- task/SIF/verifier hashes;
- raw assistant-output journal hash;
- turn count;
- reward/final verifier result;
- termination reason;
- horizon-hit flag;
- done-before-horizon flag;
- unfinished-at-limit flag;
- final action type;
- successful turn index when applicable;
- parser class per turn;
- parser-invalid turn count;
- command timeout flag/count;
- lifecycle/runtime failure;
- generated tokens per turn and total;
- input/context token lengths where measurable;
- input/context truncation indicators;
- wall-clock time;
- GPU/runtime summary.

Do not retry a sealed model output because of reward.

---

## 6. Predeclared H8/H16 analysis

Report per task and aggregate:

1. successes / 8 at H8 and H16;
2. total successes /80 per horizon;
3. floor / mixed / near-ceiling counts using descriptive bands only:
   - floor = 0/8
   - mixed = 1..6/8
   - near-ceiling = 7..8/8
4. paired 0->1 / 1->0 / both-0 / both-1 transitions;
5. horizon-hit fraction;
6. done-before-horizon fraction;
7. unfinished-at-limit fraction;
8. final-action distribution;
9. success-turn distribution;
10. fully parser-valid rollout fraction;
11. parser-invalid turn fraction;
12. timeout and lifecycle failure rates;
13. generated-token distribution;
14. input/context truncation fraction when measurable;
15. wall-clock and resource cost.

Mechanical health gates for H16:

- fully parser-valid rollout fraction >= 80%;
- parser-invalid turn fraction <= 20%;
- command-timeout turn fraction <= 5%;
- unexplained lifecycle failures = 0;
- if context/input truncation is measurable, truncation must not exceed 20% of
  H16 trajectories for a CLEAR-support label.

### Diagnostic statuses

Emit exactly one:

#### `DEV_H16_CLEAR_SUPPORT`

All must hold:

1. 10/10 positive controls pass;
2. H16 passes the mechanical health gates;
3. at least one is true:
   - H16 improves total success by >= 8/80 over H8; OR
   - H16 reduces horizon-hit fraction by >= 15 percentage points and its total
     success is not worse than H8 by more than 2/80; OR
   - at least two tasks that are floor (0/8) at H8 become non-floor at H16.

#### `DEV_H16_DIRECTIONAL_SUPPORT`

Positive control and H16 health pass; H16 improves completion/horizon pressure,
but the CLEAR threshold is not met.

#### `DEV_H8_SUFFICIENT`

Both arms are healthy, H8 horizon-hit fraction <= 10%, H16 success gain is
<= 3/80, and fewer than two H8-floor tasks become non-floor at H16.

#### `DEV_HORIZON_INCONCLUSIVE`

Positive control passes and both arms run, but none of the above scientific
interpretations is justified.

#### `DEV_H8_H16_INFRA_BLOCKED`

A runtime/process/model-serving failure prevents the frozen paired comparison.

These labels are DEV-only. No label automatically authorizes formal screening.

---

## 7. Difficulty rule remains unfrozen

Do NOT perform Qwen difficulty screening in this task.

After the H8/H16 result, the Supervisor will freeze:

- formal horizon;
- formal rollout count;
- difficulty-selection rule.

The current candidates remain:

- broad mixed: 1..6/8;
- core mixed: 2..6/8, with 1/8 treated as hard reserve.

No choice may be made after seeing formal training-screen outcomes.

---

## 8. Storage/process boundary

The current live audit reports sufficient space for this gate.

No cleanup is required before the bounded qualification/calibration work.

Forbidden:

- deleting any checkpoint/model/SIF/cache/trajectory;
- killing the 47 old Apptainer processes;
- killing unrelated AgentWorld/apt/build processes;
- modifying system/global runtime state.

Any cleanup requires a separate Supervisor authorization.

---

## 9. Scientific counters for this task

If Phase B positive control passes:

- DEV Qwen trajectories: exactly 160;
- formal training-screen Qwen trajectories: 0;
- blind Qwen trajectories: 0;
- optimizer updates: 0;
- critic calls: 0;
- teacher forwards: 0;
- privileged guideline uses: 0;
- formal evaluation trajectories: 0.

Phase A model-free qualification does not increment Qwen/model counters.

---

## 10. Deliverables

Create/commit/push:

1. `docs/99_FORMAL_V23_CLEAN_POOL_QUALIFICATION_H8_H16_RESULT.md`
2. machine-readable final clean blind manifest;
3. machine-readable final training-screen candidate manifest;
4. model-free runtime qualification ledger;
5. `docs/evidence/formal_v23/h8_h16_dev_calibration.json`
6. read-only stale-process attribution evidence;
7. any deterministic helper scripts/configs required.

The result report must state separately:

- Phase A qualification/freeze status;
- Phase B positive-control status;
- H8/H16 diagnostic status;
- exact counters;
- unresolved Supervisor decisions.

Then STOP.

Do not start formal Qwen difficulty screening or any training.
