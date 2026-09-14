# RLSD-Terminal Execution Environment Policy

This document defines where Codex should execute each stage of the RLSD-Terminal workflow.

## Principle

Use the local machine only for lightweight engineering validation. Use the GPU server for any workload involving real model inference, vLLM/Ray rollout, multi-container terminal environments, teacher forward passes, or RL training.

Do **not** force GPU/model workloads onto the local machine merely to complete a task.

## Available server budget

The project currently has **exclusive access to 8 × RTX 4090 GPUs**.

Treat the 8-GPU server as the default execution environment for all real-model and RL workloads. Do not constrain the PoC around a 4-GPU limit unless a smaller allocation is deliberately chosen for a smoke test.

This does **not** mean every command should reserve all 8 GPUs. Use the smallest allocation that answers the current question:

- 1 GPU: tokenizer/model-load sanity checks or very small inference checks when possible;
- 1–2 GPUs: minimal real-model rollout / teacher-forward smoke tests when the stack allows it;
- 4 GPUs: intermediate integration tests or small RL jobs if useful;
- 8 GPUs: baseline-vs-RLSD PoC training, larger rollout concurrency, or memory/throughput-sensitive runs.

For the first scientific PoC, prefer keeping the model size modest (e.g. the same ~8B-class model used by the chosen Terminal-RL baseline) and spend the extra GPUs on reliable rollout/training throughput and controlled comparisons rather than immediately scaling model size.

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

Move to the 8×4090 GPU server before doing:

1. actual CUDA/vLLM/Ray environment bring-up;
2. real-model tokenizer/chat-template teacher-context alignment;
3. real Endless multi-turn rollout;
4. real teacher no-grad forward;
5. one-minibatch or one-optimizer-step smoke test;
6. any GRPO/RLSD training.

For the first server validation, Codex should first determine the minimum GPU count that can execute the smoke path cleanly, then scale to 8 GPUs for the controlled baseline-vs-RLSD PoC rather than using all 8 GPUs before correctness is established.

## Stop condition on local machine

If Codex reaches a step that requires substantial model download, CUDA compilation, GPU runtime, vLLM, Ray cluster execution, multiple Docker/Singularity environments, or more than lightweight inference, it should **stop local execution** and produce a server handoff instead of attempting a degraded local substitute.

The handoff should include:

- exact git commit(s);
- exact commands to execute on server;
- dependencies/environment requirements;
- expected outputs/logs;
- success criteria;
- recommended GPU count for that stage (1–2 for smoke where possible, up to 8 for PoC training);
- any data/model paths that must be configured.

## Reporting requirement

Every implementation/smoke report should state explicitly which checks were:

- `LOCAL_VERIFIED`
- `SERVER_VERIFIED`
- `NOT_YET_VERIFIED`

Never report a real GPU/model-path claim as verified if only a synthetic or CPU mock was run.