# RLSD-Terminal Execution Environment Policy

This document defines where Codex should execute each stage of the RLSD-Terminal workflow and the mandatory safety boundary for using the shared laboratory server.

## Principle

Use the local machine only for lightweight engineering validation. Use the GPU server for any workload involving real model inference, vLLM/Ray rollout, multi-container terminal environments, teacher forward passes, or RL training.

Do **not** force GPU/model workloads onto the local machine merely to complete a task.

## Mandatory shared-lab server safety policy

The GPU machine is a **shared laboratory server**, even though the project currently has access to all 8 RTX 4090 GPUs. Codex must behave as a careful guest on a shared research system.

### Hard filesystem boundary

All project work must stay under the user's own **`YWJ` directory tree** on the server.

Codex must first identify the exact absolute path of the user's `YWJ` workspace and record it in the server validation report. After that, all writable project paths must be descendants of that path.

This includes, but is not limited to:

- Git repositories and worktrees;
- Python/uv/conda environments;
- Hugging Face/model caches;
- datasets and staged Endless tasks;
- Ray temporary/session directories;
- vLLM caches;
- Torch extension caches;
- Apptainer/Singularity cache/tmp directories where configurable;
- container images built for this project;
- checkpoints;
- experiment outputs;
- logs;
- temporary files;
- downloaded archives;
- generated scripts and patches.

Do **not** create, modify, move, chmod/chown, or delete files outside the user's `YWJ` directory tree unless the action is strictly read-only and necessary for inventory (for example `nvidia-smi`, `which apptainer`, or reading system version information).

Do not use another lab member's home/project/cache/tmp directory for storage or execution.

### No system-wide changes

Do not perform system-level administration for this project. In particular:

- no `sudo` installation or package changes;
- no modification of `/etc`, `/usr`, `/opt`, system CUDA, NVIDIA driver, Docker daemon, system Python, global conda, systemd, PAM, SSH configuration, firewall, mounts, or scheduler configuration;
- no global `pip install` into shared/system environments;
- no changes to shared environment modules;
- no daemon restart/reload;
- no reboot/shutdown;
- no attempt to repair the server by changing global configuration.

If a required dependency needs privileged/system-wide changes, **STOP** and report the blocker. Prefer user-space environments under `YWJ`.

### Do not interfere with other users or processes

Before GPU-heavy work, inspect the machine with read-only commands such as `nvidia-smi`, `ps`, and available scheduler/status tools.

Even if all 8 GPUs are currently assigned to this project, Codex must not assume unrelated processes are disposable.

Strictly forbidden:

- killing, pausing, renicing, attaching debuggers to, or restarting processes not launched by this project;
- deleting another user's lock/session/temp/cache files;
- clearing shared `/tmp`, `/dev/shm`, Ray state, Docker/Apptainer state, or GPU processes globally;
- running broad commands such as `pkill`, `killall`, `ray stop --force`, `docker system prune`, `apptainer cache clean` against shared/global state unless the target is provably project-owned and isolated under `YWJ`;
- taking ports already in use by other users;
- changing global environment variables or services in a way that affects other sessions;
- monopolizing CPU/RAM/disk I/O unnecessarily when a smaller smoke test answers the question.

Codex may stop only processes that it started for this project and can positively identify as project-owned.

### Resource etiquette

Use the smallest resource allocation needed for the current validation step. The fact that 8 GPUs are currently available does not justify occupying all 8 for tokenizer checks, unit tests, or one-forward smoke tests.

Before launching a multi-GPU job:

1. record `nvidia-smi`;
2. confirm the selected GPUs are free/assigned for this project;
3. set explicit `CUDA_VISIBLE_DEVICES`;
4. keep logs and PID/job metadata under `YWJ`;
5. avoid unbounded background jobs;
6. ensure failed jobs clean up only their own child processes and project-local temp state.

If unexpected workloads from other lab users appear, prefer reducing/stopping this project's work rather than interfering with theirs.

### Destructive-command guardrail

Before any deletion, cleanup, overwrite, recursive permission change, cache cleanup, or process termination, Codex must verify that the target is both:

1. project-owned, and
2. inside the user's `YWJ` directory tree or a process definitely launched by this project.

If ownership/scope is uncertain, do not execute the destructive command.

## Available server budget

The project currently has **exclusive access to 8 × RTX 4090 GPUs for the planned work**, subject to the shared-lab safety rules above.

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

Run the following on the server, while obeying the `YWJ`-only safety boundary:

- installation of the actual CUDA / vLLM / Ray training stack in a user-space environment;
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

The server report must additionally state:

- the resolved absolute `YWJ` project root;
- where model/data/cache/temp/log paths were placed;
- which GPUs were used;
- confirmation that no system-wide configuration or non-project process was modified.

Never report a real GPU/model-path claim as verified if only a synthetic or CPU mock was run.