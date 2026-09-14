# Codex Task 09 — Mixed-Signal Task Screening + Short Terminal-RLSD PoC Pilot

## 0. Read first

1. `docs/17_SUPERVISOR_RUNTIME_GATE_REVIEW_AND_POC_PLAN.md`
2. `docs/15_FINAL_USERSPACE_FAKEROOT_RETRY_REPORT.md`
3. the runtime report introduced by commit `5cde1e2f5d3917b15164ac69eca52999f81896ba`
4. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
5. `codex/SHARED_LAB_SERVER_SAFETY.md`

Start from the latest `main`.

This task is **not** a long formal training run. It has three bounded stages:

```text
base-policy task screening
→ nonzero GRPO/RLSD signal gate
→ short controlled baseline-vs-RLSD pilot
```

Stop if the nonzero-signal gate fails.

---

# 1. Hard safety rules

All mutable files, environments, caches, model downloads, Ray temp files, Apptainer state, logs, checkpoints, and datasets must remain under the user's `YWJ` directory tree.

Do not:

- use sudo;
- edit system/global configuration;
- modify another user's files;
- kill or restart another user's process;
- run global cleanup commands;
- change Docker daemon configuration;
- modify global CUDA/Ray/Python/Apptainer installs.

Use only project-owned processes and positively identify them before stopping them.

The server has 8×4090 available to this user, but use the smallest useful allocation during screening/debugging.

---

# 2. Freeze the validated runtime path

Reuse the known-good runtime from the Task-08 PASS unless a reproducible reason requires a change.

Keep pinned:

- Endless `99f4c74b75faacf21e53d3dc01df170902e924cb`
- SkyRL `fc591709e31e215c0147db748cb03208bb1c9e8b`
- RLSD reference `aca313b978de4fb3a509ddf1831bf61fe597a2eb`
- project Terminal-RLSD patch already validated at runtime
- Python 3.12 / Ray 2.44 / vLLM 0.9.2 / Torch 2.7 CUDA-compatible path that passed Task 08
- official unprivileged Apptainer/fakeroot userspace path that passed real task build/verifier

Do not upgrade SkyRL, Ray, vLLM, Torch, or Apptainer during this task.

Before screening, rerun only a very small sanity check to confirm the accepted runtime still launches.

---

# 3. Preserve the Task-08 runtime protocol

Use the same multi-turn semantics as the accepted run:

- real Endless environment;
- `use_conversation_multi_turn=true`;
- command-stop handling identical across all screening/pilot conditions;
- binary verifier reward unchanged;
- GRPO explicitly enabled;
- Terminal-RLSD feature flag off for screening;
- observation/template tokens remain `loss_mask=0`.

The two-turn Task-08 limit was only a plumbing smoke. For scientific screening, increase to a bounded realistic limit.

Initial recommendation:

```text
max_turns = 8
```

If source/reference analysis shows many selected tasks genuinely need more turns, document that evidence before increasing it. Use one fixed turn budget for the paired PoC.

---

# 4. Stage A — build a base-policy task screen

## 4.1 Task pool

Prepare a reproducible pool of at least 12 real Endless tasks if available without excessive build overhead.

Prefer tasks that:

- have complete environment/verifier artifacts;
- build successfully under the validated userspace Apptainer path;
- have a trustworthy reference solution or equivalent successful artifact;
- can support a teacher-only abstract oracle guideline if selected later;
- are not obviously impossible within the chosen turn budget.

Do not alter verifier semantics to make tasks easier.

If staging/filename conversion is needed for the historical runtime, make only project-owned layout adapters and record hashes proving verifier bytes are unchanged.

## 4.2 Screening model

First use the already validated Qwen3-1.7B checkpoint.

Do not train during screening.

Use fixed sampling configuration and a fixed checkpoint for every task.

## 4.3 Rollouts per task

Run at least:

```text
4 independent rollouts per task
```

If GPU/time budget allows, prefer 8 rollouts for tasks that look borderline.

The goal is not accurate benchmark estimation. The goal is to locate a usable GRPO operating point.

## 4.4 Screening table

For each task report:

```text
task_id
build_status
verifier_status
reference_solution_available
oracle_guideline_eligible
num_rollouts
num_success
success_rate
avg_turns
avg_response_tokens
failure_reason_summary
```

Also record total environment/container failures separately from legitimate task failures.

## 4.5 Selection rule

Prefer tasks with empirical base success approximately:

```text
0.15 <= p_success <= 0.85
```

with strongest preference near 0.20–0.80.

Create three buckets:

```text
TOO_HARD      near-all failure
MIXED_SIGNAL  useful success/failure mix
TOO_EASY      near-all success
```

The PoC candidate set should come from `MIXED_SIGNAL` and must also be oracle-guideline eligible.

If fewer than 3 mixed-signal tasks are found, continue with additional real tasks up to a reasonable bounded screen before changing model size.

Do not run an unbounded dataset sweep.

---

# 5. Model escalation gate

Only if the bounded Qwen3-1.7B screen is overwhelmingly all-zero and yields fewer than 3 usable mixed-signal tasks:

1. document the 1.7B screen completely;
2. choose a stronger pinned-compatible Qwen instruct model, preferably approximately 7B/8B;
3. validate only tokenizer/model/runtime compatibility first;
4. repeat a small subset screen before expanding.

Do not silently mix models within one comparison.

If a stronger model requires a new heavy download or unsupported runtime change, report the blocker instead of destabilizing the known-good stack.

---

# 6. Oracle guideline preparation for selected tasks

For each selected mixed-signal task, create a teacher-only guideline sidecar with provenance.

Required fields:

```text
task_id
oracle_guideline
source_solution
source_solution_sha256
verifier_sha256
teacher_only=true
```

Guidelines must be abstract semantic guidance, not a verbatim future command trace when avoidable.

Verify programmatically that no student prompt contains `oracle_guideline`.

---

# 7. Stage B — nonzero GRPO signal gate

Before any multi-step pilot, construct a real GRPO batch from the selected tasks.

Use a group size large enough to reasonably observe mixed outcomes. Recommended initial value:

```text
n_samples_per_prompt = 4 or 8
```

Choose one and keep it fixed for the paired pilot.

This gate passes only if the real runtime observes at least one mixed-outcome group and therefore nonzero centered GRPO advantage.

Required evidence:

```text
runtime advantage_estimator == grpo
at least one group has both reward 0 and reward 1
raw GRPO advantage contains finite nonzero values
policy loss is finite
raw_grad_norm > 0 for a baseline one-step check
```

Also report:

- mixed-outcome group fraction;
- all-zero group fraction;
- all-one group fraction;
- fraction of action tokens with nonzero GRPO advantage.

If no mixed-outcome group appears after the bounded selected-task attempt, stop before the pilot and report `OPERATING_POINT_BLOCKED`.

Do not call that an RLSD failure.

---

# 8. Same-batch mechanistic baseline vs RLSD check

On one captured real nonzero-signal batch, compute both conditions from the same serialized rollout batch before doing a pilot.

### Baseline

Use the unmodified GRPO advantages.

### Terminal-RLSD

Use the same batch plus teacher-only oracle context and RLSD transformation.

Hard requirements:

```text
same sequences
same attention_mask
same response_mask
same loss_mask
same binary rewards
same raw GRPO advantages before RLSD
teacher_target_ids == student_response_ids
```

Only `advantages_for_pg` on `loss_mask==1` may differ.

Dump a compact sample of action-token values:

```text
raw_A
student_logp
teacher_logp
delta
weight
clipped_weight
A_hat
loss_mask
```

Prove that at least one action token has:

```text
A != 0
A_hat != A
```

with finite values.

This is the first required demonstration of **nontrivial RLSD credit reweighting on a real nonzero GRPO batch**.

---

# 9. Stage C — short controlled pilot

Only after Stage B and the same-batch RLSD check pass, run a short paired pilot.

This is not a publication-scale experiment.

## 9.1 Conditions

Run:

```text
A: plain multi-turn GRPO
B: multi-turn GRPO + Terminal-RLSD
```

Start both from the exact same checkpoint.

Keep identical:

- selected task set;
- task sampling distribution;
- model;
- seed policy;
- max turns;
- generation parameters;
- group size;
- verifier/reward;
- optimizer;
- LR;
- batch/microbatch settings;
- total update count;
- policy-loss implementation.

Only B enables teacher scoring + RLSD advantage transformation.

## 9.2 Pilot horizon

Use a deliberately short horizon sufficient to reveal stability and directional signal.

Recommended first attempt:

```text
10–20 optimizer updates per condition
```

Do not exceed 20 updates in this task without an explicit reason documented in the report.

If the cost per update makes even 10 excessive, stop at a smaller number after obtaining multiple nonzero updates and report measured throughput.

## 9.3 Seeds

One controlled seed is sufficient for this bounded pilot.

Do not claim statistical superiority from one seed.

A later formal experiment should use multiple seeds only after this pilot is stable.

---

# 10. Metrics

Record the following at every useful update or aggregated interval.

## Reward/task metrics

```text
success_rate
pass_at_group_size
per_task_success_rate
mixed_group_fraction
all_zero_group_fraction
all_one_group_fraction
```

## GRPO/optimization metrics

```text
raw_adv_mean
raw_adv_abs_mean
raw_adv_std
nonzero_adv_action_token_fraction
policy_loss
raw_grad_norm
policy_update_steps
```

## Terminal-RLSD metrics

```text
terminal_rlsd/delta_mean
terminal_rlsd/delta_abs_mean
terminal_rlsd/weight_mean
terminal_rlsd/clip_low_ratio
terminal_rlsd/clip_high_ratio
terminal_rlsd/reweighted_adv_mean
terminal_rlsd/reweighted_adv_abs_mean
terminal_rlsd/action_token_ratio
terminal_rlsd/missing_oracle_ratio
terminal_rlsd/teacher_forward_time
```

## Systems metrics

```text
gpu_count
per_gpu_peak_memory
rollout_time
policy_train_time
step_time
container_failure_count
rollout_failure_count
```

Enable peak-memory measurement in this task; Task 08 did not capture it.

---

# 11. 8-GPU usage

Do not automatically use all 8 GPUs for Stage A.

Use measured topology progression:

```text
screening/debug: smallest stable topology
nonzero-signal batch: 2–4 GPUs if enough
short pilot: scale up to 8 only when it improves throughput and remains stable
```

If the full 8-GPU topology is used, record exact placement for:

- vLLM rollout;
- FSDP policy;
- reference model if present;
- Ray actors;
- teacher forward.

No critic should be introduced merely to consume hardware; this PoC is GRPO.

---

# 12. Stop conditions

Stop and report instead of improvising if any of these occur:

- no mixed-outcome groups after bounded task/model screening;
- student prompt contains oracle information;
- teacher target IDs mismatch student response IDs;
- observation tokens gain effective actor credit;
- runtime silently uses GAE;
- verifier/reward differs between baseline and RLSD;
- teacher receives gradients;
- NaN/Inf in action-token logprobs, advantages, weights, loss, or gradients;
- repeated container/runtime failures make the selected task set unreliable;
- GPU OOM persists after reasonable batch/topology reduction;
- any required fix would violate the shared-server safety policy.

Do not alter the RLSD formula or reward definition to pass the gate.

---

# 13. Deliverables

Create:

```text
docs/18_TASK_SCREENING_AND_SHORT_POC_REPORT.md
```

The report must contain:

1. exact runtime/model versions;
2. screened task pool and per-task success table;
3. selected mixed-signal task set;
4. oracle guideline provenance;
5. runtime GRPO mixed-signal evidence;
6. same-batch nontrivial RLSD reweighting evidence;
7. short baseline pilot metrics;
8. short RLSD pilot metrics;
9. GPU memory/time profile;
10. safety confirmation;
11. remaining risks;
12. recommendation: `GO_FORMAL_MULTI_SEED`, `NEEDS_MORE_TASKS`, `NEEDS_STRONGER_MODEL`, or `BLOCKED`.

Commit only small reproducibility artifacts and configs. Do not commit models, SIFs, large caches, full raw traces, credentials, or huge tensor dumps.

Suggested commit message:

```text
exp: screen mixed-signal Endless tasks and run short Terminal-RLSD pilot
```

---

# 14. Completion reply

Reply only with:

```text
Task 09 screening/pilot complete.

Commit: <sha>
Overall: PASS / BLOCKED
Model: ...
Tasks screened: ...
Mixed-signal tasks selected: ...
Runtime mixed GRPO group: PASS / FAIL
Nonzero baseline grad: PASS / FAIL
Real nontrivial RLSD reweighting: PASS / FAIL
Pilot updates baseline/RLSD: ... / ...
Pilot success rate baseline/RLSD: ... / ...
Peak GPU memory: ...
Recommendation: GO_FORMAL_MULTI_SEED / NEEDS_MORE_TASKS / NEEDS_STRONGER_MODEL / BLOCKED
Report: docs/18_TASK_SCREENING_AND_SHORT_POC_REPORT.md
```

Do not paste the full report into chat.
