# Formal v2 Preregistration

Status: FROZEN_PROTOCOL — NO TRAINING OR EVALUATION AUTHORIZED

Protocol design parent commit:
6b8a4c1f2f32afb3f402d10c8dff1d996719150f

This document freezes the scientific and operational rules for Formal v2
before any Formal-v2 task receives a reward rollout. This task does not create
tasks, build SIFs, inspect Formal-v2 reward, start training, or start blind
evaluation. Actual task identities, artifact hashes, resolved configs, and the
analyzer hash must be appended before the first outcome-producing optimizer
update and before the first blind evaluation trajectory.

## 1. Primary hypothesis and estimand

The primary hypothesis is:

> After outcome-aware hindsight turn credit is available, adding the frozen
> privileged-teacher RLSD token refinement produces a positive and stable
> incremental blind-task success-rate benefit.

The primary comparison is:

~~~text
Hierarchical (Hindsight-turn + RLSD-token) - Hindsight-turn
~~~

The primary estimand is the mean paired difference across five training seeds.
GRPO is not a fresh Formal-v2 arm. Task16 GRPO is historical context only and
must not be pooled with Formal-v2 observations or used as a same-protocol
statistical comparator.

## 2. Arms, seeds, and fixed workload

The two arms are:

1. hindsight: frozen post-hoc outcome-aware turn credit;
2. hierarchical: the same hindsight turn credit followed by the frozen
   privileged-teacher token refinement.

Training seeds are paired across arms:

~~~text
[151, 163, 173, 181, 191]
~~~

These seeds are not among the previously recorded Formal-v1, Task14, Task15,
or Task16 training/evaluation seeds. The final seed-ledger check must still be
performed before the list is hash-locked. No seed may be removed, added, or
reordered after an outcome-producing update.

| Quantity | Frozen value |
|---|---:|
| Arms | 2 |
| Training seeds per arm | 5 |
| Fresh training tasks | 6 |
| Blind primary evaluation tasks | 12 |
| Sealed blind alternates | 2 |
| Optimizer updates per run | 10 |
| Training rollouts per task per update | 4 |
| Training trajectories per run | 240 |
| Total training trajectories | 2,400 |
| Evaluation seeds | [233, 239, 241, 251] |
| Evaluation rollouts per task per model | 4 |
| Final evaluation trajectories | 480 |

Every run starts from the same read-only original Qwen3-8B initialization.
Each run must complete exactly 10 optimizer updates. Reward curves cannot
trigger early stopping, extra updates, or a changed arm order.

## 3. Fresh task source and identity procedure

### 3.1 Exclusion boundary

Before any reward screening, create a new append-only exclusion manifest from
the archived manifests. It must exclude every task identity used by Formal v1
/ Task11, Task13, Task14, Task15, and Task16, including training, held-out,
alternate, screening, and engineering-smoke tasks. The exclusion check is by
task identity and artifact hash, not only by directory name. A collision in
task JSON, container, reference, verifier, or source identity is a failure.

### 3.2 Source and generation recipe

The source family is the already validated Endless task pipeline:

~~~text
dataset: obiwan96/endless-terminals
dataset_revision: 26ecf78458e7f756e4d06780d5fbf3dd78e91815
generation_salt: formal-v2-hierarchical-v1
candidate_definition_count: 36
~~~

The candidate generator revision, source records, task JSON, container
definition, reference solution, initial/final verifier, and resulting SIF are
hashed in the later identity manifest. The recipe is single-valued: no prompt,
temperature, source rank, salt, task count, or verifier rule may change after
screening starts.

### 3.3 Blind reservation before reward

Before any candidate receives a base-model reward rollout:

1. build and structurally validate the candidate pool;
2. deterministically order verifier-valid identities by frozen source rank and
   identity hash;
3. reserve the first 12 identities as the primary blind set;
4. reserve the next two identities as sealed alternates;
5. record task JSON, source, container, reference, verifier, and provenance
   hashes for all 14 identities.

The 12 primary blind tasks receive no base-model difficulty screen, training
rollout, estimator smoke, prompt debug, or teacher-guideline construction.
They may be verifier-checked for structural validity before reservation is
sealed, but that check must not execute model reward rollouts.

An alternate can replace a primary identity only for a predeclared structural,
build, or verifier-integrity failure discovered before any model reward
rollout. Alternates are used strictly in frozen order. Difficulty, success
rate, reward, task length, or apparent learnability is never a replacement
reason. Every replacement is append-only; if both alternates are exhausted,
the protocol fails rather than sampling a new blind task.

### 3.4 Training candidate qualification

Only the remaining candidates may be screened. Qualification is fixed as:

~~~text
qualification model: original Qwen3-8B, no optimizer, no teacher, no critic
screen seed: 42
screen rollouts per candidate: 8 independent rollouts
mixed qualification: 2/8 through 6/8 verifier successes, inclusive
selection: first six qualifying candidates in frozen identity order
~~~

All 36 definitions are processed; the procedure cannot stop early after six
mixed tasks. If fewer than six candidates qualify, Formal v2 fails its data
gate. No second adaptive extension is allowed within this protocol.

Training-side screening is confined to training candidates and cannot
contaminate the blind set. The six selected training tasks are frozen by task
identity and all task/container/reference/verifier hashes before training. The
same ordered six-task schedule is used for both arms and every seed.

## 4. Teacher and guideline construction

For each selected training task, create exactly one abstract privileged
guideline before the first optimizer update. A guideline may use only the task
prompt, structured task definition, official reference solution/reference
identity, verifier specification, and task metadata. It may not use student
rollouts, commands, reward outcomes, critic outputs, failed traces, or a
successful student trajectory.

The guideline manifest records task identity, allowed source digests, guideline
text hash, generator revision, and a teacher-only access assertion. The
hindsight arm never receives the guideline, teacher logits, or teacher
metadata. The hierarchical arm uses it only in the frozen post-hoc teacher
forward over already sampled student action tokens. No guideline is present in
student rollout prompts or blind evaluation inputs.

## 5. Runtime and model freeze

The scientific runtime remains the validated SkyRL stack:

| Component | Frozen identity |
|---|---|
| Model | Qwen3-8B |
| Initialization | /mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B |
| Endless | 99f4c74b75faacf21e53d3dc01df170902e924cb |
| SkyRL | fc591709e31e215c0147db748cb03208bb1c9e8b |
| RLSD reference | aca313b978de4fb3a509ddf1831bf61fe597a2eb |
| Python | 3.12.14 |
| Ray | 2.44.0 |
| PyTorch | 2.7.0+cu128 |
| vLLM | 0.9.2 |
| Apptainer | userspace 1.5.3 with accepted fakeroot helper |
| GPU topology | 4 policy/reference GPUs + 4 rollout GPUs; sequential critic lifecycle |

The exact project patch, package lock, Apptainer identity, launcher, and
resolved configs must be SHA256-recorded in the append-only execution manifest
before update 1. No rLLM implementation is included; cross-framework
validation is a separate future experiment.

## 6. Rollout and optimizer parameters

The following settings are shared by both arms:

~~~yaml
advantage_estimator: grpo
use_kl_loss: false
advantage_batch_normalize: false
loss_reduction: token_mean
eps_clip_low: 0.2
eps_clip_high: 0.2
train_batch_size: 4
policy_mini_batch_size: 4
critic_mini_batch_size: 4
micro_train_batch_size_per_gpu: 1
micro_forward_batch_size_per_gpu: 1
update_epochs_per_batch: 1
optimizer: AdamW-compatible
learning_rate: 1.0e-6
adam_betas: [0.9, 0.999]
weight_decay: 0.01
max_grad_norm: 1.0
num_warmup_steps: 0
max_input_length: 2048
max_turns: 4
max_generate_length_per_turn: 256
n_samples_per_prompt: 4
temperature: 0.7
top_p: 0.95
min_p: 0.0
top_k: -1
stop: ["</command>"]
include_stop_str_in_output: true
use_conversation_multi_turn: true
~~~

The vLLM engine configuration is fixed:

~~~yaml
backend: vllm
model_dtype: bfloat16
num_inference_engines: 1
inference_engine_tensor_parallel_size: 4
max_num_batched_tokens: 1024
max_num_seqs: 4
enforce_eager: true
gpu_memory_utilization: 0.40
enable_prefix_caching: false
async_engine: true
batched: false
zero_reward_on_non_stop: false
~~~

The validated memory-safe policy settings are applied identically to both
arms: gradient checkpointing enabled, FSDP CPU offload enabled, Torch compile
disabled, and no hidden per-arm memory setting. Exact resolved values must be
checked before update 1.

## 7. Hindsight critic contract

The critic is a frozen read-only Qwen3-8B inference pass. It runs after the
student rollout engine is destroyed and before the policy update; it is never
resident concurrently with the student rollout engine. It receives only the
task prompt, ordered completed turn actions, ordered environment observations,
and terminal verifier outcome.

The output is one strict JSON array per trajectory, with exactly one object per
turn and exactly these keys:

~~~json
{"turn_index": 0, "credit_score": 0.0, "uncertainty": 0.0}
~~~

The frozen bounds are credit_score in [-1,1] and uncertainty in [0,1]. The
parser rejects missing, duplicate, non-finite, out-of-range, wrong-index,
wrong-length, or extra-key records. An invalid trajectory falls back to the
original episode advantage and increments a visible fallback counter.

The critic-only runtime contract is:

~~~yaml
max_input_length: 4096
effective_max_model_len: 4224
max_generate_length: 128
temperature: 0.0
top_p: 1.0
top_k: -1
min_p: 0.0
min_tokens: 1
guided_json_schema: exact_turn_count_and_frozen_fields
skip_special_tokens: false
~~~

The 4224 capacity is the recorded pre-update engineering correction for the
validated critic prompt length. It does not change prompt semantics, score
definition, or sampling temperature. Guided decoding enforces the frozen wire
schema; it does not supply a new credit signal.

## 8. Frozen credit transforms

For both arms, with beta=0.5, turn_clip=1.0, and eps=1e-6:

~~~text
z_turn = clip((credit_score - mean(credit_score)) /
              (std(credit_score) + 1e-6), -1, 1)
A_turn = A_episode * (1 + 0.5 * z_turn)
~~~

For the hierarchical arm only, with lambda=0.5 and epsilon_w=0.2:

~~~text
Delta[k,j]      = stop_grad(log P_teacher - log P_student)
raw_weight[k,j] = exp(sign(A_turn[k]) * Delta[k,j])
r[k,j]          = 0.5 + 0.5 * clip(raw_weight[k,j], 0.8, 1.2)
A_token[k,j]    = A_turn[k] * r[k,j]
~~~

The direction is sign(A_turn), never sign(A_episode). Teacher delta is
detached. Action-only loss_mask=1 spans receive credit; observation/template
spans remain zero; zero-credit turns remain zero; no post-transform
renormalization is allowed. The hindsight arm broadcasts A_turn across action
tokens without teacher refinement.

## 9. Schedule and checkpoint semantics

The exact paired run order is frozen before update 1 and alternates condition
order by seed:

~~~text
seed 151: hindsight, hierarchical
seed 163: hierarchical, hindsight
seed 173: hindsight, hierarchical
seed 181: hierarchical, hindsight
seed 191: hindsight, hierarchical
~~~

The schedule is otherwise identical across arms: six tasks per update, four
rollouts per task, one update epoch per batch, ten updates, and no duplicate
task rows beyond the predeclared schedule.

Every successful run must produce exactly one semantic final export:

~~~text
update_10_final/
~~~

Metadata must prove completed_optimizer_updates=10 and policy_update_steps=10,
plus initialization identity, resolved-config hash, tokenizer/config/index
hashes, per-shard SHA256, condition, seed, source revision, and timestamp.
global_step_* names are not endpoint semantics.

Checkpoint policy is max_ckpts_to_keep=1; intermediate optimizer/trainer state
becomes cleanup-eligible only after final export, independent real
loader/forward/minimal-generation loadability PASS, hash capture, and compact
evidence archival. No final export may be deleted during Formal v2.

## 10. Blind evaluation

Blind evaluation begins only after all 10 runs complete and all 10 final
exports pass independent loadability. It is student-only: no critic, teacher
forward, guideline metadata, or optimizer update. Use evaluation seeds
[233, 239, 241, 251] and the same tokenizer/chat template and rollout limits.
The total is 12 blind tasks × 4 evaluation seeds × 10 final models = 480
trajectories.

For every model, compute success rate separately for each blind task and then
average task rates equally. Pooled trajectory accuracy is secondary only.

## 11. Primary analysis and statistics

For each training seed s:

~~~text
SR_hindsight,s       = equal-task mean of the 12 blind task rates
SR_hierarchical,s    = equal-task mean of the 12 blind task rates
Delta_s              = SR_hierarchical,s - SR_hindsight,s
mean_Delta           = mean over the five paired training seeds
~~~

The primary unit is the paired training seed. Task and evaluation trajectories
are nested measurement units, not independent training replicates.

The analyzer must be committed before the first blind evaluation trajectory and
must validate task identity, run identity, checkpoint semantics, duplicates,
and evaluation seeds. The 95% interval is a paired hierarchical percentile
bootstrap with exactly 10,000 resamples and RNG seed 20260917:

1. sample five training-seed pairs with replacement;
2. within each selected pair, sample the 12 tasks with replacement;
3. within each selected task, sample the four paired evaluation-seed cells with
   replacement;
4. preserve Hindsight/Hierarchical pairing at every level;
5. compute the equal-task mean delta for each resample;
6. use the 2.5th and 97.5th percentiles.

Also report the exact paired sign-flip distribution over 2^5 seed-level sign
assignments as a small-sample diagnostic, not as a pooled trajectory test.

Required secondary outputs include per-seed and per-task rates/deltas,
evaluation-seed breakdown, floor/ceiling/learnable strata, training reward
trajectory/AUC, final-five-update reward, pass@4, changed action-token
fraction, effective multiplier distribution, turn-credit variation,
teacher/student delta, critic fallback/invalid ratio, finite-tensor checks,
gradient norms, wall-clock/teacher overhead, and all loadability/hash evidence.

Interpretation is frozen:

- POSITIVE_INCREMENTAL_SUPPORT: mean delta >= +5 pp, bootstrap lower bound
  above zero, and at least 4/5 seed deltas nonnegative;
- NEGATIVE_INCREMENTAL_SUPPORT: bootstrap upper bound below zero, or mean delta
  <= -5 pp with at least 4/5 seed deltas negative;
- INCONCLUSIVE: all other outcomes.

The primary endpoint always retains floor and ceiling tasks. For secondary
strata, a task is floor if both arms have pooled success rate 0, ceiling if
both have pooled success rate 1, and learnable otherwise.

## 12. Failure, recovery, and amendments

Before update 1 require: complete exclusion and identity procedure, zero-update
formula/mask/teacher alignment, critic JSON contract, config equivalence,
analyzer preflight, and storage gate.

If a run fails before an optimizer update, it may be retried only with an
append-only engineering record and the same frozen arm, seed, schedule, model,
sampling, optimizer, and endpoint. If a run has produced an optimizer update
but its integrity cannot be proven, it is invalid and restarts from the
original Qwen3-8B initialization; it must not be resumed from partial state or
counted in final analysis.

No task, seed, guideline, critic prompt, coefficient, learning rate, sampling
parameter, update budget, arm order, or endpoint may change in response to a
reward or metric.

Allowed append-only amendments are limited to materialized task/artifact
hashes under this procedure, pre-update resource/runtime recovery that leaves
scientific settings unchanged, demonstrable pre-outcome integrity fixes, and
run-level failure/restart ledger entries. No amendment may authorize an
adaptive task-pool extension, new seed, new hyperparameter, new endpoint, or
post-hoc analyzer change.

## 13. Storage policy and hard gates

The latest free-space input is:

~~~text
free_bytes = 540,981,354,496
~~~

The frozen planning budget is:

~~~text
final exports:       327,789,059,760 B
non-export reserve:   56,193,394,688 B
minimum free gate:   383,982,454,448 B
planning margin:     156,998,900,048 B
~~~

The reserve includes 20 task environments, one active-run scratch reserve,
evaluation/log space, and 40 GB safety headroom. It is a planning estimate;
the measured post-staging environment inventory supersedes it only before any
update and must be recorded append-only.

All mutable paths remain below /mnt/data/ywj/formal_v2/; no system directory,
global cache, or other user's file/process may be changed. Train one arm/seed
at a time. After each run, write update_10_final, metadata, hashes, and
independent loadability evidence; archive compact evidence; then delete only
superseded optimizer/intermediate state. Re-check the remaining-run budget
before opening the next run.

The hard no-new-run condition is:

~~~text
free_bytes < remaining_final_export_bytes + 56,193,394,688
~~~

The emergency low-disk stop threshold is 60,000,000,000 free bytes while a run
is active. Stop at a safe write boundary, do not start another run, and do not
use global cleanup.

## 14. Completion boundary

The companion manifest is
docs/evidence/formal_v2/formal_v2_frozen_manifest.json.

At this design-only stage it records the protocol, known hashes, counts, and
the fact that actual task identities and resolved configs are not materialized.
A later append-only materialization amendment must populate those hashes before
reward screening or training. Formal v2 remains TRAINING_NOT_STARTED,
EVALUATION_NOT_STARTED, and BLIND_REWARD_NOT_INSPECTED until all pre-update
gates pass.
