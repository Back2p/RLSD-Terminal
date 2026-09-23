# Formal v2.3 — Frozen Source-Resolution Repair and H8 Screening Resume

Date: 2026-09-23

## 0. Incident classification

H8 screening is paused with:

- canonical valid outcomes: 272 / 768;
- target-model call attempts: 273;
- infrastructure failures: 1;
- infrastructure retries: 1;
- current position: screen rank 35 / rollout slot 1;
- rank-35 task: `task_000000_8d632927`;
- ordered index: 253;
- free space: approximately 1.514 TB;
- optimizer / critic / teacher / formal evaluation: 0.

The current failure is:

`FORMAL_SCREEN_SOURCE_RESOLUTION_BLOCKER`

The runner attempted to read:

`<single-source-root>/task_000000_8d632927/instruction.md`

and the file was absent.

This is NOT:

- a task failure;
- reward=0;
- a parser failure;
- an infrastructure retry consuming a model call;
- authorization to replace rank 35;
- authorization to change a seed.

The runner reads `instruction.md` before `generator.agent_loop()`, therefore
the rank-35/slot-1 stop occurred before a target-model call for that key.

The existing counter identity remains:

- canonical valid outcomes = 272;
- target-model call attempts = 273;
- infrastructure failures = 1;
- infrastructure retries = 1.

Do not increment any of these merely for the missing-file stop.

---

## 1. Scientific identity of rank 35 is already frozen

Rank 35 remains exactly:

- task_id: `task_000000_8d632927`
- ordered_index: `253`
- qualified_rank: `35`
- primary family: `ARCHIVE_COMPRESSION`
- task-tree SHA256:
  `2bd8b61e977b5025af431cc53269774f9e38fca14f1a11e9be32928298fc1a0f`
- SIF SHA256:
  `d940bda76963bbb5c8cb2de13b69b3d03a63bf07be1dd52a3512eabd8409b330`
- instruction.md SHA256:
  `3ac5983fd4b8fdaeedab67e89514f5f5be637c79c1e501cb6875c2d5628dcaee`
- task.json SHA256:
  `23a09fe2687962485b7df65894f9eee50f755e9783d9cc7a0d7aef89181089d7`
- task.toml SHA256:
  `5e8c77884777068ff42eeac6cccbaa5336c212e92137649eecc38f31dcd11d6d`

Phase-A forward qualification records its canonical source path as:

`/mnt/data/ywj/formal_v22_endless_scale_v22/staged/task_000000_8d632927`

and records the same task as `RUNTIME_QUALIFIED`.

Therefore the allowed repair is source-location resolution for the SAME frozen
bytes, not task substitution.

---

## 2. Preserve all prior outcomes

Before any code/path repair:

1. seal SHA256 of the current 272-row canonical screening ledger;
2. seal the 273-attempt counter state;
3. seal the current events/retry ledger;
4. seal the first 34 completed rank summaries;
5. verify no rank-35 canonical row exists;
6. verify no target-model call event exists for rank35/slot1;
7. verify rank35 seed remains the frozen seed `70272`.

All 272 canonical outcomes are immutable.

No completed key may be rerun.

---

## 3. Root cause to repair generically

The frozen 96-task training-screen contains tasks originating from more than
one Phase-A materialization path.

In particular, ordered-index replacements 253, 254, 255, and 256 were admitted
during forward-only Phase A after earlier candidate exclusions.

A screening runner that assumes one global:

`source_root / source_relative_task_path`

is therefore not sufficient unless every frozen task was explicitly
canonicalized under that one source root.

Do not patch rank35 only.

Repair source resolution for ALL 96 frozen screening identities before
resuming model calls.

---

## 4. Build a model-free frozen source-resolution manifest

Create a new separate manifest:

`formal_v23_h8_source_resolution_manifest.json`

This manifest supplements but does NOT mutate the already-frozen screening
execution manifest.

For every one of the 96 frozen screening tasks record:

- screen_rank;
- ordered_index;
- task_id;
- frozen task_tree_sha256;
- resolved canonical source path;
- resolution provenance:
  - Phase-A qualification row / historical canonical source path; or
  - canonicalized copy described below;
- instruction.md path and SHA256;
- task.json path and SHA256;
- task.toml path and SHA256;
- tests subtree presence/tree identity;
- source task-tree SHA256 recomputed from the resolved directory;
- whether the path is directly historical or a verified canonical copy.

The source resolver must be:

- deterministic;
- model-free;
- reward-free;
- outcome-independent.

Do not use any screening reward to choose a source path.

---

## 5. Source validation gates

Before any additional Qwen call, validate ALL 96 resolved source directories.

Each must satisfy:

1. directory exists;
2. `instruction.md` exists;
3. `task.json` exists;
4. `task.toml` exists;
5. `tests/` exists and is nonempty where required by the frozen task;
6. recomputed task-tree SHA256 equals the already-frozen
   `task_tree_sha256`;
7. metadata hashes agree with the already-frozen type manifest wherever those
   hashes were frozen;
8. the task_id / ordered_index / screen_rank match the execution manifest;
9. its frozen SIF still exists with unchanged size and SHA256.

If any frozen task cannot be resolved byte-identically:

`FORMAL_SCREEN_SOURCE_ASSET_INTEGRITY_BLOCKED`

STOP before any new target-model call.

---

## 6. Canonicalization fallback

If a historical canonical source directory is missing but the exact frozen
task bytes are available elsewhere from the pinned dataset/source revision:

- copy the exact task directory to a current project-owned canonical source
  root, e.g.
  `/mnt/data/ywj/formal_v23_current_task_sources_20260923/<task_id>`;
- do not edit any file;
- recompute the complete task-tree SHA256;
- require exact equality to the frozen task-tree SHA;
- require instruction/task metadata SHA equality where frozen;
- record source provenance and copy hash evidence.

Only an exact byte-identical reconstruction is allowed.

Do not regenerate, rewrite, normalize line endings, or synthesize a missing
`instruction.md`.

---

## 7. Runner repair

Modify the screening runner so that source access is resolved per task from the
new frozen source-resolution manifest, not from one global source root.

The runner must fail closed if:

- a task has no source-map record;
- resolved task-tree SHA differs;
- instruction/task.toml/task.json hash differs;
- screen-rank/task-id mapping differs.

The original frozen screening execution manifest and its canonical SHA remain
unchanged.

No scientific setting changes are authorized.

---

## 8. Replacement-task audit

Explicitly inspect the Phase-A replacements:

- ordered index 253 — `task_000000_8d632927`
- ordered index 254 — `task_000000_8b547188`
- ordered index 255 — `task_000000_1a0902d6`
- ordered index 256 — `task_000000_5c0cba8f`

Confirm all four source directories resolve and pass frozen tree/hash gates
before resuming rank35.

This avoids four separate future pauses.

---

## 9. Rank35/slot1 resume semantics

Because the missing-instruction stop occurred before a model call, resuming
rank35/slot1 is NOT counted as an infrastructure retry and does not consume the
already-used one-retry allowance from the prior stdio incident.

After source-resolution preflight passes:

- execute rank35/slot1 for the FIRST target-model time;
- same task;
- same seed `70272`;
- same H8/model/runtime/generation contract.

If successful, expected counters become:

- canonical valid outcomes = 273;
- target-model call attempts = 274;
- infrastructure failures = 1;
- infrastructure retries = 1.

Then continue rank35/slot2 onward.

If a new true infrastructure failure occurs after a model call, stop and
report it under the existing Protocol-114/116 retry rules; do not improvise
extra retries.

---

## 10. Continue initial 96-task screening

After repair:

- continue the exact frozen order;
- skip all 272 existing canonical keys;
- do not rerun completed tasks;
- do not replace any task;
- do not change any seed;
- do not alter family labels or difficulty bands.

Storage guard remains:

- if available bytes <1,100,000,000,000 before starting another batch, STOP.

Formal training and DEV 1-update benchmarking remain forbidden.

---

## 11. Deliverables

Create/commit/push:

1. `docs/117_FORMAL_V23_SOURCE_RESOLUTION_REPAIR_RESULT.md`
2. incident/source-resolution evidence
3. `formal_v23_h8_source_resolution_manifest.json`
4. source-resolution manifest SHA256
5. 96-task source integrity audit
6. explicit 253–256 replacement audit
7. runner source-resolution repair
8. counter/state evidence before and after rank35/slot1
9. resumed screening evidence

Final status:

- `FORMAL_SCREEN_SOURCE_RESOLUTION_REPAIR_PASS_RESUMED`
- or `FORMAL_SCREEN_SOURCE_ASSET_INTEGRITY_BLOCKED`

If PASS, continue the already-authorized initial 96-task H8 screening.

Do not begin training or DEV benchmark automatically.
