# Supervisor Review — Runtime Gate PASS and Formal PoC Entry Plan

Date: 2026-09-14

Reviewed runtime-validation commit:

`5cde1e2f5d3917b15164ac69eca52999f81896ba`

## 1. Decision

The Terminal-RLSD runtime integration gate is **PASS**.

The validated chain now includes:

```text
real Endless task
→ real Apptainer environment
→ real multi-turn agent rollout
→ real environment observation
→ binary verifier reward
→ runtime GRPO branch
→ action-only loss_mask
→ same-module privileged teacher forward
→ Terminal-RLSD advantage transform
→ existing SkyRL actor objective
→ backward + one optimizer step
```

This closes the engineering-feasibility question for v0.

It does **not** yet establish a scientific improvement from RLSD.

## 2. What is now genuinely verified

The accepted runtime run demonstrated all of the following on the real server stack:

- Python 3.12 + Ray 2.44 + vLLM 0.9.2 + Torch 2.7 CUDA runtime;
- real Qwen model accepted by both rollout and policy paths;
- real Endless Apptainer execution;
- genuine multi-turn `action → observation → next action` interaction;
- `trainer.algorithm.advantage_estimator=grpo` at runtime;
- teacher/student response-target identity on real serialized training batches;
- action-only `loss_mask` semantics retained;
- teacher forward uses the same current policy module under `torch.no_grad()`;
- RLSD diagnostics are finite;
- baseline and RLSD each complete one optimizer step;
- server safety policy was respected and only the user's YWJ tree was modified.

## 3. Important limitation of the accepted smoke

The successful runtime smoke used homogeneous all-zero reward groups.

Observed:

```text
reward/avg_pass_at_4 = 0
reward/avg_raw_reward = 0
loss/avg_raw_advantages = 0
policy_loss = 0
raw_grad_norm = 0
```

Therefore the one-step runs are correctly classified as:

`PASS / ZERO_SIGNAL_STEP`

This proves the runtime can execute safely and correctly. It does **not** prove that GRPO learns, that RLSD changes a nonzero gradient, or that Terminal-RLSD improves task success.

The next research bottleneck is therefore **task/model operating-point selection**, not infrastructure.

## 4. Formal PoC hypothesis

Working hypothesis remains:

> Under the same episode-level verifiable reward and the same multi-turn GRPO training setup, privileged-teacher RLSD reweighting over agent-generated action tokens improves long-horizon credit assignment and terminal-task learning relative to plain GRPO.

A valid PoC must create nonzero GRPO signal before comparing learning curves.

## 5. Required operating point

The preferred training task distribution should contain tasks whose base-policy success probability is neither near 0 nor near 1.

For an initial screen, useful tasks should preferably have empirical success rate approximately:

```text
0.15 <= success_rate <= 0.85
```

with strongest preference around:

```text
0.20 – 0.80
```

The exact threshold is a screening heuristic, not part of the algorithm.

For group size `G`, a useful task should produce mixed success/failure groups often enough that centered GRPO advantage is nonzero.

Track explicitly:

- all-failure group fraction;
- all-success group fraction;
- mixed-outcome group fraction;
- nonzero-advantage token fraction.

## 6. Model decision

Do not change model size merely because 8×4090 are available.

First screen with the already validated Qwen3-1.7B runtime using a more realistic turn budget than the two-turn plumbing smoke.

If a bounded task screen remains almost entirely all-zero, treat that as an operating-point failure rather than an RLSD failure. Then escalate to a stronger pinned-compatible Qwen model (prefer an approximately 7B/8B instruct model) only after documenting the 1.7B result.

Baseline and treatment must always use the same model checkpoint.

## 7. Turn-budget decision

The two-turn limit was intentionally chosen only for runtime smoke and is too restrictive for scientific evaluation.

For task screening, use a bounded but realistic budget, initially around 6–8 turns if supported cleanly. Increase toward the Endless default only if task analysis shows that successful reference behavior genuinely needs more turns.

The same max-turn budget must be used for baseline and RLSD.

The `</command>` stop handling used to obtain bounded turns must be fixed identically across conditions and documented as a runtime protocol choice.

## 8. Oracle guideline requirements

Only tasks with a traceable, verifier-confirmed source for the teacher guideline may enter the RLSD treatment set.

Guidelines should remain abstract solution guidance rather than raw future command replay.

For every task retain provenance:

- task id;
- verifier artifact hash;
- reference solution source/hash;
- guideline text;
- confirmation that the student prompt contains no guideline.

If a task has no trustworthy oracle source, it may be used for baseline environment testing but not for the paired RLSD PoC.

## 9. Experiment structure

The next Codex task should not begin with a long train.

### Phase 1 — base-policy task screen

Use multiple real Endless tasks and repeated rollouts per task without updates.

Goal: find a fixed subset with meaningful mixed outcome rates.

### Phase 2 — nonzero-signal runtime gate

On the selected subset, run one real GRPO batch and require:

- at least one mixed-outcome group;
- finite nonzero GRPO advantages;
- nonzero actor gradient;
- RLSD changes `advantages_for_pg` only on action tokens;
- verifier reward remains identical between baseline and treatment computation.

### Phase 3 — short controlled pilot

Only after Phase 2 passes, run a short baseline-vs-Terminal-RLSD pilot from the same initial checkpoint and matched experiment config.

This pilot is for signal direction and stability, not a publication claim.

## 10. Comparison protocol

Lock between baseline and treatment:

- model/checkpoint;
- task set and split;
- oracle-eligible task universe;
- rollout sampling parameters;
- group size;
- max turns;
- verifier and reward;
- optimizer and learning rate;
- batch sizes;
- total update count;
- seeds;
- policy-loss implementation;
- hardware allocation where feasible.

Only the RLSD condition may add:

- privileged teacher context;
- teacher no-grad scoring;
- RLSD advantage transformation.

For the initial-state mechanistic comparison, capture one rollout batch once and fork baseline/RLSD calculations from that same batch if practical. For multi-step learning comparisons, separate runs from the same checkpoint are expected because policies diverge after updates.

## 11. Pilot metrics

At minimum record:

### Task / reward

- success rate;
- pass@G;
- per-task success rate;
- mixed/all-zero/all-one group fractions.

### Optimization

- raw GRPO advantage mean/abs mean/std;
- fraction of nonzero advantage action tokens;
- policy loss;
- grad norm;
- KL if the pinned setup uses it;
- update count.

### RLSD

- delta mean / abs mean;
- weight mean;
- high/low clip ratios;
- reweighted advantage mean / abs mean;
- action-token ratio;
- teacher forward time;
- missing-oracle ratio.

### Systems

- rollout wall time;
- policy-train wall time;
- total step time;
- GPU allocation;
- per-GPU peak memory;
- environment/container failure rate.

## 12. 8×4090 policy

Use the 8 GPUs to improve throughput only after the screening and nonzero-signal gate are stable.

The formal topology should be chosen from measured memory/throughput rather than assumed in advance.

Do not occupy all 8 GPUs during debugging when 1–4 are sufficient.

All existing shared-lab safety constraints remain mandatory.

## 13. Go / no-go criterion for a longer experiment

A longer baseline-vs-RLSD experiment is allowed only if:

1. real mixed-outcome GRPO groups are observed;
2. nonzero actor gradients occur;
3. RLSD produces finite, nontrivial action-token reweighting;
4. baseline and RLSD reward semantics are identical;
5. no target-alignment or observation-credit regression appears;
6. peak memory is measured and an 8-GPU layout is shown safe;
7. a short pilot completes stably.

Only after these gates pass should the project choose training horizon and multi-seed formal comparison.
