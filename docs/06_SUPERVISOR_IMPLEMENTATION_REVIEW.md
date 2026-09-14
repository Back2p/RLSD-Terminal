# Supervisor Review — Minimal Terminal-RLSD Implementation

Reviewed commit: `d994cdcb5ea428094a307973946f29c81cc8183b`

## Decision

**Conditionally approved for GPU/server validation.**

The implementation is structurally consistent with the agreed Terminal-RLSD v0 design and is ready for real-model / real-environment smoke validation. It is **not yet approved for formal comparative RL training**.

## What passed review

### 1. RLSD transformation boundary is correct

`src/terminal_rlsd/advantages.py` keeps the existing GRPO/PPO objective intact and transforms the already-computed advantage immediately before policy-loss consumption.

The implementation follows the audited RLSD simple-path semantics:

- `delta = teacher_logprob - student_logprob` with detached teacher/student evidence;
- `w = exp(sign(A) * delta)`;
- clipped evidence weighting;
- lambda interpolation;
- transformed advantage only affects policy-gradient input.

### 2. Multi-turn action masking is correct

Terminal-RLSD uses SkyRL `loss_mask`, not `response_mask`, as the credit mask.

This is required because a flattened multi-turn response contains both:

- Agent-generated action tokens (`loss_mask=1`), and
- environment/template tokens (`loss_mask=0`).

Observation positions retain baseline tensor values internally but are removed from effective actor gradient by the existing SkyRL masked reduction.

### 3. Feature-off path is minimally invasive

When `terminal_rlsd.enabled=false`:

- teacher inputs are not built;
- teacher forward is not called;
- original advantages are passed to existing policy loss;
- rollout, verifier, GRPO, PPO ratio/clipping, and reduction remain unchanged.

This is the correct baseline architecture.

### 4. Teacher/student target policy is conceptually correct

The teacher scores the exact sampled student response token IDs rather than generating a replacement trajectory.

`build_teacher_sequence` copies the student `response_ids` verbatim and changes only the teacher prefix by injecting `oracle_guideline`.

### 5. Padding layout matches the pinned SkyRL implementation

Pinned SkyRL `convert_prompts_responses_to_batch_tensors` uses:

- left padding for prompts;
- right padding for responses.

The project teacher batch also places the raw target response followed by response padding. Therefore the static `[B, L]` suffix layout is consistent with the pinned trainer.

### 6. Multi-turn response template structure is compatible in principle

Pinned SkyRL's multi-turn generator includes generation-prompt / chat-template tokens inside the flattened response segment and masks non-Agent tokens with `loss_mask=0`.

Therefore the teacher construction strategy — teacher-only prefix followed by the exact flattened student response suffix — is structurally plausible. This still requires validation with the real tokenizer/chat template before training.

## Remaining mandatory validation

The current `6 passed` suite is primarily synthetic. The following are still unverified and block formal training:

1. real Qwen tokenizer/chat-template teacher/student target alignment;
2. real same-module privileged teacher forward;
3. actual CUDA/vLLM/Ray stack on the research server;
4. real Endless task/container execution;
5. real solution artifacts and oracle-guideline construction;
6. one real GRPO minibatch / optimizer-step smoke;
7. GPU peak-memory and teacher-forward overhead;
8. no-NaN/no-Inf behavior on real model log probabilities.

## Server policy

The available research server budget is **8× RTX 4090**.

Use the smallest practical allocation for correctness bring-up (1–2 GPUs when possible, 4 if the pinned SkyRL/FSDP layout requires it). Do not occupy all 8 GPUs merely for a smoke check.

After all correctness gates pass, the formal baseline-vs-Terminal-RLSD PoC may use all 8 GPUs.

## Model recommendation for first real smoke

Prefer the model/config already supported by the pinned Endless/SkyRL stack, with **Qwen2.5-7B-class** as the default first real-model smoke target. Do not increase model size until the real alignment and one-step training path are validated.

## Gate for the next stage

Formal comparative training is allowed only after the server validation report demonstrates:

- real environment works;
- real tokenizer target equality holds;
- teacher/student logprob tensors align exactly;
- action-only mask remains correct;
- GRPO is actually active;
- binary verifier reward is unchanged;
- one optimizer step completes without NaN/OOM;
- feature-off baseline remains behaviorally intact.
