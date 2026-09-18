# CURRENT TASK — Formal v2.1 DEV-Only Qwen/SkyRL Integration Gate (ZERO OPTIMIZER)

> Canonical Supervisor instruction after preregistration commit `1a21cd6dd43c6941f709a9cc71aaad932713400b`.
> Formal-v2.1 protocol is frozen. This task executes the mandatory **DEV-only integration gate** required by that preregistration.
> It may use only the already-frozen DEV identity below. It must not materialize or inspect any future Formal-v2.1 confirmatory candidate.

## Overall objective

Validate, end-to-end and with the real frozen Qwen/SkyRL stack:

```text
Qwen3-8B student rollout
-> TermiGen persistent environment
-> isolated final verifier
-> real flattened response IDs + SkyRL loss_mask
-> provenance
-> post-hoc Hindsight critic
-> same-token privileged teacher scoring
-> zero-update hierarchical advantage transform
```

No optimizer update is authorized.

---

# 0. Frozen identities

Use exactly one already-consumed DEV-only task:

`R_package_dependency_missing_medium`

Frozen TermiGen identities:
- source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- task tree SHA256: `897131244ce48a76210f534dc5ed54bcab838e7cfb9bc645c638628bc4a7c1c6`
- Dockerfile SHA256: `ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`
- existing SIF:
  `/mnt/data/ywj/formal_v21_runtime/import/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.sif`
- SIF SHA256:
  `3ada442106af3eeffd0003b0544a81214d0c852a6b8722a54f748e4bc9df0bfa`

Frozen model/runtime:
- student/critic/teacher base model:
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`
- SkyRL commit:
  `fc591709e31e215c0147db748cb03208bb1c9e8b`
- RLSD reference:
  `aca313b978de4fb3a509ddf1831bf61fe597a2eb`
- Python 3.12.14
- Ray 2.44.0
- PyTorch 2.7.0+cu128
- vLLM 0.9.2
- project-owned Apptainer 1.5.3
- validated import/runtime root mapping: `--ignore-subuid --fakeroot`

Frozen preregistration:
- `docs/60_FORMAL_V21_TERMIGEN_PREREGISTRATION.md`
- `docs/evidence/formal_v21/formal_v21_frozen_manifest.json`

Do not use another task if this one fails.

---

# 1. Hard prohibitions

Throughout this task:

- NO confirmatory/blind/train-screen task identity selection;
- NO ordered-universe materialization;
- NO non-DEV task build;
- NO Formal-v2.1 reward screening;
- NO optimizer construction/update;
- NO backward pass;
- NO policy weight mutation;
- NO checkpoint/export;
- NO formal evaluation;
- NO task/Dockerfile/verifier semantic edit;
- NO sudo/global install;
- NO other-user process/file interaction;
- NO modification of the old dirty server checkout;
- NO server-side registry/GHCR/apt/pip network dependency.

Real Qwen inference is authorized **only for this frozen DEV gate**.

Expected target-model student rollouts: exactly 4 if the gate reaches Phase 4.

---

# 2. Phase A — verifier-isolated adapter amendment BEFORE any Qwen rollout

The current engineering adapter mounts `/tests` for the whole episode.
That is forbidden for formal student interaction.

Modify the project-owned adapter generically so that:

## A1. Student phase

After `reset()` and throughout all student `step()` calls:

- `/tests/test.sh` is absent/inaccessible;
- verifier implementation files are absent/inaccessible;
- `/logs/verifier/reward.txt` is absent/inaccessible;
- task reward is not available to the student;
- no verifier bind is present in the persistent instance at reset.

Do not hide verifier by path renaming while still making it discoverable in the same student namespace.

## A2. verify() phase

Only after the final student action:

- inject/mount the frozen test directory for the verifier execution only, **or**
- use an isolated verifier sidecar that executes against the same completed episode state.

Preferred first attempt:
use a per-`apptainer exec` read-only bind of frozen tests and an episode-local writable reward/log bind against the existing `instance://...`, if Apptainer supports this safely.

The verifier must observe the exact same mutable episode filesystem state produced by the student.

After `verify()`:
- no more `step()` calls are permitted;
- `step()` must fail closed if verification has begun/completed;
- close/teardown remains idempotent.

If the current user-space Apptainer cannot provide verifier access to the same episode state without exposing tests during student turns, STOP:
`BLOCKED_VERIFIER_ISOLATION`.

Do not fall back to mounting tests at reset.

## A3. Scripted isolation proof

Before any Qwen inference, on the existing DEV SIF run a fresh scripted episode.

During student phase require all:

```bash
test ! -e /tests/test.sh
test ! -e /logs/verifier/reward.txt
```

PASS.

Create a neutral marker across separate turns and prove persistence.

Then call `verify()`:
- frozen verifier executes;
- numeric reward exists;
- expected pristine reward remains 0.

Then assert:
- a subsequent `step()` is rejected by lifecycle;
- teardown leaves zero owned instances;
- fresh reset has no prior marker;
- tests remain absent again in the new student phase.

No Qwen rollout may start unless all A1–A3 pass.

---

# 3. Phase B — adapter/unit regression

Implement or update focused tests for:

1. tests/reward artifacts absent during student phase;
2. verify-time injection only;
3. `step()` forbidden after `verify()`;
4. same-episode state visible to verifier;
5. clean reset isolation;
6. idempotent close;
7. no change to provenance/credit formulas.

Run all project unit/regression tests.

Required:
- new isolation tests PASS;
- existing RLSD/Hindsight/hierarchical/provenance tests PASS.

Record exact test count.

---

# 4. Phase C — SkyRL TermiGen wrapper

Implement a thin project-owned SkyRL gym adapter, preferably:

`src/terminal_rlsd/termigen_skyrl_env.py`

Do not edit pinned SkyRL scientific logic unless absolutely required.
Prefer dynamic registration from the project script.

Required SkyRL env contract:

```text
init(chat_history)
step(model_output) ->
  observations
  reward
  done
  postprocessed_action
close()
```

## C1. Prompt

Use the frozen TermiGen task instruction as the user task content.

Use the same command-oriented system/chat contract as the existing pinned Endless/SkyRL terminal rollout whenever possible.

Inspect the pinned Endless action parser/system message and reuse its command protocol rather than inventing a new semantic format.

Record:
- source file/path;
- commit/hash;
- exact parser behavior used.

Do not expose verifier/tests in prompt text.

## C2. Action extraction

For every model turn retain separately:

- raw student-generated assistant text;
- exact postprocessed environment shell command;
- environment observation;
- command return code if available.

Action parsing must be deterministic and frozen before the first DEV Qwen rollout.

Malformed/no-command output must follow one fixed rule based on the existing terminal rollout contract; do not adapt after seeing model outputs.

## C3. Episode termination

Use the formal frozen:
- max turns = 4.

Intermediate turns:
- reward must not expose final verifier result;
- episode remains active unless the fixed terminal contract ends it.

At final termination:
- call isolated `verify()` exactly once;
- final reward comes from the numeric verifier result;
- no student turn after verifier exposure.

---

# 5. Phase D — exact frozen student rollout config

Run exactly one DEV group with 4 independent student rollouts.

Use:

```yaml
model: Qwen3-8B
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

Use a fixed DEV integration seed:
`20260918`.

This seed is engineering-only and never becomes a Formal-v2.1 train/eval seed.

Do not rerun because rewards are inconvenient.
If the rollout path fails, diagnose only generic integration errors.

Expected student rollout count for the gate: exactly 4.

---

# 6. Phase E — real tokenizer / loss-mask / provenance alignment

Use the real Qwen tokenizer and the exact SkyRL flattened multi-turn response representation.

For every rollout validate:

1. `len(response_ids) == len(loss_mask)`;
2. at least one assistant/action token exists;
3. `loss_mask` contains only 0/1;
4. every contiguous `loss_mask=1` run maps to one ordered student action turn;
5. number/order of action spans equals environment turn count;
6. observation/template gaps have mask 0;
7. no environment observation is accidentally actor-loss-bearing;
8. raw generated action and postprocessed shell command are preserved separately;
9. `build_trajectory_provenance(...)` validates and round-trips;
10. reconstructed flattened response IDs equal the original real response IDs.

Record:
- response token count;
- action token count;
- action-token ratio;
- number of turns;
- span indices;
- hashes of raw/postprocessed action text and observation text.

Do not manually edit token IDs or masks to make alignment pass.

Failure status:
`BLOCKED_TOKEN_ALIGNMENT`.

---

# 7. Phase F — student log-probs and DEV-only teacher same-token alignment

After student rollouts are complete, destroy the student vLLM engine before loading other Qwen components.

## F1. Frozen DEV-only guideline

Before scoring, commit/hash one **integration-only** teacher guideline for this already-frozen DEV task.

It may be derived only from static DEV material:
- task instruction;
- task.toml/static metadata;
- environment files;
- frozen verifier/tests.

It must not use:
- the four student rollouts;
- their rewards;
- critic output.

Clearly label it:
`DEV_INTEGRATION_ONLY_NOT_FORMAL_TRAIN_GUIDELINE`.

The content is used only to exercise the frozen teacher prompt/target path and is never reused for Formal-v2.1 training-task guideline construction.

## F2. Log-prob alignment

Using frozen Qwen3-8B in read-only inference:

For each sampled rollout:
- score the exact real student `response_ids`;
- build the teacher sequence with the DEV-only guideline;
- score the exact same target `response_ids`;
- assert teacher target suffix IDs exactly equal student response IDs;
- retain student and teacher log-probs aligned to the full response;
- consume only action spans in hierarchical credit.

Require:
- finite student log-probs on every action token;
- finite teacher log-probs on every action token;
- target-ID equality = true for all 4 trajectories.

No replacement generation.

Failure status:
`BLOCKED_TEACHER_ALIGNMENT`.

---

# 8. Phase G — real post-hoc Hindsight critic

Use the same completed 4 DEV trajectories.

Critic input only:
- task prompt;
- ordered completed student actions;
- ordered environment observations;
- terminal verifier outcome.

Student rollout is already finished.

Use the frozen strict contract from the preregistration:

```json
[
  {
    "turn_index": 0,
    "credit_score": 0.0,
    "uncertainty": 0.0
  }
]
```

with:
- one object per actual turn;
- exact keys only;
- `credit_score in [-1,1]`;
- `uncertainty in [0,1]`;
- deterministic temperature 0;
- strict/guided JSON where supported.

Use the previously validated sequential lifecycle:
student vLLM destroyed before critic allocation.

Require all 4 critic outputs parse validly.
If a generic strict-decoding/runtime issue occurs, record it; do not loosen the schema based on output.

Failure status:
`BLOCKED_CRITIC_CONTRACT`.

---

# 9. Phase H — zero-update real hierarchical transform

Compute real episode GRPO advantages from the four DEV verifier rewards using the same group formula used by the project/SkyRL path.

Then run:

1. Hindsight turn transform;
2. Hierarchical RLSD token transform.

Use frozen coefficients:

```text
beta = 0.5
turn_clip = 1.0
eps = 1e-6
lambda = 0.5
token_clip = 0.2
sign source = A_turn
```

Required invariants:

- all tensors finite;
- teacher delta detached;
- teacher target IDs equal student IDs;
- action-span ownership PASS;
- observation/template token advantages exactly zero/non-credit-bearing according to the hierarchical path;
- zero episode/turn advantage remains zero;
- no post-transform renormalization;
- no optimizer object is stepped;
- backward count = 0;
- policy parameter checksum before/after gate unchanged.

If all four real rewards are homogeneous and GRPO advantages are all zero:
- this is acceptable;
- record `all_episode_advantages_zero=true`;
- do NOT rerun to seek mixed rewards;
- still validate the zero-preservation and alignment invariants.

A separate existing unit-test fixture may demonstrate nonzero-sign behavior, but do not inject synthetic advantages into the real-outcome evidence and do not call it a real trajectory result.

---

# 10. Phase I — resource/process cleanup

At end require:

- student engines gone;
- critic engines gone;
- teacher/HF model gone;
- Ray shut down;
- adapter-owned Apptainer instances = 0;
- no other-user process touched;
- no optimizer/checkpoint created;
- no confirmatory identity touched.

Record GPU/process snapshots before/after where safely possible.

---

# 11. Implementation guidance

Prefer reusing existing project code:

- `scripts/turn_credit_rollout_smoke.py`
- `scripts/task15_hierarchical_zero_update_smoke.py`
- `scripts/turn_credit_sequential_critic_smoke.py`
- `scripts/turn_credit_pilot_train.py`
- `scripts/verify_runtime_dump_alignment.py`
- `src/terminal_rlsd/provenance.py`
- `src/terminal_rlsd/hindsight_credit.py`
- `src/terminal_rlsd/hierarchical_credit.py`
- `src/terminal_rlsd/termigen_env.py`

Create one bounded integration runner, preferably:

`scripts/formal_v21_dev_integration_smoke.py`

Do not launch the trainer main loop.

The runner must be explicitly zero-update.

If SkyRL needs a project-side registration shim, keep it in project-owned code and hash it.

---

# 12. Evidence

Create append-only:

`docs/61_FORMAL_V21_DEV_QWEN_SKYRL_INTEGRATION_GATE.md`

Create:

`docs/evidence/formal_v21/formal_v21_dev_integration_gate.json`

Also seal compact artifacts/hashes for:
- verifier-isolated adapter commit/hash;
- SkyRL wrapper hash;
- integration runner hash;
- exact resolved DEV integration config hash;
- Qwen tokenizer config/chat-template hash;
- DEV-only guideline hash;
- SIF/source hashes;
- parser/source hash;
- real rollout response-ID/loss-mask hashes;
- provenance hashes;
- critic raw-output hashes;
- student/teacher LP evidence hashes;
- parameter checksum before/after.

Do not commit large model/runtime dumps.

The report must explicitly separate:

### Validated by this gate
- verifier isolation;
- real Qwen/SkyRL TermiGen rollout;
- real tokenizer/loss-mask alignment;
- real provenance mapping;
- real same-token teacher alignment;
- real strict Hindsight critic;
- real zero-update hierarchical transform.

### Still not validated
- Formal-v2.1 non-DEV task materialization;
- 48-candidate screening;
- optimizer/training dynamics;
- blind evaluation;
- final scientific effect.

---

# 13. Pass/fail status

Return exactly one:

### `DEV_INTEGRATION_GATE_PASS`

Only if ALL pass:
- scripted verifier isolation before Qwen;
- exactly 4 real DEV student rollouts;
- no verifier visibility during student turns;
- tokenizer/loss-mask/provenance alignment all 4;
- teacher target-ID equality all 4;
- critic strict JSON valid all 4;
- zero-update hierarchical invariants pass;
- policy checksum unchanged;
- zero optimizer/backward;
- clean teardown.

### `BLOCKED_VERIFIER_ISOLATION`

Cannot hide verifier during student phase while verifying same episode state.

### `BLOCKED_SKYRL_TERMIGEN_INTEGRATION`

Isolation works, but real SkyRL/Qwen environment loop fails generically.

### `BLOCKED_TOKEN_ALIGNMENT`

Real response IDs/loss mask/turn mapping does not satisfy the frozen action-only provenance contract.

### `BLOCKED_TEACHER_ALIGNMENT`

Teacher cannot score exactly the sampled student IDs under the frozen prompt construction.

### `BLOCKED_CRITIC_CONTRACT`

Post-hoc critic cannot satisfy the frozen strict JSON contract.

### `BLOCKED_ENGINEERING_GATE`

Unexpected source/SIF/storage/GPU/process/code-sync integrity problem.

---

# 14. Supervisor stop condition

Even on `DEV_INTEGRATION_GATE_PASS`, STOP.

Do NOT:
- compute/freeze the 3554-candidate ordered universe;
- build a non-DEV task;
- select the 12+2 blind tasks;
- run the 48 training-screen candidates;
- generate any Formal-v2.1 training guideline;
- start optimizer/training;
- run formal evaluation.

After Supervisor review, the next task will be deterministic Formal-v2.1 materialization.

---

# 15. Completion format

```text
Formal v2.1 DEV Qwen/SkyRL integration gate complete.

Commit: <sha>
Overall: DEV_INTEGRATION_GATE_PASS / BLOCKED_VERIFIER_ISOLATION / BLOCKED_SKYRL_TERMIGEN_INTEGRATION / BLOCKED_TOKEN_ALIGNMENT / BLOCKED_TEACHER_ALIGNMENT / BLOCKED_CRITIC_CONTRACT / BLOCKED_ENGINEERING_GATE
DEV task: R_package_dependency_missing_medium
Verifier isolation scripted gate: PASS/FAIL
/tests hidden during student phase: PASS/FAIL
Post-verify step blocked: PASS/FAIL
Real Qwen student rollouts: x/4
SkyRL TermiGen loop: PASS/FAIL
Tokenizer/loss-mask/provenance alignment: x/4
Teacher target IDs == student IDs: x/4
Hindsight critic strict JSON: x/4
Real rewards: [...]
All episode advantages zero: YES/NO
Hierarchical zero-update invariants: PASS/FAIL
Policy checksum unchanged: PASS/FAIL
Backward calls: 0
Optimizer updates: 0
Confirmatory identities touched: 0
Adapter-owned instances remaining: 0
Server network used for TermiGen runtime: NO
Files deleted from prior experiments: NONE
Free before: ...
Free after: ...
Report: docs/61_FORMAL_V21_DEV_QWEN_SKYRL_INTEGRATION_GATE.md
Evidence: docs/evidence/formal_v21/formal_v21_dev_integration_gate.json
```
