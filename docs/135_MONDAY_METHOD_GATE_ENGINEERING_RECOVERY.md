# Monday N=36 Pilot — DEV4 Method-Gate Engineering Recovery

Date: 2026-09-26

Status: RUNTIME-ONLY RECOVERY BEFORE ANY SUCCESSFUL METHOD-GATE MODEL/OPTIMIZER EVENT

## 0. Current blocker

Frozen scientific inputs are already verified:

- train36 / DEV4 / DEV6;
- 40/40 teacher-only guideline manifest;
- prompt-isolation preflight;
- exact Qwen3-8B identity.

The method gate has not passed.

Observed GRPO startup attempts failed before a valid gate result. Reported
failure classes are:

1. tokenizer proxy serialization recursion;
2. FSDP initialization CUDA OOM.

No valid optimizer update, teacher forward, critic call, DEV evaluation result,
or seed17 training run exists yet.

This recovery changes engineering/runtime memory handling only.

---

## 1. Tokenizer recursion repair status

Main commit:

`e8c6d72a4bd41ecb41c571c8c33455119810e4eb`

changes the Monday experiment dataset construction to:

- keep the existing ModeAwareTokenizer semantics;
- use PromptDataset with `num_workers=1`;
- avoid dill/multiprocess serialization of the tokenizer proxy.

Before the next GPU launch:

- verify server execution clone is exactly at or descendant of e8c6d72;
- run the relevant model-free dataset/tokenizer construction preflight;
- require no recursion/serialization exception.

Do not alter the tokenizer/chat-template semantics.

---

## 2. Known-working memory baseline

Task16 previously completed real Qwen3-8B FSDP training on the same 8x4090
resource class.

Its committed runtime materializer used:

- `trainer.policy.fsdp_config.cpu_offload=true`
- `trainer.policy.gradient_checkpointing=true`
- `trainer.gradient_checkpointing=true`
- policy/ref placement = 4 GPUs, colocated
- micro train batch/GPU = 1
- micro forward batch/GPU = 1
- vLLM inference tensor parallel = 2
- `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`

Evidence:
`scripts/materialize_turn_credit_pilot_config.py`
and Task16 final runtime records.

The Monday N36 config already matches the 4-GPU policy/ref and microbatch=1
shape, but its current materializer omitted the three FSDP memory safeguards
above and currently requests vLLM TP=4.

---

## 3. Recovery Stage A — restore FSDP memory safeguards only

Modify the Monday config materializer so ALL FOUR trainable methods, both
method-gate and seed17 phases, receive identically:

- `trainer.policy.fsdp_config.cpu_offload=true`
- `+trainer.policy.gradient_checkpointing=true`
- `trainer.gradient_checkpointing=true`

Require launch environment:

`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`

Keep unchanged in Stage A:

- exact Qwen3-8B;
- train/DEV manifests;
- H8;
- generation budget;
- seed;
- rollout count;
- optimizer hyperparameters;
- microbatch sizes;
- policy/ref GPU count;
- vLLM TP=4;
- all credit-method definitions.

Regenerate/reserialize all four gate configs with new hashes and record the
runtime-only amendment.

Run model-free config validation, py_compile/tests, then launch GRPO DEV4
method gate from a clean GPU/Ray state.

If GRPO reaches and completes the single optimizer update without OOM, Stage A
passes. Continue remaining arms; do NOT enter Stage B.

---

## 4. Recovery Stage B — only if Stage A still FSDP-OOMs

If and only if Stage A produces another reproducible FSDP initialization OOM:

1. preserve the exact Stage-A failure stack, allocation snapshot, and config
   hash;
2. change ONLY:
   `generator.inference_engine_tensor_parallel_size: 4 -> 2`
3. keep `generator.num_inference_engines=1`;
4. retain all Stage-A FSDP safeguards;
5. retain all scientific settings unchanged.

Rationale:

- TP=2 is the already demonstrated Task16 Qwen3-8B runtime layout on 8x4090;
- this is a resource-lifecycle setting, not a credit-assignment or task-budget
  change.

Record the TP2 runtime amendment and regenerated config hashes.

Then retry GRPO DEV4 method gate once from a clean Ray/GPU state.

If Stage B still OOMs:

`MONDAY_PILOT_FSDP_MEMORY_BLOCKED_AFTER_KNOWN_WORKING_RECOVERY`

STOP and report exact stack/memory map before any further resource redesign.

Do not reduce model size, N, task count, rollout count, or swap to Qwen3-1.7B.

---

## 5. Clean-start requirements for each retry

Before each authorized engineering retry:

- no prior pilot/vLLM/Ray actor remains;
- verify eight GPU allocations are clean;
- use the exact latest-main execution clone;
- use Qwen3-8B path:
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`;
- preserve logs from the previous failed attempt;
- new run directory / attempt ID;
- do not overwrite prior failure evidence.

Startup failures before a target-model request / optimizer update remain
engineering attempts, not scientific rollout outcomes.

---

## 6. Method-gate continuation

After GRPO gate succeeds:

continue in the frozen method-gate order:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

All four arms must use the SAME recovered runtime profile (Stage A or Stage B).

Do not give one method a different CPU offload / gradient-checkpointing / TP
profile.

Require one valid optimizer update for each trainable arm and the existing
method-specific mechanism diagnostics.

Only then record:

`MONDAY_PILOT_METHOD_GATE_PASS`

and immediately continue seed17 N=36 pilot.

---

## 7. Scientific invariants

This recovery must not change:

- Qwen3-8B identity;
- frozen train36/DEV split;
- guidelines;
- student prompt;
- H8;
- sampling/reward/parser/verifier semantics;
- seed17;
- credit formulas/coefficients;
- optimizer algorithm/LR;
- updates or trajectories;
- run order.

No blind or Terminal-Bench.
