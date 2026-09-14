# RLSD-Terminal Execution Environment Policy

This document defines where Codex should execute each stage of the RLSD-Terminal workflow.

## Principle

Use the local machine only for lightweight engineering validation. Use the GPU server for any workload involving real model inference, vLLM/Ray rollout, multi-container terminal environments, teacher forward passes, or RL training.

Do **not** force GPU/model workloads onto the local machine merely to complete a task.

## Local machine: allowed / preferred

The local machine is appropriate for:

- Git operations and repository synchronization;
- code reading / static audit / grep / call-chain tracing;
- dependency and import inspection when lightweight;
- config parsing and validation;
- CPU-only unit tests;
- synthetic tensor tests for RLSD formulas;
- mask tests such as `[A1][O1][A2]` with `loss_mask`;
- teacher/student target-alignment tests using synthetic token ids;
- mock environment / mock rollout tests;
- dataset schema inspection;
- creating scripts, patches, docs, and experiment configs;
- checking whether the pinned SkyRL commit exposes the required APIs, provided this does not require heavy CUDA packages or large model downloads.

If dependency installation becomes heavy, CUDA-specific, or destabilizes the local environment, stop and move that validation to the server.

## GPU server: required / preferred

Run the following on the server:

- installation of the actual CUDA / vLLM / Ray training stack;
- real Endless Terminals container execution at nontrivial scale;
- downloading/loading the real base model;
- real model multi-turn rollout;
- teacher privileged-context forward passes;
- student/teacher logprob alignment with the actual tokenizer/model;
- one-real-minibatch / one-optimizer-step smoke validation;
- GPU memory profiling;
- any PPO/GRPO/RLSD run;
- baseline vs Terminal-RLSD experiments;
- task-success-rate sweep / task filtering;
- multi-GPU jobs.

Expected available research server budget is roughly 4× RTX 4090, with possible expansion to 8× RTX 4090. Design the PoC to work on 4 GPUs first unless there is a clear reason otherwise.

## Task-02 execution split

For `codex/02_TERMINAL_RLSD_MINIMAL_IMPLEMENTATION.md`:

### Phase A — local-friendly

Do locally if convenient:

1. sync repository and upstream commits;
2. inspect the SkyRL historical compatibility candidate;
3. static compatibility checks;
4. implement project-owned helper/config/patch files;
5. unit-test RLSD reweighting on synthetic tensors;
6. unit-test `loss_mask` action-only semantics;
7. unit-test teacher/student target-id equality with synthetic examples;
8. prepare bootstrap scripts and server commands.

### Phase B — server-required

Move to the GPU server before doing:

1. actual CUDA/vLLM/Ray environment bring-up;
2. real-model tokenizer/chat-template teacher-context alignment;
3. real Endless multi-turn rollout;
4. real teacher no-grad forward;
5. one-minibatch or one-optimizer-step smoke test;
6. any GRPO/RLSD training.

## Stop condition on local machine

If Codex reaches a step that requires substantial model download, CUDA compilation, GPU runtime, vLLM, Ray cluster execution, multiple Docker/Singularity environments, or more than lightweight inference, it should **stop local execution** and produce a server handoff instead of attempting a degraded local substitute.

The handoff should include:

- exact git commit(s);
- exact commands to execute on server;
- dependencies/environment requirements;
- expected outputs/logs;
- success criteria;
- estimated GPU count needed (prefer 4×4090 first);
- any data/model paths that must be configured.

## Reporting requirement

Every implementation/smoke report should state explicitly which checks were:

- `LOCAL_VERIFIED`
- `SERVER_VERIFIED`
- `NOT_YET_VERIFIED`

Never report a real GPU/model-path claim as verified if only a synthetic or CPU mock was run.