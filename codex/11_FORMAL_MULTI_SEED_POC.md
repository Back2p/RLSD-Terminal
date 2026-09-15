# Codex Task 11 — Formal 8×4090 Multi-Seed Terminal-RLSD PoC

## 0. Status and authority

This is the first **formal outcome-producing experiment** for the project.

Read first, in this order:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/20_FORMAL_POC_V1_PREREGISTRATION.md`
4. `docs/22_FORMAL_POC_V1_PREREGISTRATION_AMENDMENT_01.md`
5. `docs/23_SUPERVISOR_TASK10_REVIEW.md`
6. `docs/18_TASK_SCREENING_AND_SHORT_POC_REPORT.md`
7. `docs/21_TASK10_PROTOCOL_FREEZE_REPORT.md`

Task 10 is approved. Formal training may now begin.

**Do not alter the frozen scientific protocol after observing formal outcomes.**

---

# 1. Safety boundary — hard requirement

All mutable work must remain under the user's own `YWJ` tree, e.g. `/mnt/data/ywj/...`.

Forbidden:

- `sudo`;
- system package installation;
- editing `/etc`, `/usr`, `/opt`, system CUDA, services, sysctls, AppArmor, Docker daemon configuration, subuid/subgid, or global Ray state;
- killing or modifying unrelated processes;
- global cleanup commands;
- writing model/data/cache/log/checkpoint/temp files outside `YWJ`.

Before every major GPU run, inspect GPU/process state read-only. If an unexpected process owned by another user appears on a needed GPU, do not terminate it. Stop or reschedule within the user's allocation and report the conflict.

Use the already validated user-space Apptainer/fakeroot runtime and isolated Python/Ray/vLLM stack. Do not rebuild infrastructure unless a reproducibility check proves it is missing.

---

# 2. Frozen scientific protocol

## Model

Qwen3-8B from the existing read-only path:

`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`

## Methods

- baseline: plain GRPO;
- treatment: GRPO + Terminal-RLSD.

## Training seeds

Exactly:

`[11, 23, 37, 53, 71]`

## Training budget

Per condition × seed:

- 20 optimizer updates;
- four distinct training tasks per update;
- four rollouts per task;
- 16 trajectories per update;
- one update epoch per batch.

Total formal training trajectories:

`20 × 16 × 10 = 3,200`.

## Training tasks

Use exactly the six rows in:

`data/formal_train_tasks.jsonl`

Use exactly the frozen per-seed schedule:

`data/formal_training_schedule.json`

No task substitutions, duplicates outside the frozen schedule, or difficulty-based adjustments are allowed.

## Held-out tasks

Use exactly the eight rows in:

`data/formal_heldout_tasks.jsonl`

Held-out evaluation must be student-only. It must never receive:

- oracle guideline metadata;
- teacher context;
- teacher forward;
- optimizer updates.

## Evaluation seeds

Exactly:

`[101, 103, 107, 109, 113, 127, 131, 137]`

Each final checkpoint is evaluated on all eight held-out tasks with eight fixed evaluation rollouts per task.

Total primary evaluation trajectories:

`8 tasks × 8 rollouts × 10 final checkpoints = 640`.

## Primary endpoint

**Update-20 held-out task-averaged success rate.**

For each checkpoint:

1. compute success rate separately for each held-out task over its eight evaluation rollouts;
2. average the eight task rates with equal task weight.

Do not replace this with pooled trajectory accuracy as the headline metric.

---

# 3. Frozen runtime / optimization settings

Use the validated stack:

- Python 3.12.14;
- Ray 2.44.0;
- PyTorch 2.7.0+cu128;
- vLLM 0.9.2;
- SkyRL `fc591709e31e215c0147db748cb03208bb1c9e8b`;
- Endless `99f4c74b75faacf21e53d3dc01df170902e924cb`;
- RLSD reference `aca313b978de4fb3a509ddf1831bf61fe597a2eb`;
- validated project Terminal-RLSD patch;
- user-space Apptainer 1.5.3 + accepted fakeroot helper.

Frozen main settings:

- `advantage_estimator=grpo`;
- unchanged binary Endless verifier reward;
- no KL loss;
- max input length 2048;
- max turns 4;
- max generated tokens per turn 256;
- temperature 0.7;
- top-p 0.95;
- min-p 0;
- top-k -1;
- stop string `</command>`;
- `n_samples_per_prompt=4`;
- token-mean loss;
- AdamW-compatible optimizer;
- learning rate `1e-6`;
- betas `(0.9, 0.999)`;
- weight decay `0.01`;
- max grad norm `1.0`;
- no warmup.

Terminal-RLSD frozen parameters:

- `lambda=0.5`;
- `reweight_clip_range=0.2`;
- `oracle_required=true`;
- action-token `loss_mask` remains the RLSD credit mask.

Teacher-only oracle guidelines come only from:

`data/formal_oracle_guidelines.jsonl`

---

# 4. Preflight gate before any formal update

Before starting seed 11, run and save evidence for all of the following.

## 4.1 Repository / artifact integrity

Record:

- repository HEAD;
- SHA256 of preregistration, amendment, train manifest, held-out manifest, oracle sidecar, training schedule, baseline config, RLSD config, analysis script;
- exact upstream commits;
- model path and tokenizer identity.

## 4.2 Config-equivalence gate

Run:

`scripts/check_formal_config_equivalence.py`

It must PASS.

Additionally assert that both condition configs explicitly resolve:

```text
lambda = 0.5
reweight_clip_range = 0.2
oracle_required = true
```

and differ scientifically only by `terminal_rlsd.enabled`.

Condition-specific run/checkpoint/export/evidence paths are allowed administrative differences.

## 4.3 Analysis test gate

Run existing synthetic analysis/schedule tests. They must pass before outcome generation.

## 4.4 Runtime smoke reuse

Do not repeat Task 09 screening or tune on formal tasks. Reuse the already validated runtime. A tiny non-outcome infrastructure sanity check is allowed only if necessary to confirm environment availability; do not inspect formal reward to change settings.

If any preflight invariant fails, stop before formal training.

---

# 5. Formal run directory layout

Use a fresh root under `YWJ`, for example:

`/mnt/data/ywj/formal_poc_v1/`

Every condition/seed must have an isolated directory, e.g.:

```text
formal_poc_v1/
  baseline/
    seed_11/
      resolved_config.json
      logs/
      checkpoints/
      exports/
      metrics/
    ...
  rlsd/
    seed_11/
      resolved_config.json
      logs/
      checkpoints/
      exports/
      evidence/
      metrics/
    ...
  evaluation/
  analysis/
  manifests/
```

Do not reuse Task 09 pilot checkpoints.

Each run must start from the same original Qwen3-8B initialization.

---

# 6. Deterministic paired execution order

Use the following predeclared condition order to reduce systematic temporal bias without changing any training semantics:

| Seed | First | Second |
|---:|---|---|
| 11 | baseline | RLSD |
| 23 | RLSD | baseline |
| 37 | baseline | RLSD |
| 53 | RLSD | baseline |
| 71 | baseline | RLSD |

For a seed pair:

1. materialize both resolved configs before starting either condition;
2. confirm the same frozen schedule is used;
3. run the first condition to update 20;
4. release/clean only project-owned runtime resources;
5. run the paired second condition from the original Qwen3-8B checkpoint, not from the first condition;
6. record both final checkpoint hashes/paths.

Do not modify settings after seeing the first condition of a pair.

---

# 7. Run-specific resolved configs

The checked-in baseline/RLSD configs use seed 11 and generic output paths as templates.

For each formal run, create a small project-owned resolved config that changes only administrative/run-instance fields required by the frozen protocol:

- `trainer.seed` → current frozen seed;
- `trainer.run_name` → include condition + seed;
- checkpoint/export/evidence paths → isolated condition/seed paths.

Do not change model, tasks, schedule, rollout limits, optimizer, GRPO settings, or RLSD hyperparameters.

Before each paired seed starts, mechanically compare the two resolved configs while allowing only:

- condition label / run name;
- output paths;
- RLSD enabled flag;
- RLSD evidence path.

The seed must be identical within the pair.

Save both resolved configs before training begins.

---

# 8. Formal training requirements

For every one of the ten condition-seed runs:

1. verify all 8 GPUs expected for the validated topology are available to the user's job;
2. start from original Qwen3-8B initialization;
3. follow exactly the frozen 20-update task schedule;
4. record per-update rollout reward and pass@4;
5. record homogeneous all-zero/all-one group fraction;
6. record raw GRPO advantage statistics;
7. record grad norm and whether the update has nonzero gradient;
8. record wall time and GPU peak memory;
9. save the final update-20 checkpoint/export required for held-out evaluation.

For RLSD runs additionally record the frozen diagnostics:

- `delta_mean`;
- `delta_abs_mean`;
- `weight_mean`;
- low/high clip ratio;
- reweighted advantage mean/abs mean;
- action-token ratio;
- missing-oracle ratio;
- teacher forward time;
- any non-finite count.

Do not change the RLSD formula if diagnostics look large. The formal analysis must report the frozen clipped transformation as run.

A homogeneous reward group producing zero centered GRPO advantage is valid and must remain in the data.

---

# 9. Crash / restart policy

A run may be restarted only for a genuine runtime failure.

Allowed examples:

- process crash;
- transient container/runtime failure;
- GPU process loss;
- filesystem/network interruption.

Not allowed reasons:

- low reward;
- zero-gradient batch;
- unfavorable RLSD diagnostics;
- poor early learning curve.

On restart:

- use exactly the same seed, schedule, config, model initialization, and budget;
- document failure time, reason, and whether restarting from the original checkpoint or an exact valid saved checkpoint;
- do not silently discard the failed attempt;
- never exclude a completed seed because of its outcome.

If correctness requires changing a frozen scientific setting, stop Task 11 and report **PROTOCOL_BLOCKED**. Do not patch-and-continue.

---

# 10. Formal held-out evaluation

Only after a condition-seed final checkpoint has completed correctly may it be evaluated.

Evaluation must:

- use the exact eight frozen held-out tasks;
- use the exact eight evaluation seeds;
- use the frozen student tokenizer/chat template and rollout limits;
- use no oracle sidecar;
- use no teacher forward;
- perform no optimizer update;
- preserve the unchanged binary verifier reward;
- save per-trajectory outcome plus task/seed/checkpoint identifiers;
- save aggregate per-task success rate.

Evaluation sampling settings must match the preregistered student rollout settings unless the preregistration explicitly says otherwise.

Do not use held-out evaluation results to rerun, retune, or select training checkpoints. The primary checkpoint is update 20 by definition.

---

# 11. Outcome blinding / analysis order

To reduce ad hoc interpretation:

1. finish all ten formal training runs if possible;
2. finish all 640 frozen held-out evaluation trajectories;
3. validate manifest completeness and config hashes;
4. only then run `scripts/analyze_formal_poc.py` for the formal summary.

Operational health metrics may be inspected during execution. Do not alter the protocol in response to condition performance.

If the full experiment is blocked before completion, do not present the partial result as the preregistered final comparison.

---

# 12. Formal analysis outputs

Use the frozen analysis script and bootstrap settings from the preregistration.

Required headline table:

| Seed | Baseline held-out score | RLSD held-out score | RLSD - baseline |
|---:|---:|---:|---:|
| 11 | | | |
| 23 | | | |
| 37 | | | |
| 53 | | | |
| 71 | | | |

Required aggregate outputs:

- baseline mean and median primary score;
- RLSD mean and median primary score;
- five paired differences;
- mean paired difference;
- median paired difference;
- frozen 95% paired hierarchical bootstrap interval;
- task-level baseline/RLSD results;
- training reward AUC;
- final-five-update mean reward;
- pass@4;
- homogeneous-group fraction;
- nonzero-gradient update fraction;
- wall time;
- teacher-forward overhead;
- RLSD clipping / delta diagnostics.

Interpret the interval descriptively. With only five seeds, avoid overclaiming conventional statistical significance.

---

# 13. Sanity analyses allowed after primary result

After the frozen primary analysis is produced, the report may include descriptive diagnostics such as:

- results by held-out easy / boundary / hard stratum;
- per-training-task reward curves;
- per-seed learning curves;
- relationship between RLSD clipping rate and update reward;
- zero-signal GRPO update frequency.

These are secondary/post-primary diagnostics and must not replace or redefine the primary endpoint.

Do not add new training runs or tune hyperparameters as part of Task 11.

---

# 14. Formal stop conditions

Stop and report instead of modifying the protocol if any of the following occurs:

- baseline/RLSD config equivalence fails outside the allowlist;
- a held-out task receives oracle/teacher information;
- reward definition differs between conditions;
- GRPO silently resolves to GAE;
- teacher/student target alignment invariant fails;
- observation tokens enter effective actor credit;
- teacher acquires gradients;
- persistent NaN/Inf occurs in action-token loss/advantages/logprobs;
- a run cannot complete under the frozen memory settings without changing scientific settings;
- a required training seed or held-out task must be dropped;
- the server safety boundary would have to be violated.

Partial formal data may be retained for debugging but must be labeled incomplete.

---

# 15. Deliverables

Create:

`docs/24_FORMAL_MULTI_SEED_POC_REPORT.md`

The report must include:

1. exact repository / code / environment versions;
2. preflight integrity hashes and equivalence result;
3. all ten run completion statuses;
4. restart/failure ledger;
5. exact GPU topology and resource profile;
6. all five paired primary scores;
7. mean/median paired difference;
8. frozen bootstrap interval;
9. task-level held-out table;
10. training AUC and final-five-update metrics;
11. zero-signal / nonzero-gradient diagnostics;
12. RLSD mechanism diagnostics;
13. wall-clock / teacher overhead;
14. limitations and protocol deviations (if any);
15. conclusion using cautious PoC language.

Also commit small reproducibility artifacts only, for example:

- run manifest with seed/condition/config/checkpoint hashes;
- formal evaluation aggregate JSONL/CSV;
- final analysis JSON;
- restart ledger;
- scripts needed to reproduce orchestration/evaluation.

Do not commit:

- model weights;
- full checkpoints;
- SIF images;
- caches;
- Ray temp state;
- credentials;
- large raw conversations/tensor dumps.

Suggested commit message:

`exp: run formal multi-seed Terminal-RLSD PoC`

---

# 16. Completion reply

When Task 11 is complete, reply only with:

```text
Formal multi-seed PoC complete.

Commit: <sha>
Overall: PASS / BLOCKED / PROTOCOL_BLOCKED
Completed baseline seeds: <n>/5
Completed RLSD seeds: <n>/5
Held-out evaluation: <n>/640 trajectories
Baseline mean primary score: <value>
RLSD mean primary score: <value>
Mean paired delta: <value>
95% paired hierarchical bootstrap CI: <low, high>
Training updates baseline/RLSD: <n>/100 / <n>/100
Peak GPU memory: <value>
Protocol deviations: NONE / <brief>
Main limitation: <brief>
Report: docs/24_FORMAL_MULTI_SEED_POC_REPORT.md
```

Do not paste the full report into chat.
