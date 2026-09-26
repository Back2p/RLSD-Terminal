# Monday N=36 Pilot — Post-Rollout PPO OOM Recovery Amendment

Date: 2026-09-26

Status: ENGINEERING-ONLY AMENDMENT BEFORE ANY SUCCESSFUL OPTIMIZER UPDATE

Supersedes the narrow Stage-B trigger in:
`docs/135_MONDAY_METHOD_GATE_ENGINEERING_RECOVERY.md`

## 0. New evidence

GRPO Stage-A DEV4 gate completed all frozen rollouts:

- 16 / 16 rollout trajectories completed;
- reward=1: 8;
- reward=0: 8;
- target-model generation requests: 107;
- critic calls: 0;
- teacher forwards: 0;
- optimizer updates: 0.

The failure occurred only after rollout completion inside `ppo_train()`:

- CUDA allocation request: approximately 9.90 GiB;
- GPU0 free memory at failure: approximately 7.16 GiB.

Therefore this is NOT an initialization OOM.

It is a reproducible policy-training / long-sequence backward memory blocker.

The failed Stage-A rollout batch is evidence of the failed engineering attempt,
not a valid method-gate PASS.

---

## 1. Corrected Stage-B trigger

Stage-B is authorized when ALL are true:

1. frozen DEV4 rollout identity/budget is unchanged;
2. no successful optimizer update exists yet;
3. a reproducible CUDA OOM occurs in the policy/FSDP training path before the
   required gate optimizer update completes.

The OOM may occur during:

- FSDP initialization;
- policy forward;
- backward;
- gradient reduction/unshard/reshard;
- optimizer-step preparation.

It does NOT need to be an initialization OOM.

The observed Stage-A `ppo_train()` OOM satisfies this trigger.

---

## 2. Why vLLM TP is not the first recovery knob

The Monday pilot uses:

- H8;
- max input/context budget = 36608;
- max generation per turn = 4096.

The prior successful Task16 used only:

- max input = 2048;
- max generation = 256.

The current OOM occurs during policy training after rollout completion.

Therefore the first recovery should target long-sequence policy activation /
backward memory rather than the inference-engine tensor-parallel topology.

Keep for the next attempt:

`generator.inference_engine_tensor_parallel_size = 4`

Do NOT switch to TP2 yet.

---

## 3. Stage-B1 — Ulysses policy sequence parallel SP=2

The pinned SkyRL commit already supports policy Ulysses sequence parallel.

For ALL four trainable arms and for both DEV4 gate and seed17 phases, set:

`trainer.policy.sequence_parallel_size = 2`

Retain / explicitly verify:

- `trainer.sequence_parallel_backend = "ulysses"`;
- `trainer.policy.fsdp_config.cpu_offload = true`;
- `trainer.policy.fsdp_config.reshard_after_forward = true`;
- `trainer.gradient_checkpointing = true`;
- `trainer.policy.gradient_checkpointing = true`;
- micro_train_batch_size_per_gpu = 1;
- micro_forward_batch_size_per_gpu = 1;
- policy GPUs = 4;
- ref GPUs = 4;
- vLLM TP = 4;
- exact Qwen3-8B.

No scientific field may change.

Regenerate all four method-gate resolved configs and hashes.

Commit/push the Stage-B1 runtime amendment before rerun.

---

## 4. SP accounting / optimizer-equivalence gate

Changing SP changes the DP mesh topology, so fail closed unless the runtime
proves the scientific batch/update semantics remain identical.

For the GRPO DEV4 gate require:

- exact frozen 16 trajectories;
- no task/seed replacement;
- exactly one completed optimizer update;
- exact same train_batch_size / policy_mini_batch_size / microbatch;
- policy_update_steps resolves to exactly 1 optimizer update at the gate level;
- no extra optimizer step introduced by SP;
- all action log-probs finite;
- policy loss finite;
- grad norm finite when reported;
- reward / advantage inputs unchanged in definition.

Record:

- SP size;
- DP size;
- accumulation steps;
- number of training microbatches;
- number of optimizer steps.

If SP2 changes the intended one-update budget:

`MONDAY_PILOT_SP_ACCOUNTING_MISMATCH`

STOP.

---

## 5. Authorized Stage-B1 retry

Preserve the failed Stage-A log and hashes.

From a completely clean Ray/GPU state, rerun the GRPO DEV4 one-update gate
once using SP2.

This is an explicitly authorized engineering retry.

The Stage-A 16/16 rollout results are not counted as a successful method gate.

Do not merge rewards across attempts.

Scientific counters for the successful gate attempt are reported separately
from engineering-failure attempt counters.

---

## 6. Stage-B2 — SP=4 only if SP2 still policy-OOMs

If and only if SP2 again produces a reproducible CUDA OOM in the policy
training path before optimizer update #1 completes:

1. preserve exact SP2 failure log/config/memory evidence;
2. set:
   `trainer.policy.sequence_parallel_size = 4`;
3. retain vLLM TP=4;
4. retain all Stage-A memory safeguards;
5. regenerate/hash/commit all four configs;
6. verify optimizer-equivalence/accounting as in Section 4;
7. retry GRPO gate once from a clean state.

If SP4 still policy-OOMs:

`MONDAY_PILOT_LONG_CONTEXT_POLICY_MEMORY_BLOCKED`

STOP before further redesign.

Do not reduce:

- Qwen model size;
- N;
- H8;
- rollout count;
- generation budget;
- task count;
- method set.

Any such scientific-budget change requires a new user/Supervisor decision.

---

## 7. Method-gate continuation

Once GRPO passes under SP2 or SP4:

- freeze that exact recovered runtime profile;
- use it identically for PURE_RLSD, HINDSIGHT, HINDSIGHT_RLSD;
- do not give RLSD/Hindsight arms a different SP/TP/offload profile.

Require existing method diagnostics and exactly one valid optimizer update per
trainable method.

Only then:

`MONDAY_PILOT_METHOD_GATE_PASS`

Then immediately run seed17 N=36 under the same recovered policy SP profile.

---

## 8. No scientific reinterpretation of failed gate rollouts

The 8/16 GRPO gate success rate from Stage-A is engineering evidence only.

It must NOT be used for:

- method comparison;
- hyperparameter tuning;
- checkpoint selection;
- task selection;
- deciding SP2 vs SP4.

SP escalation is based only on memory feasibility.
