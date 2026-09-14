# Supervisor Review — GPU Server Blockers

Date: 2026-09-14

Reviewed implementation/validation commit:

`8b6875396807ea6588e30aee9835b10070e3e0e1`

## Decision

The Terminal-RLSD method is **not rejected** by the server validation result.

The following real-model correctness gates passed:

- real Qwen tokenizer / chat-template alignment;
- exact teacher target suffix equality with student response IDs;
- real same-module no-grad teacher forward;
- matching `[B,L]` teacher/student log-probability tensors;
- action-only `loss_mask` semantics;
- finite real-model RLSD reweight computation.

The current blockers are infrastructure/runtime blockers:

1. pinned Endless execution requires Apptainer/Singularity;
2. the server's existing Ray 2.58 environment is incompatible with the pinned SkyRL stack;
3. real Endless artifacts were not downloaded/staged in the previous validation.

## Route selection

Do **not** migrate to current SkyRL main yet.
Do **not** replace Endless's container runtime with an ad-hoc Docker backend yet.
Do **not** modify the lab server globally.

First attempt a completely project-local recovery under the user's `YWJ` directory:

1. create an isolated Python environment under `YWJ` with a compatible Python and Ray 2.44 stack;
2. install/use a relocatable non-setuid Apptainer under `YWJ` if host user namespaces allow it;
3. obtain exactly three official Endless task artifacts from the public release and stage them under `YWJ`;
4. rerun only the previously blocked gates: real container/verifier → real rollout → runtime GRPO → one optimizer step.

## Safety boundary

All writes, environments, caches, models, datasets, containers, Ray temp state, logs, and processes must belong to this project and reside below the user's `YWJ` directory tree.

No `sudo`; no system package installation; no `/etc` edits; no global Python/CUDA/Ray changes; no killing or resetting other users' processes; no global Docker/Ray cleanup.

If the host kernel/admin configuration prevents unprivileged Apptainer, stop and report the exact administrator requirement instead of modifying the server.

## Why this route is preferred

- The model/token alignment and RLSD computation already passed, so changing training frameworks now would introduce unnecessary new variables.
- Ray 2.44 has CPython 3.12 Linux wheels, so the existing Ray 2.58 install does not need to be touched; a separate user-owned environment can be created.
- Current Apptainer documentation supports relocatable unprivileged installs; whether they run depends on host user-namespace settings, which can be checked read-only.
- The official Endless dataset contains task directories with environment definitions, initial/final tests, solution summaries, and reference solutions, so the task-artifact gap should be addressed by targeted download/staging rather than treated as a dataset absence.

## Gate after recovery attempt

Only if project-local Ray + unprivileged Apptainer cannot be made to work without administrator changes should we compare alternatives:

- request administrator installation/enablement of Apptainer;
- adapt Endless runtime to an already-approved container backend;
- migrate the integration to a newer maintained SkyRL stack.

That architectural decision is deferred until the user-space recovery attempt produces concrete evidence.