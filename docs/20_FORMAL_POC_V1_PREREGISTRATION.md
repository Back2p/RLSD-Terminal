# Formal Terminal-RLSD PoC v1 preregistration

Status: frozen in Task 10 before any formal training run or formal outcome inspection.

## Hypothesis

Under the same Qwen3-8B initialization, GRPO objective, binary Endless verifier
reward, task schedule, rollout budget, and optimizer settings, action-token
Terminal-RLSD will improve sample efficiency and/or final held-out task success
relative to plain GRPO. This is a directional PoC hypothesis, not a claim of
statistical significance.

## Frozen provenance and eligibility

The code and environment are pinned to Endless
`99f4c74b75faacf21e53d3dc01df170902e924cb`, SkyRL
`fc591709e31e215c0147db748cb03208bb1c9e8b`, RLSD reference
`aca313b978de4fb3a509ddf1831bf61fe597a2eb`, Python 3.12.14, Ray 2.44.0,
PyTorch 2.7.0+cu128, vLLM 0.9.2, and the user-space Apptainer 1.5.3
fakeroot-helper runtime. The model is the existing Qwen3-8B checkpoint at
`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`.

Task 10 screened 24 deterministic additional official tasks from dataset
revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`. All 24 built and passed
the reference verifier without changing verifier bytes. Four discovery mixed
candidates were confirmed in the preferred 2/8--6/8 band; two additional
candidates landed at 1/8 and 7/8. The three original Task 09 mixed tasks were
also brought to eight total base-model rollouts. The complete aggregate table
is `data/task10_screen_results.jsonl`; the original reproducibility manifest is
`data/task09_repro_manifest.jsonl`.

## Frozen task sets

Formal training uses six verifier-valid mixed-signal tasks, selected by the
declared eligibility, confirmed difficulty, and deterministic source order:

| task | source | confirmed base successes |
|---|---|---:|
| `task_000000_4b6539fe` | Task 10 new pool rank 1 | 2/8 |
| `task_000000_06845958` | Task 10 new pool rank 16 | 3/8 |
| `task_000000_56187cec` | Task 10 new pool rank 19 | 5/8 |
| `task_000000_02c27199` | Task 10 new pool rank 24 | 2/8 |
| `task_000000_0063591c` | original Task 09 mixed order 1 | 3/8 |
| `task_000000_009a1afa` | original Task 09 mixed order 2 | 6/8 |

Teacher-only abstract guidelines for exactly these six tasks are in
`data/formal_oracle_guidelines.jsonl`. They contain no future observations or
student prompt text and are joined only on the RLSD teacher path.

The eight held-out tasks are all from the new Task 10 pool and are disjoint
from the training set:

| stratum | tasks |
|---|---|
| boundary mixed, 1/8 and 7/8 | `task_000000_283f8836`, `task_000000_511e8746` |
| harder, 0/4 discovery | `task_000000_0acea65f`, `task_000000_285a29d3`, `task_000000_090b53a5`, `task_000000_188c3217` |
| easier, 4/4 discovery | `task_000000_325e2f23`, `task_000000_3bda8695` |

The new-pool-only restriction keeps held-out tasks independent of the earlier
Task 09 exploratory pilot. The pool did not contain four additional preferred
mixed tasks after the six-task training reservation, so the frozen held-out
composition is the most balanced available: two boundary, four harder, and two
easier tasks. Held-out evaluation never receives oracle metadata.

## Training protocol

There are two conditions: plain GRPO baseline and GRPO + Terminal-RLSD. Each
uses training seeds `[11, 23, 37, 53, 71]`, 20 optimizer updates, four distinct
training tasks per update, four rollouts per task, and 16 trajectories per
update. The pre-generated schedule is
`data/formal_training_schedule.json`; each seed has 80 prompt slots and task
exposure differs by at most one slot because six tasks cannot divide 80 exactly.
The schedule is identical within each baseline/RLSD seed pair, and no task is
duplicated merely to fill a batch.

The successful reduced runtime limits are frozen at max input length 2048,
maximum four environment turns, and maximum 256 generated tokens per turn.
Sampling is temperature 0.7, top-p 0.95, min-p 0, top-k -1, with the shared
`</command>` stop string. GRPO uses `n_samples_per_prompt=4`, unchanged binary
verifier reward, no KL loss, one update epoch per batch, and token-mean loss.
The optimizer is AdamW-compatible with lr `1e-6`, betas `(0.9, 0.999)`, weight
decay `0.01`, max grad norm `1.0`, and no warmup. Terminal-RLSD alone enables
the feature flag with lambda `0.5` and reweight clip range `0.2`.

The exact condition overlays are
`experiments/formal_poc_v1/baseline_config.json` and
`experiments/formal_poc_v1/rlsd_config.json`. The mechanical diff checker must
pass before Task 11. Allowed differences are only the RLSD enabled flag and
evidence directory plus run/checkpoint/export paths.

## Endpoints and analysis

The primary endpoint is the final update-20 checkpoint's held-out
task-averaged success rate. Each held-out task is evaluated with eight fixed
evaluation rollouts, and task rates are averaged with equal task weight. The
evaluation seeds are `[101, 103, 107, 109, 113, 127, 131, 137]`; evaluation is
student-only, uses no teacher forward, and performs zero optimizer updates.

Secondary endpoints are the per-seed RLSD-minus-baseline held-out difference,
training reward AUC over updates 1--20, final-five-update mean reward, pass@4,
homogeneous all-zero/all-one group fraction, nonzero-gradient update fraction,
wall-clock and teacher overhead, and frozen RLSD delta/clipping/transformed-
advantage diagnostics.

The analysis script is `scripts/analyze_formal_poc.py`. It reports all five
condition scores, all five paired differences, mean and median difference, a
95% paired hierarchical bootstrap interval, task-level results, reward AUC, and
wall-clock summaries. The bootstrap resamples training seeds and then held-out
tasks while preserving method pairing, with 10,000 iterations and seed
`20260915`. No pooled trajectory-level test is the headline analysis.

## Integrity, restart, and stopping rules

Both conditions start from the same Qwen3-8B checkpoint and use equal rollout
and update budgets. No hyperparameter, task membership, or metric definition
may be changed after this file is frozen. A crashed run may be restarted only
with the same seed and resolved config, and the event must be logged. Completed
seeds are not excluded. There is no early stopping for either direction of
observed effect.

## Cost and remaining risks

Task 09 measured approximately 6.4 minutes for a three-update condition on the
8-GPU topology. Scaling that measurement gives about 42.7 minutes per
20-update condition, 7.1 hours for ten condition-seed runs, and 56.8 GPU-hours
for training. Eight-task final evaluation at eight rollouts/task is 640
trajectories across ten checkpoints if every checkpoint is evaluated; the
frozen primary endpoint requires only the final checkpoint, 80 trajectories in
total across both methods and five seeds. Budget approximately 2--6 additional
GPU-hours for final evaluation and startup/teardown, or about 59--63 GPU-hours
overall. Actual wall time may be longer because teacher forward and container
rollout overhead are not included in the scaling estimate. Logs/checkpoints
remain under `/mnt/data/ywj` on the server.

The main remaining risks are high variance with five seeds and only six mixed
training tasks, the boundary-heavy held-out stratum, and known cleanup-only
vLLM warnings when generation-only engines tear down without a weight-update
communicator. These do not change the frozen algorithm; any runtime failure in
Task 11 must be reported rather than silently patched.
