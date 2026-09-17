# CURRENT TASK — Formal v2 Data-Source Recovery Audit (NO TRAINING)

> Canonical Supervisor instruction for Codex. Run `git pull origin main`, read this file, and execute exactly as written. Do not broaden scope.

## Context

Frozen Formal-v2 preregistration:
`9be792471075425e4ca64618e8b661465c08754b`

Blocked materialization:
`e7d34a10b315aca651da9850dc4ed49efd7f92d7`

Corrected verifier-gate result:
`3be880c8314cd85e6a2999a533b312a9fb9e8ef5`

Formal v2 as preregistered is now **closed as DATA_GATE_FAILED**:
- frozen candidates: 36/36 reused;
- build pass: 26/36;
- corrected verifier-valid: 0/36;
- pristine-final leakage/already-solved: 4;
- initial-state invalid: 17;
- reference execution invalid: 5 (frozen reference artifact missing);
- model reward rollouts: 0;
- optimizer updates: 0;
- blind evaluation: 0.

Do **not** repair these 36 tasks and do **not** generate an adaptive replacement batch under the same preregistration. The original Formal-v2 protocol has correctly failed its data gate.

The repository code audit already established an important upstream fact: canonical Endless preparation filters task directories using existing solution evidence (`solutions/o3_summary.json`) and a positive archived pass-at-k signal before producing training rows. The failed Formal-v2 generator instead produced task bundles without a usable frozen reference/witness artifact. The next step is therefore to audit a **validated source of complete task assets** before designing a new preregistered protocol version.

This task is **audit/design only**. No Formal-v2.1 task identities may be reward-screened or trained in this task.

---

## Goal

Produce an outcome-safe data-source audit answering:

1. Is there a sufficiently large pool of **fresh, complete, verifier-replayable Endless tasks** already present in the pinned upstream dataset/repository assets?
2. Can each eligible task be validated by a frozen upstream witness/reference artifact without using our target Qwen3-8B policy?
3. After excluding every task identity/artifact previously touched by Formal-v1/Task11, Task13–16, and the failed Formal-v2 36-candidate pool, how many fresh eligible tasks remain?
4. Is that pool large enough to support a new **Formal v2.1** protocol with 12 blind + 2 alternates + a non-blind training candidate pool?
5. If not, what is the cleanest alternative data source/generation strategy that can be preregistered before any target-model reward outcome?

Do not choose final Formal-v2.1 task identities yet unless explicitly required for a count-only deterministic dry run. The Supervisor will review this audit before a new protocol is frozen.

---

## Hard prohibitions

Throughout this task:
- NO target-model (Qwen3-8B) reward rollout;
- NO Formal-v2/2.1 training;
- NO optimizer update;
- NO blind evaluation;
- NO Hindsight critic;
- NO RLSD teacher forward;
- NO guideline generation;
- NO adaptive task generation;
- NO task-specific repair;
- NO deletion of scientific assets;
- NO modification of the failed 36 candidate definitions;
- NO reuse of the failed 36 as future blind tasks;
- NO switching the actual experiment to rLLM/Terminal-Bench in this task.

A frozen upstream successful witness/reference may be replayed **only for structural/verifier validation**, never as a target-model reward sample.

---

## Phase 0 — Close the failed protocol explicitly

Create an append-only status note if one does not already exist:

`docs/49_FORMAL_V2_DATA_GATE_CLOSURE.md`

Record:
- Formal-v2 protocol commit;
- materialization/correction commits;
- final status = `CLOSED_DATA_GATE_FAILED`;
- 0 reward rollouts;
- 0 optimizer updates;
- 0 blind evaluations;
- reason: preregistered fresh-generation pipeline produced 0 verifier-valid complete tasks;
- the failed 36 identities/hashes are permanently excluded from future Formal-v2.1 blind/training pools unless a later experiment explicitly studies generator repair (not this confirmatory protocol).

Do not rewrite `docs/46`, `docs/47`, or `docs/48`.

---

## Phase 1 — Build a unified exclusion boundary

Start from the existing Formal-v2 exclusion manifest and append the full failed Formal-v2 36-candidate identities/artifact hashes.

Create:
`docs/evidence/formal_v21/formal_v21_exclusion_manifest.json`

Exclude at minimum all identities/artifacts touched by:
- Formal-v1 / Task11;
- Task13;
- Task14;
- Task15;
- Task16;
- Formal-v2 failed 36-candidate pool;
- any known screening/alternate/engineering-smoke tasks from those experiments.

Use task ID plus available task JSON/container/reference/verifier/source hashes; do not rely only on directory names.

Report exact excluded task-ID count and artifact-hash count.

---

## Phase 2 — Audit the canonical Endless source contract

Audit the pinned Endless source and dataset identities already used by the project:
- runtime Endless code commit: `99f4c74b75faacf21e53d3dc01df170902e924cb`;
- dataset revision used for later task creation: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`.

Read the actual upstream preparation/generation code and document the canonical task eligibility contract, including the existing `prepare_endless.py` behavior around:
- task directories;
- final tests/verifier;
- `solutions/o3_summary.json` or equivalent solution/witness artifact;
- archived `pass_at_k` eligibility;
- task description / environment construction.

Distinguish clearly:
- executable reference solution;
- archived successful trajectory/witness;
- summary metadata only;
- target-model rollout.

Do not assume `o3_summary.json` is executable unless the file format/code proves it.

Output:
`docs/evidence/formal_v21/endless_source_contract_audit.json`

---

## Phase 3 — Enumerate fresh upstream task assets (NO target-model reward)

Enumerate all accessible tasks in the pinned upstream source/dataset that are not in the exclusion boundary.

For each candidate record, where available:
- task/source ID;
- source rank/order;
- task JSON hash;
- container definition hash;
- SIF/image identity if already built;
- initial verifier hash;
- final verifier hash;
- solution/witness artifact type and hash;
- whether a successful upstream witness is available;
- whether that witness can be deterministically replayed;
- whether the task is already solved in pristine state;
- whether the initial state is structurally valid;
- whether external dependencies are resolvable under our user-space runtime.

Important outcome-safety rule:
- You may use **existing upstream witness existence** as a structural eligibility signal.
- You may replay an upstream frozen witness to verify that the verifier is satisfiable.
- Do not run our Qwen3-8B policy.
- Do not rank/order tasks by archived success-rate magnitude. If canonical Endless eligibility uses `pass_at_k > 0`, record only the boolean eligibility needed by the upstream contract, not the magnitude for selection purposes.

Create:
`docs/evidence/formal_v21/formal_v21_upstream_task_inventory.json`

---

## Phase 4 — Define verifier-replayable eligibility

For this audit, classify a fresh upstream task as `STRUCTURALLY_REPLAYABLE` only if all of the following are demonstrated without target-model reward:

1. environment/container can be materialized under the current user-space runtime;
2. initial-state/setup invariants are valid;
3. pristine final verifier does not already report success;
4. an upstream frozen witness/reference artifact exists and its identity is sealed;
5. the witness/reference can be replayed deterministically enough to reach a solved state;
6. final verifier passes after that replay;
7. no task-specific repair or hand-authored new solution is required;
8. identity/artifact hashes do not collide with the exclusion manifest.

If upstream assets provide only a non-executable summary with no replayable witness, do **not** call the task structurally replayable. Classify the limitation explicitly.

Do not modify task content to make it pass.

---

## Phase 5 — Count-only capacity analysis for Formal v2.1

Do **not** freeze final blind/training identities yet.

Using deterministic source-rank + identity-hash ordering only, report:
- total fresh source tasks;
- buildable tasks;
- structurally replayable tasks;
- leakage/already-solved tasks;
- initial-state-invalid tasks;
- missing-witness tasks;
- witness/verifier mismatch tasks;
- runtime/dependency failures.

Then answer whether the clean pool can support:
- 12 primary blind tasks;
- 2 sealed alternates;
- **plus enough remaining non-blind candidates to plausibly obtain 6 mixed training tasks** under the previously used 2/8..6/8 target-model criterion.

For the last item, do not run target-model screening. Give only a capacity assessment from pool size and previous observed mixed-task yield; clearly label that as planning inference, not a measured Formal-v2.1 result.

If the structurally replayable pool is only 14–20 tasks, flag it as likely insufficient because freezing 14 blind identities would leave too few training candidates.

---

## Phase 6 — Diagnose why the failed generator diverged from canonical Endless

Compare the failed Formal-v2 generation pipeline against the canonical upstream task contract.

Explain concretely why the failed 36 pool had:
- missing frozen reference/witness artifacts;
- 17 initial-state failures;
- 4 pristine-final leakage cases;
- build/runtime incompatibilities.

Classify causes as:
- generator schema/prompt deficiency;
- artifact-packaging deficiency;
- runtime incompatibility;
- source-data deficiency;
- verifier-generation deficiency;
- other evidence-backed cause.

Do not repair the generator in this task.

Output a concise root-cause table with evidence paths/hashes.

---

## Phase 7 — Compare clean Formal-v2.1 data strategies

Evaluate, without training, at least these strategies:

### Strategy A — Validated upstream Endless tasks
Use existing upstream tasks with replayable witness/verifier evidence, after full historical exclusion.

Assess:
- freshness relative to our experiments;
- verifier reliability;
- enough pool size?;
- comparability with Task16;
- risk of selection bias from upstream witness eligibility;
- engineering cost.

### Strategy B — Fresh generation with a repaired generator
A future generator version would have to guarantee a complete task package including valid initial state, nontrivial final verifier, and frozen replayable witness/reference **before** identities enter a new preregistered pool.

Assess:
- whether this preserves the strongest “fresh tasks” claim;
- engineering effort;
- failure risk;
- how to validate the generator before preregistration without contaminating the confirmatory pool (e.g. separate development tasks/salt/source split).

### Strategy C — New external terminal benchmark/framework task source
Examples may include rLLM/Terminal-Bench-style validated environments, but this strategy is **future/alternative only** here.

Assess:
- cross-framework/generalization value;
- comparability cost vs current Endless/SkyRL line;
- whether it changes too many variables for the immediate confirmatory experiment.

Do not implement or migrate frameworks in this task.

---

## Phase 8 — Recommendation, but no new preregistration yet

Create:
`docs/50_FORMAL_V21_DATA_SOURCE_RECOVERY_AUDIT.md`

The report must state one of:

- `UPSTREAM_ENDLESS_POOL_SUFFICIENT`
- `UPSTREAM_ENDLESS_POOL_INSUFFICIENT_REPAIR_GENERATOR_FIRST`
- `UPSTREAM_ENDLESS_POOL_INSUFFICIENT_CONSIDER_NEW_SOURCE`
- `BLOCKED_BY_SOURCE_ACCESS_OR_RUNTIME`

Include:
1. exact structurally replayable count;
2. exact fresh-after-exclusion count;
3. whether 12+2 blind + a training pool is feasible;
4. recommended Formal-v2.1 data strategy;
5. what would need to change from Formal-v2 preregistration;
6. which scientific choices remain unchanged (arms, seeds, estimator, 10 updates, analyzer/statistical plan unless evidence requires a separate later decision);
7. what must be newly preregistered before any target-model reward rollout.

Also create:
`docs/evidence/formal_v21/formal_v21_data_source_audit_manifest.json`

Do not create the new Formal-v2.1 preregistration in this task. Supervisor review comes first.

---

## Storage / runtime safety

Current free-space reference after the failed verifier gate:
`539,033,092,096` bytes.

This task should be lightweight relative to model training. Reuse existing artifacts where possible. Avoid unnecessary rebuilds of large SIFs; build only when needed to establish structural replayability and record exact bytes created.

No GPU model inference is authorized. Release all project-owned test processes on completion. Do not touch other users' processes.

---

## Git outputs

Commit/push only small reports/manifests/code needed for the audit. Do not upload SIF/model binaries.

Suggested commit:
`formal-v21: audit validated task sources after data-gate failure`

---

## Completion format

```text
Formal v2.1 data-source recovery audit complete.

Commit: <sha>
Overall: UPSTREAM_ENDLESS_POOL_SUFFICIENT / UPSTREAM_ENDLESS_POOL_INSUFFICIENT_REPAIR_GENERATOR_FIRST / UPSTREAM_ENDLESS_POOL_INSUFFICIENT_CONSIDER_NEW_SOURCE / BLOCKED_BY_SOURCE_ACCESS_OR_RUNTIME
Formal-v2 closed as data-gate failed: YES
Fresh upstream tasks after exclusion: ...
Structurally replayable: ...
Pristine-final leakage: ...
Initial-state invalid: ...
Missing/non-replayable witness: ...
Runtime/build failures: ...
Enough for 12+2 blind: YES/NO
Remaining candidate pool after 14 blind: ...
Target-model reward rollouts: 0
Optimizer updates: 0
Blind evaluation trajectories: 0
Files deleted: NONE
Free space: ...
Report: docs/50_FORMAL_V21_DATA_SOURCE_RECOVERY_AUDIT.md
```

## Supervisor note

Do not start Formal-v2.1 task reward screening or training automatically, even if a sufficient upstream pool is found. Wait for explicit Supervisor review and a new preregistration commit.
