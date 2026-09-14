# RLSD-Terminal

Research project for migrating **RLSD (Self-Distilled RLVR)** from single-turn reasoning to **multi-turn Terminal Agents**.

## Current goal

Build a minimal, faithful **Terminal-RLSD v0** that keeps the original RLSD credit-reweighting mechanism while replacing the single response with an interactive terminal trajectory:

\[
\tau=(x,a_1,o_1,\ldots,a_K,o_K)
\]

The first-stage hypothesis is:

> With the same episode-level verifier reward, privileged-teacher token reweighting can improve long-horizon credit assignment and terminal-task success rate over a plain PPO/GRPO baseline.

## Repository structure

- `docs/01_RLSD_TERMINAL_MIGRATION_V0.md` — formal migration design and equations.
- `docs/02_ENVIRONMENT_SELECTION.md` — environment/data selection and first experiment recommendation.
- `codex/01_ENDLESS_SKYRL_CODE_AUDIT.md` — Codex task for repository-level call-chain audit before implementation.

## Current decision

- **Training PoC:** Endless Terminals + SkyRL
- **Baseline:** original multi-turn PPO/GRPO pipeline
- **Treatment:** same pipeline + RLSD token-level credit redistribution
- **Privileged context v0:** oracle/reference solution summarized as a solution guideline
- **Held-out evaluation:** Terminal-Bench after the PoC is stable

## Immediate next step

Do not implement RLSD yet. First complete the code audit from:

`Endless task → dataset → rollout → environment observation → trajectory/mask → verifier reward → advantage → actor loss`

and identify the minimum RLSD insertion point.