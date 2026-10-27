# Task39 paired evaluation preclaim status

Status: `TASK39_EVAL_HARD_BLOCKED`  
Date: 2026-10-27 (Asia/Shanghai)

## Decision

The 64+64 evaluation did not start. No evaluation Claim, run directory, model
inference, rollout, or verifier call was created. A/C training assets and
historical Claims were not modified.

## Blocking incident

During a read-only timeout-metadata inspection, a diagnostic selected scalar
fields from each staged `task.json` without excluding the `truth` field. This
caused expected-state/answer metadata for the held-out task pool to be emitted
to the tool output. The output was not used to choose seeds, change prompts or
settings, tune either model, or inspect any evaluation outcome. Nevertheless,
this violates Issue #39's no-held-out-solution-access gate. The exposed content
is intentionally not reproduced here or in the GitHub handoff.

Because the frozen Task39 evaluation pool is now answer-exposed to the
evaluation operator, this run cannot honestly proceed under its registered
outcome-held-out protocol without a Supervisor decision. No replacement task
pool or changed protocol is selected here.

## Checks completed before stopping

- The locked v2 EVAL16 SIF manifest file SHA256 matched the pinned value
  `aa4f19e4e54cbb8b804c23ddc0144ce564c9282f425859ea6b6705142d5f2e6e`.
- A single sequential SHA256 pass over the 16 rebuilt SIFs matched the
  per-image identities recorded in that manifest.
- A and C resolved training configs both specify H8, 4096 generated tokens
  per turn, greedy evaluation (`temperature=0`, `top_p=1.0`); this is not a
  complete frozen 64-slot registration. No slot schedule was finalized.
- No full A/C model-shard hash/freeze receipt or complete training closeout was
  produced in this attempt; those gates must not be represented as passed.
- A/C training Claims remain the only files in the Task39 claims directory.
- At the post-stop snapshot, all eight authorized GPUs had 0 MiB used, no
  compute applications were listed, and no GPU/container was stopped or
  modified. The mentor `verl` listener was not touched.

## Required Supervisor decision

Choose whether to (a) retire the exposed 16-task pool and authorize a newly
frozen, independently outcome-unseen evaluation pool under a revised protocol,
or (b) explicitly revise the scientific status/label and authorize evaluation
on the existing pool with the answer-metadata exposure disclosed. Neither path
is taken by this report.
