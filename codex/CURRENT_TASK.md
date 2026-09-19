# CURRENT TASK — Formal v2.2 Stage 0A DEV SIF Materialization ONLY

> Parent preflight:
> `55600a458635a788c26f10a307d911172cc96673`
>
> Current blocker:
> `BLOCKED_STAGE0A_DEV_IDENTITIES`
>
> Reason:
> the frozen 12-task DEV identity set is scientifically valid, but only 4/12
> currently have usable SIF runtime artifacts.
>
> Authorization scope:
> **MATERIALIZE / VALIDATE THE 8 MISSING DEV SIFs ONLY.**
>
> NO Qwen/vLLM inference.
> NO Stage 0A rollout.
> NO training / critic / teacher / guideline / blind evaluation.

---

## 1. Preserve the frozen DEV identities exactly

Authoritative identity manifest:

`docs/evidence/formal_v21/termigen_dev_freeze.json`

The 12 frozen DEV tasks MUST NOT change.

Existing usable 4:

1. `R_package_dependency_missing_medium`
2. `a_b_testing_models_medium`
3. `aar_android_library_packaging_medium`
4. `abc_synthesis_optimization_medium`

Missing 8 to materialize:

1. `Rscript_segfault_debugging_hard`
2. `Rscript_segfault_debugging_medium`
3. `a_b_testing_models_hard`
4. `a_star_pathfinding_hard`
5. `a_star_pathfinding_medium`
6. `aar_android_library_packaging_hard`
7. `abc_synthesis_optimization_hard`
8. `abi_compliance_checker_tool_hard`

Do NOT substitute easier tasks.
Do NOT reorder or refreeze the DEV set.

---

## 2. Pre-materialization integrity gate

Before any build/import:

- `git pull origin main`;
- verify HEAD contains parent `55600a4...`;
- verify TermiGen source root is still:
  `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local`;
- verify source commit:
  `03bddac74ada2fa344df0e93b4a3ace2034294d1`;
- for each of the 8 missing identities, recompute and compare all hashes available
  in the frozen DEV manifest / ordered source evidence:
  - task.toml
  - instruction.md
  - Dockerfile
  - full task tree
  - tests tree / test.sh where recorded.

If any frozen identity/hash mismatches, STOP:
`BLOCKED_STAGE0A_DEV_SOURCE_INTEGRITY`.

No model call.

---

## 3. Storage and ownership constraints

All mutable server writes must remain under:

`/mnt/data/ywj`

Current reported free server space is about 462 GB.

Before starting, record:
- free bytes;
- Docker/BuildKit usage;
- target materialization root size.

Use a conservative emergency floor of **60 GB free**.

If projected or actual free space approaches the floor:
- stop cleanly;
- do not delete scientific result artifacts;
- project-owned build cache cleanup is allowed if exact and documented;
- no broad/global prune that risks other users.

Do not use sudo.
Do not modify system/global configuration.
Do not affect other users/processes.

---

## 4. Reuse the proven materialization path

Use the same already-validated project-owned toolchain/pattern used for
Formal v2.1 structural materialization:

- Docker build for the frozen TermiGen task image;
- immutable image/archive evidence;
- project-owned Apptainer 1.5.3;
- import with the proven user-space/fakeroot path;
- no modification to pinned TermiGen source.

Prefer reuse of existing exact archives/images if their provenance and hashes
match the same frozen task identity. Do not rebuild merely for cosmetic
consistency.

Store the 8 new SIFs under a dedicated project-owned v2.2 DEV artifact root,
for example:

`/mnt/data/ywj/formal_v22_stage0a_dev_materialization/`

Do not overwrite the 4 existing validated SIFs.

---

## 5. Per-task materialization evidence

For each missing task, record:

- task_id;
- source relative path;
- frozen source/tree hashes;
- Docker build command/result;
- whether network was used during build;
- image/archive identity/hash/bytes;
- SIF path;
- SIF SHA256;
- SIF bytes;
- Apptainer import command/result;
- start/reset result;
- persistence smoke result;
- student-phase verifier isolation check;
- pristine verifier reward;
- teardown status;
- owned Apptainer instance count after teardown;
- server free bytes before/after.

A materialized DEV SIF is usable only if ALL are true:

1. build/import succeeded;
2. SIF exists and hash/size are sealed;
3. fresh reset works;
4. persistent episode state works across commands;
5. verifier/tests are absent during student phase;
6. pristine verifier runs only at verifier boundary and returns numeric reward;
7. teardown leaves zero adapter-owned instances.

This is structural/runtime qualification only.
Do not interpret reward as task/model capability.

---

## 6. No model contamination

This task MUST keep all of these at zero:

- Qwen model calls = 0
- target-model reward rollouts = 0
- training trajectories = 0
- optimizer updates = 0
- critic calls = 0
- teacher calls = 0
- privileged guideline generation/use = 0
- blind evaluation = 0

Do not start Ray/vLLM.

---

## 7. Re-audit all 12 SIFs after materialization

After the 8 missing tasks succeed, create one unified 12-task artifact manifest.

For all 12 DEV tasks verify:

- exact frozen identity;
- unique task_id count = 12;
- SIF exists;
- SIF SHA256 and bytes recorded;
- structural/runtime status PASS;
- no overlap with v2.1 screen or blind set;
- no replacement identity used.

The 4 pre-existing SIFs may remain at their original paths; include their
existing hashes/provenance rather than copying/rebuilding them.

---

## 8. Evidence deliverables

Create:

`docs/75_FORMAL_V22_STAGE0A_DEV_SIF_MATERIALIZATION.md`

`docs/evidence/formal_v22/formal_v22_stage0a_dev_sif_materialization.json`

`docs/evidence/formal_v22/formal_v22_stage0a_dev_runtime_ledger.jsonl`

`docs/evidence/formal_v22/formal_v22_stage0a_dev_12task_runtime_manifest.json`

Update:

`docs/evidence/formal_v22/formal_v22_stage0a_dev_identity_preflight.json`

If and only if all 12 are usable, change its runtime readiness to PASS.

Also update:

`docs/evidence/formal_v22/formal_v22_stage0a_scaffold_freeze.json`

Only the DEV runtime readiness/status may change.
Do NOT change:
- model;
- context limit;
- generation ladder;
- context-budget formula;
- dual-stop contract;
- thinking branch;
- seeds;
- pass rule;
- horizon;
- task identities.

---

## 9. Test requirements

Run:
- existing TermiGen adapter tests;
- structural/runtime smoke for all 8 new SIFs;
- one recheck of each of the 4 existing SIFs sufficient to prove the path still exists/hash matches and a fresh reset/teardown works.

No Qwen inference is needed or allowed.

---

## 10. Stop rule

If any one of the 8 frozen DEV identities cannot be materialized for a
candidate-specific reason, do NOT replace it.

Stop with:

`BLOCKED_STAGE0A_DEV_MATERIALIZATION`

and report the exact task/reason.

If failure is generic infrastructure/network/storage:
- distinguish it from candidate-specific failure;
- preserve successful artifacts;
- stop with:
  `BLOCKED_STAGE0A_DEV_INFRA`

Do not silently skip forward.

---

## 11. Final status

Allowed final statuses:

- `STAGE0A_DEV_RUNTIME_READY_FOR_SUPERVISOR`
- `BLOCKED_STAGE0A_DEV_SOURCE_INTEGRITY`
- `BLOCKED_STAGE0A_DEV_MATERIALIZATION`
- `BLOCKED_STAGE0A_DEV_INFRA`
- `BLOCKED_STAGE0A_DEV_STORAGE`

STOP after the SIF/runtime gate.

Even if all 12 pass, DO NOT start Stage 0A Qwen rollouts until Supervisor
reviews the committed evidence.
