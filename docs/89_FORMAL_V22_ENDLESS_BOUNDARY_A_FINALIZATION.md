# Formal v2.2 Endless Boundary A Finalization Task

Date: 2026-09-21

## Supervisor decision

Runtime qualification target has been reached:

- 120/120 fresh Endless tasks are `RUNTIME_QUALIFIED`;
- deterministic source processing reached ordered index 128;
- 6 runtime-qualification failures were recorded;
- 2 task-specific verifier/reference-contract failures were recorded;
- no unresolved generic infrastructure blocker remains;
- Qwen / reward screening / training / critic / teacher / formal evaluation all remain zero.

Parent protocol:
- `docs/87_FORMAL_V22_ENDLESS_SCALE_AND_DIFFICULTY_FREEZE.md`
- recovery policy: `docs/88_FORMAL_V22_EXTERNAL_VERIFIER_RECOVERY_POLICY.md`

This task authorizes **Boundary A finalization only**.

Do NOT start Qwen difficulty screening in this task.

---

## 1. Freeze the exact 120 qualified identities

Construct the canonical 120-task list in the exact order in which tasks became
`RUNTIME_QUALIFIED`.

Important:

- rank is the **qualified-task rank 1..120**, not the raw ordered-universe index;
- preserve every skipped/failed ordered-universe entry in the runtime ledger;
- do not renumber away failures;
- do not replace any qualified identity after the target was reached;
- ordered index 128 is the final processed source candidate for this boundary.

Create/update:

`docs/evidence/formal_v22/endless_v22_runtime_qualified_120.json`

It must include for every qualified task:

- qualified rank;
- original ordered-universe index;
- task_id;
- source tree hash;
- SIF hash;
- qualification result;
- recovery metadata if any.

Also include the complete attrition accounting from ordered candidates 1..128:

- runtime-qualified count = 120;
- all runtime-qualification failure classes and counts;
- task-specific contract failures and identities;
- external-dependency recoveries and outcomes;
- any build/runtime blocks that were later recovered.

The accounting must reconcile exactly with the append-only runtime ledger.

---

## 2. Verify exclusion/leakage constraints

Before creating the formal split, mechanically verify that none of the 120
qualified tasks overlaps with:

- historical 24 Endless pilot tasks;
- all Stage 0A / Stage 0A.1 DEV identities;
- all Endless readiness/canary identities;
- the 10-task materialization audit identities;
- any task previously exposed to target-model reward screening;
- any task previously used for formal evaluation;
- `task_000000_0363c096`;
- every identity explicitly excluded by the frozen source-exclusion manifest.

Produce:

`docs/evidence/formal_v22/endless_v22_boundary_a_leakage_check.json`

Gate:

- zero overlap is required;
- any overlap => `BLOCKED_ENDLESS_INTEGRITY` and STOP.

Do not silently substitute a replacement task after the 120-target boundary.

---

## 3. Freeze the formal split

Only after the leakage gate passes, assign by **qualified rank**:

- ranks 1–16: `blind_primary`;
- ranks 17–24: `blind_alternate`;
- ranks 25–120: `training_screen`.

Create:

`docs/evidence/formal_v22/endless_v22_formal_split.json`

Required counts:

- blind primary = 16;
- blind alternates = 8;
- training screen = 96;
- total = 120;
- all task IDs unique.

The 24 blind identities must be marked:

- `target_model_screening_allowed = false`;
- `training_allowed = false`;
- `critic_allowed = false`;
- `teacher_allowed = false`;
- `formal_evaluation_status = FROZEN_UNSEEN`.

Do not inspect/model-score their difficulty.

---

## 4. Freeze the 96-task difficulty-screen execution manifest

Prepare, but do not execute, the Qwen screening manifest.

Use exactly the frozen scaffold:

- Qwen3-8B;
- Thinking ON;
- G = 4096;
- effective context limit = 40960;
- max_input_length = 36608;
- horizon = 4;
- stop strings: `</command>`, `</action>`;
- temperature = 0.7;
- top_p = 0.95;
- min_p = 0;
- top_k = -1.

For each training-screen task:

- screen_rank = 1..96 in qualified ranks 25..120 order;
- exactly 8 rollout slots;
- seed:
  `42000 + (screen_rank - 1) * 8 + (slot - 1)`.

Total canonical keys must equal exactly:

`96 * 8 = 768`.

Create:

`docs/evidence/formal_v22/endless_v22_difficulty_execution_manifest.json`

The manifest must hash/freeze:

- task identity;
- task source tree hash;
- SIF hash;
- screen rank;
- slot;
- seed;
- model path/hash where available;
- tokenizer/chat-template identity;
- sampling config;
- parser/stop config;
- context/generation budgets;
- runtime contract;
- runner SHA/config SHA.

No model call may occur while producing this manifest.

---

## 5. Screening runner readiness checks

Finalize the TermiGen/Endless screening runner configuration only as needed to
execute the frozen 768-key manifest later.

Before Boundary A commit, run model-free tests for:

- exact 96 × 8 key generation;
- no duplicate canonical key;
- no blind task in the screening manifest;
- deterministic seed formula;
- append-only resume behavior;
- exact engine-token instrumentation;
- raw-output flush/fsync before env action;
- parser-invalid outcomes retained, not resampled;
- known external-verifier dependency recovery policy does NOT authorize a new
  model sample after model output has been sealed;
- failed verifier/lifecycle processing after sealed model output must recover the
  same trajectory or stop for Supervisor review.

Do not weaken existing integrity semantics.

---

## 6. Resource and topology preflight

Record current server state:

- free bytes under `/mnt/data`;
- available GPUs;
- intended 8×4090 topology;
- actual pinned vLLM/SkyRL topology proposed for screening;
- estimated SIF + rollout evidence storage demand.

Do not start a vLLM engine merely for this preflight if static configuration is
sufficient.

Emergency free-space floor remains 60 GB.

---

## 7. Boundary A report

Create:

`docs/89_FORMAL_V22_ENDLESS_BOUNDARY_A_FREEZE.md`

Report at minimum:

1. exact upstream repo/dataset revisions;
2. ordered-universe hash;
3. runtime qualification path through ordered index 128;
4. 120 qualified identities;
5. attrition/failure/recovery accounting;
6. leakage check result;
7. 16/8/96 frozen split;
8. 768-key screening manifest;
9. screening runner/test status;
10. all scientific counters;
11. server resource state.

Required scientific counters at Boundary A:

- target-model screening rollouts = 0;
- Qwen screening requests = 0;
- optimizer updates = 0;
- RL training trajectories = 0;
- critic calls = 0;
- teacher forwards = 0;
- blind model calls = 0;
- formal evaluation trajectories = 0.

---

## 8. Mandatory STOP

After all Boundary A artifacts are committed and pushed:

STOP.

Final status must be one of:

- `BOUNDARY_A_FROZEN_AWAITING_SUPERVISOR`
- `BLOCKED_ENDLESS_INTEGRITY`
- `BLOCKED_ENDLESS_BOUNDARY_A`
- `BLOCKED_ENDLESS_STORAGE`

Even if Boundary A passes, do **not** start the 768 Qwen screening rollouts until
a new Supervisor authorization is committed.

