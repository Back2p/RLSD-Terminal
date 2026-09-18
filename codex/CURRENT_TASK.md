# CURRENT TASK — Formal v2.1 TermiGen Preregistration Freeze (DESIGN ONLY — NO MODEL / NO TASK MATERIALIZATION)

> Canonical Supervisor instruction after `adf3efd13a29690928a72f31368f83591f3d3b3e`.
> The TermiGen source/runtime engineering gate is complete: four dependency families passed offline build/import, persistent multi-turn state, pristine verifier reward=0, reset isolation, and teardown.
> This task freezes the **scientific protocol and deterministic materialization procedure only**.
> Do not select Formal-v2.1 task identities, do not run Qwen, and do not start training/evaluation.

## 0. Required inputs

Read and cite in the new preregistration:

- `docs/46_FORMAL_V2_PREREGISTRATION.md` — previous Formal-v2 scientific design;
- `docs/48_FORMAL_V2_VERIFIER_GATE_CORRECTION.md` — Formal-v2 true data-gate closure;
- `docs/50_FORMAL_V21_DATA_SOURCE_RECOVERY_AUDIT.md`;
- `docs/53_FORMAL_V21_TERMIGEN_SOURCE_AND_RUNTIME_AUDIT.md`;
- `docs/57_FORMAL_V21_TERMIGEN_REAL_CANARY_RETRY.md`;
- `docs/58_FORMAL_V21_TERMIGEN_PERSISTENT_ADAPTER_SMOKE.md`;
- `docs/59_FORMAL_V21_TERMIGEN_RUNTIME_BREADTH_GATE.md`;
- `docs/evidence/formal_v21/termigen_dev_freeze.json`;
- `docs/evidence/formal_v21/termigen_runtime_breadth_results.json`.

Frozen TermiGen source:
- repo: `ucsb-mlsec/terminal-bench-env`
- commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- metadata-complete tasks: 3,566
- already frozen DEV-only tasks: 12
- untouched metadata-complete pool before Formal-v2.1 materialization: 3,554
- shipped executable/reference witnesses: 0
- shipped successful trajectories: 0

Current server free space:
`534243438592` bytes.

No current target-model outcome exists for any future Formal-v2.1 identity.

---

# 1. Deliverables

Create:

1. `docs/60_FORMAL_V21_TERMIGEN_PREREGISTRATION.md`
2. `docs/evidence/formal_v21/formal_v21_frozen_manifest.json`

The document and manifest must agree exactly.

Status at completion:

`FROZEN_PROTOCOL_PENDING_DEV_INTEGRATION_AND_MATERIALIZATION`

This task itself must leave:
- target-model rollouts = 0;
- critic forwards = 0;
- teacher forwards = 0;
- optimizer updates = 0;
- formal evaluation trajectories = 0;
- confirmatory identities selected = 0.

Do not create actual blind/train task lists in this task.

---

# 2. Primary question and estimand

Freeze the primary question as:

> 在已经使用 outcome-aware Hindsight turn-level credit 的前提下，加入冻结的 privileged-teacher RLSD action-token refinement，是否能在新的 TermiGen task source、fresh paired seeds 和 blind tasks 上带来稳定的额外成功率收益？

Primary comparison:

```text
Hierarchical (Hindsight turn credit + RLSD token refinement)
-
Hindsight turn credit
```

Primary estimand:
mean paired blind-task success-rate difference across five paired training seeds.

Task16 remains historical Endless-style pilot/gating evidence only.
Do not pool Task16 and Formal-v2.1 observations.

---

# 3. Arms — freeze TWO arms, not three

Formal-v2.1 has exactly two fresh arms:

1. `hindsight`
2. `hierarchical`

Do **not** add a fresh GRPO arm.

The preregistration must explicitly record both reasons:

### Scientific reason
The confirmatory estimand is the **incremental RLSD effect conditional on Hindsight turn credit**. A fresh GRPO arm is secondary context and is not required to identify that estimand.

### Hard storage reason
Use the previously measured mean final export estimate:

```text
32,778,905,976 B / final model
```

Two arms × five seeds:
```text
10 finals = 327,789,059,760 B
current free = 534,243,438,592 B
free after finals alone ≈ 206,454,378,832 B
```

Three arms × five seeds:
```text
15 finals = 491,683,589,640 B
free after finals alone = 42,559,848,952 B
```

That is already below the 60,000,000,000 B emergency floor **before** task SIFs, active-run scratch, logs, and evaluation artifacts. Therefore a 3-arm Formal-v2.1 is operationally prohibited under the no-new-storage constraint.

Historical Task16 GRPO may be shown descriptively but never used as a same-protocol comparator.

---

# 4. Frozen seeds, workload, and schedule

Retain the previous Formal-v2 design unless explicitly changed below.

Training seeds:

```text
[151, 163, 173, 181, 191]
```

Evaluation seeds:

```text
[233, 239, 241, 251]
```

Freeze:

| Quantity | Value |
|---|---:|
| Arms | 2 |
| Training seeds per arm | 5 |
| Selected training tasks | 6 |
| Primary blind tasks | 12 |
| Sealed blind alternates | 2 |
| Optimizer updates/run | 10 |
| Rollouts/task/update | 4 |
| Training trajectories/run | 240 |
| Total training trajectories | 2,400 |
| Eval seeds/model/task | 4 |
| Final blind trajectories | 480 |

Run order:

```text
151: hindsight -> hierarchical
163: hierarchical -> hindsight
173: hindsight -> hierarchical
181: hierarchical -> hindsight
191: hindsight -> hierarchical
```

No early stopping, extra updates, seed deletion, or arm reordering based on reward.

---

# 5. Frozen source universe and identity ordering

Source commit is immutable:

`03bddac74ada2fa344df0e93b4a3ace2034294d1`

Candidate universe:
all metadata-complete Harbor task directories at that commit, excluding:

1. all 12 tasks in `termigen_dev_freeze.json`;
2. any task whose exact task ID or exact task-tree hash collides with an excluded DEV task;
3. any duplicate task-tree hash already retained earlier in the ordered universe;
4. any globally excluded prior project identity/hash collision if such a collision is actually found.

Freeze ordering salt:

`formal-v21-termigen-confirmatory-v1`

For each remaining candidate compute:

```text
order_key = SHA256(
  "formal-v21-termigen-confirmatory-v1\n"
  + source_commit + "\n"
  + task_id + "\n"
  + task_tree_sha256
)
```

Sort ascending by:
1. `order_key`
2. task ID as deterministic tie-break

No source difficulty, task name, runtime family, verifier content, model result, or human preference may affect this order.

The materialization task must later record the full ordered-universe manifest hash before the first candidate build.

---

# 6. Mandatory DEV-only integration gate BEFORE confirmatory materialization

Formal-v2.1 task materialization cannot begin until a separate DEV-only integration gate passes.

This gate may use only already-frozen DEV identities.

It must validate the real Qwen/SkyRL path with **no optimizer update**:

1. real Qwen3-8B tokenizer/chat template;
2. SkyRL multi-turn rollout -> `TermiGenSifEnv`;
3. model action extraction -> exact environment command text;
4. flattened real response token IDs;
5. `loss_mask=1` exactly on student-generated action-token spans;
6. observation/template tokens `loss_mask=0`;
7. real `build_trajectory_provenance(...)` round-trip;
8. frozen teacher scores the **same already-sampled student action tokens**;
9. teacher target IDs exactly equal student response IDs;
10. Hindsight critic post-hoc JSON contract;
11. zero-update hierarchical advantage computation remains finite and action-only;
12. no optimizer update.

## 6.1 Critical verifier-isolation requirement

The current engineering adapter mounted frozen tests at `/tests` during the whole DEV episode. That was acceptable for scripted runtime validation but is **not acceptable for formal actor rollouts**.

Before any real DEV model rollout in the integration gate, implement and validate:

- during student `step()` interaction, verifier/tests are absent or inaccessible to the actor;
- the actor cannot read `/tests/test.sh`, verifier source, or reward artifacts;
- verifier material is injected/mounted only inside `verify()` after the final student action, or executed through an equivalent isolated verifier sidecar;
- no further student action occurs after verifier exposure;
- blind/student prompts contain no verifier text;
- teacher-only privileged processing may access verifier files only outside the student interaction channel.

Add an explicit DEV leakage assertion such as a student-phase runtime check that `/tests/test.sh` is not visible.

If safe verifier isolation cannot be established, status is:
`BLOCKED_VERIFIER_ISOLATION`
and Formal-v2.1 cannot materialize confirmatory tasks.

Generic pre-outcome engineering fixes are allowed only on DEV identities and must be append-only documented.
No future confirmatory identity may be touched by this integration gate.

---

# 7. Structural qualification procedure — no model

Only after the DEV integration gate passes, Formal-v2.1 materialization may start.

For candidates in frozen order, structural qualification is model-free.

A candidate is `STRUCTURALLY_QUALIFIED` only if ALL pass:

1. exact source commit;
2. exact task-tree hash recorded;
3. exact Dockerfile/instruction/test hashes recorded;
4. local immutable `linux/amd64` image build succeeds with the frozen Dockerfile unchanged;
5. archive SHA256/bytes verify;
6. server offline import to project-owned SIF succeeds using the validated
   `--ignore-subuid --fakeroot` path;
7. SIF hash/bytes recorded;
8. persistent TermiGen episode starts;
9. harmless multi-turn marker persists across at least two separate steps;
10. student-phase verifier-isolation assertion passes;
11. pristine verifier is runnable and produces numeric `reward.txt=0`;
12. teardown leaves zero task-owned instances;
13. fresh reset removes the prior marker.

No target model, critic, teacher, or optimizer is used.

Task-specific repair is forbidden.
Do not edit Dockerfiles, dependency versions, tests, or task semantics.

A structural failure is recorded and skipped according to the frozen order.
It is not replaced by human choice.

The protocol must state explicitly:

> TermiGen does not ship an executable reference witness in the audited Harbor tree. Structural qualification therefore proves runtime/verifier integrity and pristine-unsolved state, not semantic solvability. Formal-v2.1 claims are scoped accordingly.

---

# 8. Blind reservation — BEFORE any target-model reward screening

Scan frozen ordered candidates sequentially until 14 candidates have passed the structural qualification.

Freeze immediately:

- first 12 structurally-qualified identities -> `BLIND_PRIMARY`;
- next 2 -> `BLIND_ALTERNATE`.

Commit/push the blind identity/artifact manifest **before any Qwen3-8B reward rollout on any non-DEV Formal-v2.1 candidate**.

The blind 14 receive:
- no base-model screen;
- no model prompt debug;
- no teacher guideline;
- no critic smoke;
- no optimizer/training rollout.

Blind replacement:
- alternate 1 then alternate 2, frozen order only;
- allowed only for demonstrable artifact corruption or infrastructure integrity failure discovered before any model trajectory on that blind task;
- never for reward, difficulty, apparent learnability, floor/ceiling behavior, or task length.

If both alternates are exhausted, protocol blocks rather than drawing a new blind task.

---

# 9. Training-screen window — fixed 48 structurally-qualified candidates

After blind freeze, continue the same frozen candidate order.

Collect the **next 48 structurally-qualified candidates**.
This is the entire training-screen window.

Do not stop collecting because six eventual qualifiers are found.
Do not extend beyond 48 inside this protocol.

For all 48 candidates, run exactly:

```text
model: original read-only Qwen3-8B
optimizer: none
teacher: none
critic: none
screen seed: 42
independent rollouts/candidate: 8
rollout/runtime config: same frozen student config as training
qualification: verifier successes 2/8 through 6/8 inclusive
```

Process all 48.

Training selection:
- choose the first six qualifying candidates in the frozen order;
- if fewer than six of 48 qualify -> `BLOCKED_TRAIN_POOL`;
- no adaptive threshold change;
- no second window;
- no extra candidates.

Every screened candidate becomes permanently `TRAIN_SCREEN_CONSUMED` for Formal-v2.1 blind evaluation.
Only the selected six are used for training.

Rejected/nonselected screening SIFs may be deleted **only after** compact identity, build/import hashes, screening results, and regeneration provenance are sealed. This cleanup rule must be preregistered as storage management, not outcome editing.

---

# 10. Student visibility and prompt boundary

Student may receive only:

- task instruction/user prompt;
- normal chat/system template;
- prior student actions;
- environment observations returned by the isolated adapter.

Student must NOT receive or access:

- verifier/test files;
- reward file;
- training privileged guideline;
- teacher metadata/log-probs;
- Hindsight critic output;
- blind identity labels;
- source-side hidden verifier metadata.

The same boundary applies during training screening, training rollout, and blind evaluation.

---

# 11. Privileged guideline and teacher contract

TermiGen audited source has no official executable reference witness.

For each of the six selected **training** tasks only, create exactly one frozen abstract privileged guideline before update 1.

Allowed guideline source material:

- task instruction;
- task.toml / static task metadata;
- static environment files;
- frozen verifier/tests.

Forbidden:

- any student rollout/action;
- model success/failure trace;
- screening command trace;
- Hindsight critic output;
- optimizer state;
- successful student trajectory;
- blind task material.

The guideline generator prompt/revision/model/sampling config must be frozen and hashed before use.
Recommended deterministic generator:
frozen read-only Qwen3-8B, temperature 0.

The guideline is teacher-only.

Hindsight arm:
- never receives guideline or teacher logits.

Hierarchical arm:
- frozen teacher receives the guideline only in the post-hoc scoring forward;
- teacher scores exactly the already-sampled student action tokens;
- no replacement trajectory generation;
- teacher target token IDs must exactly equal student sampled response IDs.

No guideline is ever generated for blind tasks.

---

# 12. Frozen runtime/model identities

Carry forward:

| Component | Frozen identity |
|---|---|
| Student init | `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B` |
| SkyRL | `fc591709e31e215c0147db748cb03208bb1c9e8b` |
| RLSD reference | `aca313b978de4fb3a509ddf1831bf61fe597a2eb` |
| TermiGen source | `03bddac74ada2fa344df0e93b4a3ace2034294d1` |
| Python | 3.12.14 |
| Ray | 2.44.0 |
| PyTorch | 2.7.0+cu128 |
| vLLM | 0.9.2 |
| Apptainer | project-owned 1.5.3, validated `--ignore-subuid --fakeroot` |
| Adapter | project `TermiGenSifEnv`, exact execution commit/hash to be appended before materialization |

The exact post-isolation adapter commit, launcher, resolved configs, tokenizer hashes, package lock, and analyzer hash must be append-only frozen before update 1.

Server repo sync may continue using complete Git bundle -> separate project-owned checkout while SSH auth is unavailable.
Never modify the old dirty checkout.

---

# 13. Student rollout and optimizer config

Carry forward the Formal-v2 frozen values:

```yaml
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
```

vLLM:

```yaml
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
```

Carry forward:
- gradient checkpointing enabled;
- FSDP CPU offload enabled;
- torch compile disabled;
- no per-arm hidden setting differences.

Exact resolved values are checked before update 1.

---

# 14. Hindsight and RLSD formulas — unchanged

Freeze the same Hindsight critic contract and strict JSON parsing as Formal-v2.

Turn credit:

```text
z_turn = clip((credit_score - mean) / (std + 1e-6), -1, 1)
A_turn = A_episode * (1 + 0.5 * z_turn)
```

Hierarchical arm only:

```text
Delta = stop_grad(log P_teacher - log P_student)
raw = exp(sign(A_turn) * Delta)
r = 0.5 + 0.5 * clip(raw, 0.8, 1.2)
A_token = A_turn * r
```

Freeze:
- `beta=0.5`;
- `turn_clip=1.0`;
- `eps=1e-6`;
- `lambda=0.5`;
- token clip = 0.2;
- sign source = `A_turn`;
- action spans only;
- observation/template positions zero credit;
- zero-credit turn remains zero;
- no post-transform renormalization;
- teacher delta detached.

---

# 15. Checkpoints and storage

Final semantic endpoint per run:

`update_10_final/`

All 10 final exports must be retained through blind evaluation and final analysis.

Use:
- `max_ckpts_to_keep=1`;
- sequential runs;
- intermediate optimizer/trainer state cleanup only after:
  - final export complete;
  - independent loadability PASS;
  - minimal forward/generation PASS;
  - shard/config/tokenizer hashes sealed.

No final export deletion during Formal-v2.1.

Current planning input:

```text
free_bytes = 534,243,438,592
10 final exports = 327,789,059,760
non-export reserve = 56,193,394,688
minimum start gate = 383,982,454,448
planning margin = 150,260,984,144
emergency active-run floor = 60,000,000,000
```

Before update 1, recompute actual retained Formal-v2.1 SIF bytes and free space.

Hard no-new-run condition:

```text
free_bytes < remaining_final_export_bytes + 56,193,394,688
```

Task image storage policy:

- selected 6 training SIFs: retain;
- 12 primary blind + 2 alternates SIFs: retain;
- relay archives may be deleted after verified SIF import + SHA/bytes/loadability evidence;
- structurally rejected or screened-nonselected SIFs may be deleted only after compact evidence/regeneration provenance is sealed;
- do not delete any prior scientific experiment asset.

All mutable Formal-v2.1 outputs remain under project-owned `/mnt/data/ywj`.

---

# 16. Blind evaluation

Blind evaluation starts only after all 10 runs have completed and all final exports independently load.

Student-only:
- no critic;
- no teacher;
- no guideline;
- no optimizer.

For every cell:
- fresh clean TermiGen episode;
- verifier hidden during student turns;
- verifier injected only after final student action;
- no environment state reuse across eval cells.

Total:

```text
12 tasks × 4 eval seeds × 10 final models = 480 trajectories
```

Primary task rate:
equal mean over four eval seeds.

Model score:
equal mean over 12 task rates.

Pooled trajectory accuracy is secondary only.

---

# 17. Primary analysis and interpretation

Carry forward Formal-v2 exactly.

For training seed `s`:

```text
Delta_s = SR_hierarchical,s - SR_hindsight,s
mean_Delta = mean(Delta_s across 5 paired seeds)
```

Primary unit = paired training seed.

95% paired hierarchical percentile bootstrap:
- 10,000 resamples;
- RNG seed `20260917`;
- resample training-seed pairs;
- then paired tasks;
- then paired eval-seed cells;
- preserve arm pairing at every level.

Also report exact 2^5 paired sign-flip diagnostic.

Interpretation:

`POSITIVE_INCREMENTAL_SUPPORT` iff ALL:
- mean delta >= +5 percentage points;
- bootstrap lower bound > 0;
- at least 4/5 seed deltas >= 0.

`NEGATIVE_INCREMENTAL_SUPPORT` iff:
- bootstrap upper bound < 0;
  OR
- mean delta <= -5 pp and at least 4/5 seed deltas < 0.

Else:
`INCONCLUSIVE`.

Floor/ceiling tasks remain in the primary endpoint.

Required secondary diagnostics retain the previous Formal-v2 mechanism/runtime list.

---

# 18. Failure/amendment rules

No scientific parameter may change in response to:
- reward;
- success rate;
- training curve;
- blind result;
- teacher effect;
- critic output.

Allowed append-only pre-update amendments:
- exact materialized task/artifact hashes under this procedure;
- generic DEV-proven engineering repair with scientific semantics unchanged;
- storage/runtime recovery that does not change arm/task/seed/model/sampling/optimizer endpoint;
- failed-run restart ledger with same frozen configuration.

Forbidden adaptive changes:
- new arm;
- new seed;
- new task-screen window after 48;
- changed qualification threshold;
- changed learning rate;
- changed rollout budget;
- changed credit coefficients;
- post-hoc analyzer change;
- replacement of blind tasks due difficulty/reward.

If a uniform infrastructure defect is discovered **after Formal-v2.1 candidate materialization begins but before any non-DEV target-model rollout**, stop and append an amendment; do not silently patch and continue.

If discovered after target-model screening/training starts, stop and require Supervisor review; do not rewrite candidate identities based on outcomes.

---

# 19. Manifest requirements

`formal_v21_frozen_manifest.json` must include at minimum:

- protocol status;
- parent evidence commits;
- source commit;
- DEV exclusion manifest SHA/hash counts;
- untouched pool count = 3554;
- ordering salt + exact order-key formula;
- no actual confirmatory identities selected;
- two arms;
- seed lists;
- workload;
- 48-candidate training-screen window;
- 2/8..6/8 qualification;
- mandatory DEV Qwen/SkyRL integration gate;
- mandatory verifier-isolation gate;
- runtime/model pins;
- credit coefficients;
- analysis thresholds/bootstrap seed;
- storage numbers;
- training/evaluation/model-call counters all zero.

The manifest should explicitly say:

`task_identity_status = "NOT_MATERIALIZED"`

and:

`training_status = "NOT_STARTED"`

`evaluation_status = "NOT_STARTED"`

---

# 20. Completion boundary

This task ends after the preregistration + manifest are committed/pushed.

Do NOT:
- execute the DEV Qwen/SkyRL integration gate yet;
- build any additional task image;
- compute the ordered candidate universe on outcomes;
- select blind identities;
- run training-screen reward;
- generate privileged guidelines;
- start optimizer/training;
- run blind evaluation.

Completion format:

```text
Formal v2.1 TermiGen preregistration freeze complete.

Commit: <sha>
Overall: FROZEN_PROTOCOL_PENDING_DEV_INTEGRATION_AND_MATERIALIZATION
Arms: 2 (hindsight, hierarchical)
Fresh GRPO arm: NO
Primary estimand: Hierarchical - Hindsight
Source: TermiGen @ 03bddac74ada2fa344df0e93b4a3ace2034294d1
Untouched candidate pool before materialization: 3554
DEV integration gate required: YES
Verifier isolation required: YES
Blind primary/alternates: 12 / 2
Training-screen window: 48 structurally-qualified candidates
Training qualification: 2/8..6/8
Selected training tasks: 6
Training seeds: [151,163,173,181,191]
Optimizer updates/run: 10
Target-model rollouts executed in this task: 0
Optimizer updates: 0
Confirmatory identities selected: 0
Training started: NO
Evaluation started: NO
Report: docs/60_FORMAL_V21_TERMIGEN_PREREGISTRATION.md
Manifest: docs/evidence/formal_v21/formal_v21_frozen_manifest.json
```
