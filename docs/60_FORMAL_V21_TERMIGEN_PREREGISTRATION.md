# Formal v2.1 TermiGen Preregistration

状态：**FROZEN_PROTOCOL_PENDING_DEV_INTEGRATION_AND_MATERIALIZATION**

本文件冻结 Formal v2.1 的科学问题、任务身份生成规则、两臂训练协议、blind reservation、分析方法和存储边界。当前任务仅完成 design-only freeze：

- target-model rollouts：0
- critic forwards：0
- teacher forwards：0
- optimizer updates：0
- formal evaluation trajectories：0
- confirmatory identities selected：0

本文件不选择任何正式 blind/training task，不执行 DEV Qwen/SkyRL integration gate，不启动训练或 evaluation。

## 1. Evidence basis

本 preregistration 继承并明确引用以下已封存证据：

| Evidence | Commit | SHA256 |
|---|---|---|
| [Formal v2 preregistration](46_FORMAL_V2_PREREGISTRATION.md) | `9be792471075425e4ca64618e8b661465c08754b` | `00c77d02cf2ad66d666922ba95b79a96028990200fd9e18098732bce789c4580` |
| [Formal v2 verifier gate correction](48_FORMAL_V2_VERIFIER_GATE_CORRECTION.md) | `3be880c8314cd85e6a2999a533b312a9fb9e8ef5` | `c974d002016d01ce8c40d534925724b470f8ef129c88187cb222ea176053f0b3` |
| [Formal v2.1 data-source recovery audit](50_FORMAL_V21_DATA_SOURCE_RECOVERY_AUDIT.md) | `8fc667a24e02a91441381e463a0d0d75e735ebfa` | `f0f44f7981ecd55723b78a315d3f047ed57850fbf9205e6b93c8ab11451fef7b` |
| [TermiGen source/runtime audit](53_FORMAL_V21_TERMIGEN_SOURCE_AND_RUNTIME_AUDIT.md) | `5ad861b78ab0161aea15642ac79553eed2669bad` | `9598936b9b64be0b0e9aa24eba7a95f4d37f067242cf4c56eea51360254d0782` |
| [TermiGen real canary retry](57_FORMAL_V21_TERMIGEN_REAL_CANARY_RETRY.md) | `6e0c427065cc85660f955aedc36293c490901c8e` | `19ee872dd46e857bb1af8c24ca50267a5e3288ed61360388ec4a930e44285b14` |
| [Persistent adapter smoke](58_FORMAL_V21_TERMIGEN_PERSISTENT_ADAPTER_SMOKE.md) | `93d38a85e56580c8302b6001e2ea0ed3b8386a25` | `bde6ca5e1d3bbfd9dd2ec3004173696c1faf2523d6f25efbc59b227bd1d42f50` |
| [Runtime breadth gate](59_FORMAL_V21_TERMIGEN_RUNTIME_BREADTH_GATE.md) | `adf3efd13a29690928a72f31368f83591f3d3b3e` | `fac00b16ba0e04b3c33d6c5dab558ca757e67e58e32a4233fd4795df72e00e19` |
| [DEV exclusion manifest](evidence/formal_v21/termigen_dev_freeze.json) | `f3272d6fb6af6aaae9e59b6bd041ea1d3fad51bb` | `9094659a2a54a9c4cbb40236b6f0d6821438e215006f9a21248b0143ef1fcd3f` |
| [Runtime breadth results](evidence/formal_v21/termigen_runtime_breadth_results.json) | `adf3efd13a29690928a72f31368f83591f3d3b3e` | `189ad03bcb48edee5b5a1d2923122bae6ecad347ced853c0404c183eb526c9a6` |

## 2. Primary question and estimand

Formal v2.1 asks:

> 在已经使用 outcome-aware Hindsight turn-level credit 的前提下，加入冻结的 privileged-teacher RLSD action-token refinement，是否能在新的 TermiGen task source、fresh paired seeds 和 blind tasks 上带来稳定的额外成功率收益？

Primary comparison:

```
Hierarchical (Hindsight turn credit + RLSD token refinement)
-
Hindsight turn credit
```

The primary estimand is the mean paired blind-task success-rate difference across five paired training seeds:

```
Delta_s = SR_hierarchical,s - SR_hindsight,s
mean_Delta = mean(Delta_s across the five paired seeds)
```

Task16 remains historical Endless-style pilot/gating evidence only. Task16 and Formal v2.1 observations are never pooled.

## 3. Arms

Formal v2.1 has exactly two fresh arms:

1. `hindsight`: GRPO with outcome-aware Hindsight turn-level credit.
2. `hierarchical`: Hindsight turn-level credit plus privileged-teacher RLSD action-token refinement.

No fresh GRPO arm is included.

This is fixed for two independent reasons:

- Scientific: the confirmatory estimand is the incremental RLSD effect conditional on Hindsight turn credit; a fresh GRPO arm is not required to identify it.
- Storage: the measured mean final export is `32,778,905,976 B`. Two arms × five seeds require ten final exports, while three arms × five seeds would leave only `42,559,848,952 B` after final exports, below the `60,000,000,000 B` emergency floor before SIFs, scratch, logs, and evaluation artifacts.

## 4. Frozen workload

Training seeds:

```
[151, 163, 173, 181, 191]
```

Evaluation seeds:

```
[233, 239, 241, 251]
```

| Quantity | Frozen value |
|---|---:|
| Fresh arms | 2 |
| Training seeds per arm | 5 |
| Selected training tasks | 6 |
| Primary blind tasks | 12 |
| Sealed blind alternates | 2 |
| Optimizer updates per run | 10 |
| Rollouts per task per update | 4 |
| Training trajectories per run | 240 |
| Total training trajectories | 2,400 |
| Evaluation seeds per model/task | 4 |
| Final blind trajectories | 480 |

Frozen run order:

```
151: hindsight -> hierarchical
163: hierarchical -> hindsight
173: hindsight -> hierarchical
181: hierarchical -> hindsight
191: hindsight -> hierarchical
```

There is no early stopping, extra update, seed deletion, or arm reordering based on reward.

## 5. Source universe and deterministic identity ordering

Frozen source:

- repository: `ucsb-mlsec/terminal-bench-env`
- commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- metadata-complete tasks: 3,566
- already frozen DEV-only tasks: 12
- untouched metadata-complete pool before materialization: 3,554
- shipped executable/reference witnesses: 0
- shipped successful trajectories: 0

The candidate universe is all metadata-complete Harbor task directories at the frozen commit, excluding:

1. all 12 tasks in `termigen_dev_freeze.json`;
2. exact task-ID or exact task-tree-hash collisions with excluded DEV tasks;
3. duplicate task-tree hashes already retained in the ordered universe;
4. any actually found globally excluded prior-project identity/hash collision.

The ordering salt is:

```
formal-v21-termigen-confirmatory-v1
```

For each remaining candidate:

```
order_key = SHA256(
  "formal-v21-termigen-confirmatory-v1\n"
  + source_commit + "\n"
  + task_id + "\n"
  + task_tree_sha256
)
```

Sort by `order_key` ascending, with task ID ascending as deterministic tie-break. Source difficulty, task name, runtime family, verifier content, model result, and human preference cannot affect this order.

Before the first candidate build, materialization must record and commit the full ordered-universe manifest hash. No task identity is selected in this preregistration task.

## 6. Mandatory DEV-only Qwen/SkyRL integration gate

Formal v2.1 materialization cannot begin until a separate DEV-only integration gate passes. It may use only the already-frozen DEV identities and must keep optimizer updates at zero.

The gate must validate:

1. real Qwen3-8B tokenizer and chat template;
2. SkyRL multi-turn rollout into `TermiGenSifEnv`;
3. exact model-action extraction into environment command text;
4. flattened real response token IDs;
5. `loss_mask=1` exactly on student-generated action-token spans;
6. `loss_mask=0` on observation/template tokens;
7. real `build_trajectory_provenance(...)` round-trip;
8. frozen teacher scores the same already-sampled student action tokens;
9. teacher target IDs exactly equal student response IDs;
10. strict Hindsight post-hoc JSON contract;
11. finite zero-update hierarchical advantage computation;
12. zero optimizer updates.

### Verifier isolation is a hard gate

The current DEV adapter mounted frozen tests at `/tests` during the scripted runtime smoke. That was acceptable for runtime engineering, but it is not acceptable for formal actor rollouts.

Before any real DEV model rollout, the formal adapter must be changed and validated so that:

- during student `step()`, verifier/tests are absent or inaccessible;
- the actor cannot read `/tests/test.sh`, verifier source, or reward artifacts;
- verifier material is injected/mounted only inside `verify()` after the final student action, or executed by an equivalent isolated verifier sidecar;
- no student action occurs after verifier exposure;
- student/blind prompts contain no verifier text;
- teacher-only privileged processing may access verifier files only outside the student interaction channel.

An explicit student-phase assertion that `/tests/test.sh` is not visible is required. If safe isolation cannot be established, the status is `BLOCKED_VERIFIER_ISOLATION` and no confirmatory task may be materialized.

Any generic pre-outcome engineering repair is DEV-only, append-only documented, and cannot touch future confirmatory identities.

## 7. Structural qualification: model-free

Only after the DEV integration gate passes, candidates are processed in the frozen order. A candidate is `STRUCTURALLY_QUALIFIED` only if all of the following pass:

1. exact source commit;
2. exact task-tree hash;
3. exact Dockerfile, instruction, and test hashes;
4. immutable local `linux/amd64` image build with the frozen Dockerfile unchanged;
5. archive SHA256 and byte verification;
6. project-owned offline SIF import using `--ignore-subuid --fakeroot`;
7. SIF SHA256 and byte verification;
8. persistent TermiGen episode start;
9. harmless marker persistence across at least two separate steps;
10. student-phase verifier-isolation assertion;
11. pristine verifier runnable with numeric `reward.txt=0`;
12. teardown leaves zero task-owned instances;
13. fresh reset removes the prior marker.

Task-specific repair is forbidden. Structural failures are recorded and skipped in frozen order; they are not replaced by human choice.

TermiGen does not ship an executable reference witness in the audited Harbor tree. Structural qualification therefore proves runtime/verifier integrity and pristine-unsolved state, not semantic solvability. Formal v2.1 claims are scoped accordingly.

## 8. Blind reservation before target-model screening

Scan frozen candidates until 14 candidates pass structural qualification. Freeze immediately:

- first 12 structurally qualified identities as `BLIND_PRIMARY`;
- next 2 as `BLIND_ALTERNATE`.

The blind identity/artifact manifest must be committed and pushed before any Qwen3-8B reward rollout on any non-DEV candidate.

Blind tasks receive no base-model screen, model prompt debug, teacher guideline, critic smoke, optimizer rollout, or training rollout.

Replacement is allowed only for demonstrable artifact corruption or infrastructure integrity failure discovered before any model trajectory on that blind task, using alternate 1 then alternate 2 in frozen order. Replacement is never allowed for reward, difficulty, apparent learnability, floor/ceiling behavior, or task length. If both alternates are exhausted, the protocol blocks.

## 9. Fixed 48-candidate training-screen window

After blind freeze, continue the same frozen candidate order and collect the next 48 structurally qualified candidates. This is the entire training-screen window.

Process all 48; do not stop after finding six qualifiers and do not extend the window.

For each of the 48:

- model: original read-only Qwen3-8B;
- optimizer: none;
- teacher: none;
- critic: none;
- screen seed: 42;
- independent rollouts: exactly 8;
- rollout/runtime config: the same frozen student config intended for training;
- qualification: verifier successes from 2/8 through 6/8 inclusive.

Choose the first six qualifying candidates in frozen order. If fewer than six of 48 qualify, status is `BLOCKED_TRAIN_POOL`. There is no adaptive threshold, second window, or extra candidate.

Every screened candidate is permanently `TRAIN_SCREEN_CONSUMED` for Formal v2.1 blind evaluation. Only the selected six are used for training.

Rejected/nonselected screening SIFs may be deleted only after compact identity, build/import hashes, screening results, and regeneration provenance are sealed. This is storage management, not outcome editing.

## 10. Student visibility and privileged guideline boundary

The student may receive only:

- task instruction/user prompt;
- normal chat/system template;
- prior student actions;
- observations returned by the isolated adapter.

The student must not receive or access verifier/test files, reward files, privileged guidelines, teacher metadata/log-probs, Hindsight critic output, blind identity labels, or hidden verifier metadata. This boundary applies to screening, training, and blind evaluation.

For each of the six selected training tasks only, create exactly one frozen abstract privileged guideline before update 1. Allowed sources are task instruction, task.toml/static metadata, static environment files, and frozen verifier/tests. Forbidden sources are any student rollout/action, model screening trace, Hindsight critic output, optimizer state, successful student trajectory, or blind task material.

The guideline generator prompt, revision, model, and sampling configuration must be frozen and hashed before use. The recommended deterministic generator is read-only Qwen3-8B at temperature 0.

The guideline is teacher-only. Hindsight never receives it. The hierarchical teacher receives it only in post-hoc scoring and scores exactly the already-sampled student action tokens; it does not generate a replacement trajectory. No guideline is generated for blind tasks.

## 11. Frozen runtime and model identities

| Component | Frozen identity |
|---|---|
| Student initialization | `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B` |
| SkyRL | `fc591709e31e215c0147db748cb03208bb1c9e8b` |
| RLSD reference | `aca313b978de4fb3a509ddf1831bf61fe597a2eb` |
| TermiGen source | `03bddac74ada2fa344df0e93b4a3ace2034294d1` |
| Python | 3.12.14 |
| Ray | 2.44.0 |
| PyTorch | 2.7.0+cu128 |
| vLLM | 0.9.2 |
| Apptainer | project-owned 1.5.3, validated `--ignore-subuid --fakeroot` |
| Adapter | `TermiGenSifEnv`; verifier-isolated formal adapter pending DEV gate |

The exact post-isolation adapter commit/hash, launcher, resolved configs, tokenizer hashes, package lock, and analyzer hash must be appended and frozen before update 1. The existing breadth execution commit `da3d6bc264f4bf081ffe98a19c113451baf4dd54` is runtime evidence, not the final verifier-isolated formal adapter identity.

## 12. Frozen optimizer and rollout configuration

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
gradient_checkpointing: true
fsdp_cpu_offload: true
torch_compile: false
```

vLLM configuration:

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

## 13. Hindsight and hierarchical credit contract

Turn credit is frozen as:

```
z_turn = clip((credit_score - mean) / (std + 1e-6), -1, 1)
A_turn = A_episode * (1 + 0.5 * z_turn)
```

Hierarchical arm only:

```
Delta = stop_grad(log P_teacher - log P_student)
raw = exp(sign(A_turn) * Delta)
r = 0.5 + 0.5 * clip(raw, 0.8, 1.2)
A_token = A_turn * r
```

Fixed values and invariants:

- `beta=0.5`;
- `turn_clip=1.0`;
- `eps=1e-6`;
- `lambda=0.5`;
- token clip `0.2`;
- sign source is `A_turn`, never `A_episode`;
- action spans only;
- observation/template positions have zero credit;
- zero-credit turns remain zero;
- no post-transform renormalization;
- teacher delta is detached.

## 14. Checkpoints and storage

The final semantic endpoint per run is `update_10_final/`. All ten final exports must be retained through blind evaluation and final analysis.

Frozen storage rules:

- `max_ckpts_to_keep=1`;
- sequential runs;
- intermediate optimizer/trainer state may be cleaned only after final export, independent loadability, minimal forward/generation, and shard/config/tokenizer hashes are sealed;
- no final export deletion during Formal v2.1;
- selected six training SIFs and 14 blind/alternate SIFs are retained;
- relay archives may be deleted after verified SIF import and SHA/byte/loadability evidence;
- rejected/nonselected SIFs may be deleted only after compact evidence and regeneration provenance;
- no prior scientific experiment asset may be deleted.

Planning inputs:

```
free_bytes = 534,243,438,592
mean final export = 32,778,905,976 B
two-arm final exports = 327,789,059,760 B
free after two-arm finals = 206,454,378,832 B
non-export reserve = 56,193,394,688 B
minimum start gate = 383,982,454,448 B
planning margin = 150,260,984,144 B
emergency active-run floor = 60,000,000,000 B
```

Before update 1, recompute actual retained Formal-v2.1 SIF bytes and free space. A run cannot start when:

```
free_bytes < remaining_final_export_bytes + 56,193,394,688
```

All mutable Formal v2.1 outputs remain under project-owned `/mnt/data/ywj`.

## 15. Blind evaluation

Evaluation starts only after all ten runs complete and all final exports independently load.

Evaluation is student-only:

- no critic;
- no teacher;
- no guideline;
- no optimizer.

Each cell uses a fresh clean TermiGen episode. Verifier material is hidden during student turns and injected only after the final student action. Environment state is never reused across evaluation cells.

Total evaluation is:

```
12 tasks × 4 evaluation seeds × 10 final models = 480 trajectories
```

For each model, task rate is the equal mean over the four evaluation seeds. Model score is the equal mean over 12 task rates. Pooled trajectory accuracy is secondary.

## 16. Primary analysis and interpretation

For each training seed `s`:

```
Delta_s = SR_hierarchical,s - SR_hindsight,s
mean_Delta = mean(Delta_s across five paired seeds)
```

Primary unit is the paired training seed.

Use a 10,000-resample paired hierarchical percentile bootstrap with RNG seed `20260917`: resample training-seed pairs, then paired tasks, then paired evaluation-seed cells, preserving arm pairing at every level. Also report the exact `2^5` paired sign-flip diagnostic.

Interpretation is frozen:

- `POSITIVE_INCREMENTAL_SUPPORT` iff mean delta >= +5 percentage points, bootstrap lower bound > 0, and at least 4/5 seed deltas >= 0.
- `NEGATIVE_INCREMENTAL_SUPPORT` iff bootstrap upper bound < 0, or mean delta <= -5 pp and at least 4/5 seed deltas < 0.
- Otherwise: `INCONCLUSIVE`.

Floor/ceiling tasks remain in the primary endpoint.

## 17. Failure and amendment rules

No scientific parameter may change in response to reward, success rate, training curve, blind result, teacher effect, or critic output.

Allowed append-only pre-update amendments:

- exact materialized task/artifact hashes under this procedure;
- generic DEV-proven engineering repair with scientific semantics unchanged;
- storage/runtime recovery that does not change arm, task, seed, model, sampling, optimizer, or endpoint;
- failed-run restart ledger with the same frozen configuration.

Forbidden adaptive changes:

- new arm;
- new seed;
- new screen window after 48;
- changed qualification threshold;
- changed learning rate;
- changed rollout budget;
- changed credit coefficients;
- post-hoc analyzer change;
- blind replacement due to difficulty or reward.

If a uniform infrastructure defect is discovered after materialization begins but before any non-DEV target-model rollout, stop and append an amendment; do not silently patch and continue. If discovered after target-model screening/training starts, stop and require Supervisor review.

## 18. Completion boundary

This preregistration task ends after this document and [the frozen manifest](evidence/formal_v21/formal_v21_frozen_manifest.json) are committed and pushed.

It does not execute the DEV Qwen/SkyRL integration gate, build additional task images, compute the ordered candidate universe, select blind identities, run training-screen reward, generate privileged guidelines, start optimizer/training, or run blind evaluation.

The next authorized step is a separate DEV-only integration gate with explicit verifier isolation. Only after that gate passes may deterministic Formal v2.1 materialization begin.

