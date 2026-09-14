# Supervisor Review — User-Space Runtime Unblocked

Date: 2026-09-14
Reviewed implementation/report commit: `ec20faa254a39dd18e632c6436c2c502ab557f60`

## Decision

**PASS.** The shared-lab-server infrastructure gate is now closed for the Terminal-RLSD PoC.

The following have been demonstrated without sudo, system/global modification, or interference with other users:

- official relocatable Apptainer/fakeroot toolchain under `YWJ_ROOT`;
- root-mapped namespace + fakeroot helper active;
- Ubuntu `apt` package-install canary;
- build of an unmodified real Endless task definition;
- real task initial-state verification;
- real task solution/final-artifact verification;
- clean-reset verification.

The project should **stop spending effort on container-runtime workarounds** unless a new runtime failure is discovered in the actual rollout path.

## Remaining research/runtime gates

Only three gates remain before formal comparative training:

1. **Real multi-turn Endless rollout** through pinned SkyRL/Endless runtime.
2. **Runtime GRPO verification** (not config-only): grouped rollouts, GRPO branch execution, shapes/masks/rewards.
3. **One real optimizer-step smoke** with Terminal-RLSD disabled and enabled from the same initial checkpoint/config.

No multi-step or formal baseline-vs-RLSD training should start before those gates pass.

## Runtime invariants that remain locked

- Use exact pinned Endless/SkyRL commits already audited.
- Use explicit `advantage_estimator=grpo`; never rely on Endless default GAE.
- Keep verifier reward binary and unchanged.
- Use SkyRL `loss_mask` as the action-token credit/loss mask.
- Teacher gets only `oracle_guideline` as additional privileged context.
- Teacher scores exactly the sampled student `response_ids` and performs no rollout/environment interaction.
- Teacher forward is same-module + `torch.no_grad()`.
- Terminal-RLSD must remain feature-flagged and default-off.
- Baseline and treatment must share rollout/task/model/reward/GRPO/actor-loss semantics; only the advantage transformation differs.

## Server safety remains mandatory

All mutable files, environments, caches, Ray temp directories, model paths, task images, logs, and checkpoints must remain under the user's `YWJ` directory tree.

Do not use sudo, install system packages, edit `/etc`, change global CUDA/Ray/Docker/Apptainer configuration, kill unrelated processes, or clean shared/global temp areas.

## Task-layout note

The task used for container/verifier validation is not automatically assumed to match the pinned historical `SkyRLContainerEnv` file-layout contract.

For runtime validation:

- prefer one of the three already obtained real Endless tasks that most closely matches the pinned runtime expectations;
- if official dataset layout differs only in names/placement, use a **project-owned staging adapter** that copies/renames artifacts without modifying verifier contents, task semantics, or reward;
- do not rewrite tests merely to make the runtime pass.

## Model choice for smoke

Use the smallest practical real model already validated on the server, preferably the existing local Qwen3-1.7B checkpoint, for correctness/integration smoke if the pinned SkyRL/vLLM stack supports it.

The formal PoC model choice is a later scientific decision. Do not spend 8 GPUs merely to validate plumbing.

## Next task

Execute:

`codex/08_RUNTIME_ROLLOUT_GRPO_ONE_STEP.md`

A pass of that task authorizes design of the formal 8-GPU baseline-vs-Terminal-RLSD experiment.