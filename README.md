# RLSD-Terminal

Research project for migrating **RLSD (Self-Distilled RLVR)** from single-turn reasoning to **multi-turn Terminal Agents**.

## Current goal

Build a minimal, faithful **Terminal-RLSD v0** that keeps the original RLSD credit-reweighting mechanism while replacing the single response with an interactive terminal trajectory:

\[
\tau=(x,a_1,o_1,\ldots,a_K,o_K)
\]

The first-stage hypothesis is:

> With the same episode-level verifier reward, privileged-teacher token reweighting can improve long-horizon credit assignment and terminal-task success rate over a plain multi-turn GRPO baseline.

## Repository structure

- `docs/01_RLSD_TERMINAL_MIGRATION_V0.md` — formal migration design and equations.
- `docs/02_ENVIRONMENT_SELECTION.md` — environment/data selection and first experiment recommendation.
- `docs/03_ENDLESS_SKYRL_CODE_AUDIT.md` — completed Endless × SkyRL × RLSD code audit.
- `docs/04_SUPERVISOR_REVIEW_AND_POC_DECISIONS.md` — audit review and locked PoC decisions.
- `codex/01_ENDLESS_SKYRL_CODE_AUDIT.md` — completed Codex audit task.
- `codex/02_TERMINAL_RLSD_MINIMAL_IMPLEMENTATION.md` — current Codex implementation/smoke-validation task.

## Locked PoC decisions

- **Training environment:** Endless Terminals + a compatibility-tested pinned SkyRL commit.
- **RL estimator:** explicitly use **GRPO**; do not inherit Endless's audited default GAE setting.
- **Baseline:** multi-turn GRPO with binary final verifier reward.
- **Treatment:** identical GRPO pipeline + RLSD action-token credit redistribution.
- **RLSD mask:** SkyRL `loss_mask` (Agent action only), not `response_mask`.
- **Teacher v0:** same policy module, second `torch.no_grad()` privileged-context forward.
- **Teacher target:** exactly the same sampled student response/action tokens.
- **Privileged context:** verified successful solution summarized as an abstract `oracle_guideline`.
- **Actor loss:** keep existing SkyRL PPO/GRPO ratio/clipping/reduction unchanged.
- **Held-out evaluation:** Terminal-Bench after the PoC is stable.

## Current stage

The first code audit is complete. It established that:

- multi-turn environment observations stay in causal context but receive `loss_mask=0`;
- GRPO outcome advantages are generated before actor policy loss and provide a clean RLSD insertion boundary;
- RLSD official implementation performs advantage reweighting before the existing policy loss;
- Endless does not pin SkyRL and its old launcher is incompatible with current SkyRL `main`;
- Endless's audited default estimator is GAE, so the RLSD PoC must explicitly switch to GRPO.

## Immediate next step

Execute:

`codex/02_TERMINAL_RLSD_MINIMAL_IMPLEMENTATION.md`

This stage performs:

1. SkyRL compatibility pin/smoke validation;
2. explicit GRPO configuration;
3. teacher-only oracle metadata path;
4. same-target privileged teacher scoring;
5. action-only RLSD advantage transformation behind a default-off feature flag;
6. unit tests and a minimal smoke path.

Do **not** start a long comparative GPU RL experiment until the smoke-validation acceptance criteria are satisfied.