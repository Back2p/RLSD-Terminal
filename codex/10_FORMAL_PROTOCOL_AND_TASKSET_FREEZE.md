# Codex Task 10 — Formal Protocol + Task-Set Freeze Before Multi-Seed Training

## 0. Role and scope

This task prepares the **formal Terminal-RLSD multi-seed comparison**. It does **not** run the formal 5-seed training experiment.

Read first:

1. `docs/18_TASK_SCREENING_AND_SHORT_POC_REPORT.md`
2. `docs/19_SUPERVISOR_TASK09_REVIEW_AND_FORMAL_EXPERIMENT_DECISIONS.md`
3. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
4. `codex/SHARED_LAB_SERVER_SAFETY.md`

Start from the latest `main` containing the accepted Task-09 pilot.

The purpose is to remove task-selection ambiguity and freeze the exact formal protocol before expensive 8-GPU runs begin.

---

# 1. Hard safety boundary

All mutable server work must remain inside the user's `YWJ` directory tree.

Do not:

- use `sudo`;
- modify `/etc`, `/usr`, `/opt`, system CUDA, system Ray, system Python, Docker daemon, or shared services;
- kill or alter unrelated processes;
- run global cleanup commands;
- change other users' files;
- occupy all 8 GPUs for task discovery when 1–2 GPUs are sufficient.

Reuse the already validated user-space runtime rather than reinstalling infrastructure.

---

# 2. Frozen research decisions

Do not reopen the following unless a reproducibility blocker makes the experiment impossible:

- model family/checkpoint: the Task-09 working Qwen3-8B checkpoint;
- GRPO baseline;
- Terminal-RLSD treatment only adds same-module privileged teacher scoring + action-token advantage reweighting;
- binary Endless verifier reward unchanged;
- `n_samples_per_prompt=4`;
- training-time successful resource limits from Task 09:
  - `max_input_length=2048`;
  - `max_turns=4`;
  - `max_generate_length=256`;
- RLSD `lambda=0.5`;
- RLSD reweight clip range `0.2`;
- same `loss_mask` semantics;
- same 8-GPU 4-policy / 4-rollout topology for later formal training;
- formal training budget target: 20 optimizer updates/condition/seed;
- formal seed count target: 5;
- no formal outcome may be inspected before the task/metric protocol is frozen.

Task 10 may use the screening harness's accepted generation limits when reproducing base-model difficulty estimates. Record any difference between screening limits and formal training limits explicitly.

---

# 3. Stage A — reproduce Task-09 task evidence

Before expanding the pool, verify the Task-09 artifacts are reproducible:

- the original 12-task manifest;
- Qwen3-8B screen result table;
- the three Task-09 mixed tasks;
- the three reference-verifier/umask-excluded tasks;
- task/source/verifier hashes;
- existing oracle sidecars.

Do not reclassify Task-09 results silently.

Create a machine-readable base manifest if one does not already exist.

---

# 4. Stage B — deterministic additional candidate selection

Select at least **24 additional official Endless tasks** not already used as the three Task-09 mixed tasks.

Selection must be deterministic and recorded before rollout outcomes are known.

Preferred rule:

1. enumerate eligible official task IDs in sorted order;
2. exclude known corrupt/incomplete tasks and known Task-09 verifier-defect tasks only for documented reasons;
3. apply a fixed hash/seed-based permutation;
4. take the first 24 verifier-buildable candidates.

Do not hand-pick tasks based on perceived task content or expected model success.

Save:

`data/task10_candidate_manifest.jsonl`

Each record should include at least:

- task_id;
- official source revision/path;
- task artifact digest;
- verifier/reference artifact digest if available;
- candidate-selection rank;
- exclusion reason if excluded before rollout.

---

# 5. Stage C — build/verifier eligibility gate

For each candidate, verify the accepted user-space container path can stage/build/run enough of the reference verifier to establish task validity.

A task is formal-eligible only if:

- task artifacts are complete;
- container build succeeds;
- reference/verifier semantics can be validated without editing verifier bytes;
- no known permission/umask mismatch makes the reference path falsely fail.

Do not repair a verifier by changing expected permissions, bytes, or success criteria.

If a host umask issue can be neutralized by launching the isolated task process with an explicit per-process `umask 022` without modifying the verifier or shared system state, you may validate that as a **harness fix** only if:

- it is documented;
- it applies equally to all conditions;
- it reproduces the task's intended file-mode semantics;
- it is not used to alter task success criteria.

If uncertain, keep the task excluded.

---

# 6. Stage D — Qwen3-8B discovery screen

Run **4 independent rollouts per eligible new candidate task** using the same Task-09 screening methodology.

Use only the base Qwen3-8B checkpoint. No training.

For each task record:

- successes/4;
- empirical success rate;
- response-token statistics;
- termination/failure reasons;
- container/runtime failures separately from model failures;
- exact rollout seeds;
- reference verifier status.

Bucket base-model difficulty as:

- `TOO_EASY`: 4/4 success;
- `MIXED_CANDIDATE`: 1/4, 2/4, or 3/4 success;
- `TOO_HARD`: 0/4 success;
- `INELIGIBLE`: build/verifier/runtime defect not attributable to model behavior.

Do not change these definitions after seeing results.

---

# 7. Stage E — confirmation screen for mixed candidates

For every `MIXED_CANDIDATE` that may enter the formal train/eval set, run **4 additional independent base-model rollouts**.

This yields 8 total rollouts/task.

Store confirmed success count `/8`.

Preferred confirmed difficulty band:

- primary: 2/8 through 6/8 (`0.25–0.75`);
- acceptable boundary: 1/8 or 7/8 only if needed to reach the minimum task count.

The three original Task-09 mixed tasks must also receive enough additional base-model rollouts to reach 8 total if their existing screen only has four.

Do not rerun until a task lands in a preferred bucket; use exactly the declared confirmation budget.

---

# 8. Stage F — freeze formal training set

Target: **8 confirmed mixed-signal training tasks**.

Minimum acceptable: **6**.

Selection priority, fixed before treatment training:

1. verifier-valid;
2. confirmed 2/8–6/8 tasks;
3. deterministic candidate rank to break ties;
4. use 1/8 or 7/8 only if necessary to reach the minimum.

The Task-09 mixed tasks may be included after confirmation.

Do not use task semantic similarity or oracle quality as a hidden tie-breaker.

For every frozen training task, prepare one concise teacher-only abstract oracle guideline from a verified reference solution.

Guideline rules:

- semantic procedure, not raw future command transcript;
- no future observation text;
- teacher-only;
- source solution/verifier hashes recorded;
- baseline dataset can carry metadata but must not expose it to student generation.

Save:

- `data/formal_train_tasks.jsonl`
- `data/formal_oracle_guidelines.jsonl`

---

# 9. Stage G — freeze held-out evaluation set

Target: **8 held-out tasks**, all disjoint from formal training tasks.

Held-out selection must be based only on pre-training base-model information and deterministic rules.

Preferred composition when enough tasks exist:

- 4 confirmed medium/mixed tasks;
- 2 harder verifier-valid tasks;
- 2 easier verifier-valid tasks that are not trivial 4/4 if alternatives exist.

If the pool cannot support that exact composition, use the most balanced deterministic composition available and document it.

The primary metric will average per-task success rates equally, so task count matters more than raw trajectory count.

Held-out evaluation must never use teacher/oracle information.

Save:

`data/formal_heldout_tasks.jsonl`

Each record must state the frozen difficulty evidence used for selection.

---

# 10. Stage H — freeze exact training schedule

Create a deterministic balanced task schedule for 20 updates.

Requirements:

- at least 4 distinct training tasks per update;
- no duplicated row solely to satisfy batch shape;
- each selected training task receives equal exposure over the full schedule, or exposure differs by at most one prompt slot when mathematically unavoidable;
- each prompt generates 4 rollouts;
- baseline and RLSD use the exact same schedule for a given seed.

For 8 training tasks, prefer 4 tasks/update × 20 updates = 80 prompt slots, exactly 10 appearances/task.

Pre-generate schedules for all five formal seeds rather than sampling task membership online.

Save:

`data/formal_training_schedule.json`

---

# 11. Stage I — freeze seeds

Use the Supervisor-recommended training seeds unless there is a documented technical collision:

```text
11, 23, 37, 53, 71
```

Also freeze an evaluation seed list independent of training seeds.

Recommended final-checkpoint evaluation:

- 8 rollouts per held-out task;
- fixed evaluation seeds, identical for baseline/RLSD checkpoints.

If the harness accepts only one global seed rather than one seed/rollout, precompute the equivalent deterministic seed scheme and record it.

---

# 12. Stage J — freeze primary/secondary metrics

Write the machine-readable protocol before formal outcomes exist.

Primary endpoint:

> final checkpoint (update 20) held-out **task-averaged success rate**.

Computation:

1. success rate within each held-out task;
2. equal-weight average across held-out tasks;
3. one primary score per condition × training seed.

Secondary endpoints:

- per-seed RLSD − baseline held-out difference;
- training binary-reward AUC across updates 1–20;
- final-five-update mean training reward;
- pass@4;
- homogeneous-group fraction;
- nonzero-gradient update fraction;
- wall-clock / teacher overhead;
- RLSD delta, clipping, transformed-advantage metrics;
- optional frozen difficulty-stratum results.

Save exact definitions in:

`experiments/formal_poc_v1/protocol.yaml`

Do not alter metric definitions after formal results are inspected.

---

# 13. Stage K — statistical analysis script, written before outcomes

Create a script such as:

`scripts/analyze_formal_poc.py`

It must work on synthetic/mock input before formal data exists.

Required outputs:

- five baseline primary scores;
- five RLSD primary scores;
- five paired differences;
- mean paired difference;
- median paired difference;
- 95% paired uncertainty interval;
- task-level success table;
- training reward AUC summary;
- wall-clock overhead summary.

Preferred uncertainty method:

- paired hierarchical bootstrap that preserves method pairing at seed/task level;
- document the exact resampling unit and random seed.

Do not use a naive pooled trajectory-level significance test as the headline statistic.

Add unit tests for the analysis functions using synthetic data.

---

# 14. Stage L — freeze runtime config

Export the exact resolved config that Task 11 will use.

Create separate baseline/RLSD config overlays if necessary, but verify mechanically that their diff is restricted to the Terminal-RLSD treatment fields and unavoidable teacher metadata plumbing.

Freeze:

- model path/revision;
- optimizer/lr;
- batch sizes;
- sequence limits;
- GRPO estimator;
- group size;
- number of updates;
- checkpoint cadence;
- rollout sampling params;
- task schedule;
- seed handling;
- topology;
- RLSD lambda/clip;
- logging fields;
- evaluation settings.

Add a config-diff checker that fails if forbidden parameters differ between methods.

---

# 15. Stage M — cost estimate only

Using Task-09 measured runtime, estimate:

- training wall-clock per 20-update condition;
- total wall-clock for 10 formal training runs;
- held-out evaluation cost;
- expected checkpoint/log disk usage;
- GPU-hours;
- whether sequential execution is required by the 8-GPU topology.

Do not launch the formal run in this task.

---

# 16. Formal preregistration artifact

Create:

`docs/20_FORMAL_POC_V1_PREREGISTRATION.md`

It must include:

1. exact research hypothesis;
2. frozen train task IDs and difficulty evidence;
3. frozen held-out task IDs and difficulty evidence;
4. source/verifier/oracle provenance;
5. fixed training seeds;
6. fixed evaluation seeds;
7. exact update/trajectory budget;
8. exact primary/secondary endpoints;
9. exact statistical analysis;
10. baseline/RLSD config diff;
11. failure/restart rules;
12. no-early-stopping rule;
13. resource/cost estimate;
14. any remaining risks.

Also create:

`docs/21_TASK10_PROTOCOL_FREEZE_REPORT.md`

with execution details and gate status.

---

# 17. Acceptance criteria

Task 10 passes only if:

- at least 6 formal training tasks are frozen, preferably 8;
- held-out tasks are disjoint and frozen before training;
- all selected tasks are verifier-valid;
- original Task-09 mixed tasks are confirmed using the declared total rollout count if included;
- no treatment outcome informed task selection;
- no duplicated task is needed merely to fill the formal training batch;
- five training seeds are frozen;
- evaluation seeds are frozen;
- primary endpoint is frozen;
- analysis script/tests exist before formal results;
- baseline/RLSD config equivalence checker passes;
- formal training has **not** started;
- all server safety rules are respected.

If fewer than 6 confirmed mixed training tasks can be found within the bounded screening pool, return `BLOCKED_TASK_POOL` and stop. Do not loosen criteria after the fact.

---

# 18. Completion response

Reply only with:

```text
Task 10 protocol/task-set freeze complete.

Commit: <sha>
Overall: PASS / BLOCKED_TASK_POOL / BLOCKED_OTHER
Candidate tasks screened: ...
Confirmed mixed tasks: ...
Frozen train tasks: ...
Frozen held-out tasks: ...
Training seeds: ...
Primary endpoint: ...
Formal training started: NO
Estimated formal GPU-hours: ...
Main remaining risk: ...
Preregistration: docs/20_FORMAL_POC_V1_PREREGISTRATION.md
Report: docs/21_TASK10_PROTOCOL_FREEZE_REPORT.md
```

Do not paste raw rollout traces or the full report into chat.
