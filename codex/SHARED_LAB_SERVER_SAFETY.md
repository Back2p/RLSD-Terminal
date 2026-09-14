# Shared Laboratory Server Safety — READ BEFORE ANY SERVER COMMAND

This is a **hard execution policy** for every Codex task that touches the laboratory GPU server.

The server is a shared research machine. Even though the RLSD-Terminal project currently has access to all 8 RTX 4090 GPUs, Codex must not treat the machine as a disposable private workstation.

## 1. YWJ-only write boundary

All project-owned writes must remain under the user's own **`YWJ` directory tree**.

Before doing real work, resolve and record the exact absolute `YWJ` root. Every writable path used by the project must be a descendant of it.

This includes:

- repository clones/worktrees;
- virtual/conda/uv environments;
- Hugging Face/model caches;
- datasets;
- Endless task staging;
- checkpoints;
- Ray temp/session paths;
- vLLM caches;
- Torch extension caches;
- Apptainer/Singularity cache/tmp/image paths where configurable;
- logs;
- experiment outputs;
- temporary files;
- downloaded archives.

Outside `YWJ`, only safe read-only inventory is allowed unless the user explicitly authorizes something else.

Do not create, edit, move, chmod/chown, or delete files in another lab member's directories or shared project directories.

## 2. No system-wide administration

Do not use this project as a reason to alter the server globally.

Forbidden unless the user explicitly obtains/authorizes admin intervention:

- `sudo` package installation;
- edits under `/etc`, `/usr`, `/opt`;
- modifying system CUDA/NVIDIA drivers;
- modifying Docker daemon settings;
- global Python/conda/pip changes;
- systemd/service restart;
- reboot/shutdown;
- firewall/network configuration changes;
- mount changes;
- SSH/server configuration changes;
- changing shared environment modules.

If a dependency requires privileged changes, stop and report the blocker. Prefer user-space environments inside `YWJ`.

## 3. Never interfere with other users' processes

Codex may inspect the machine with read-only commands such as `nvidia-smi`, `ps`, `top`, scheduler/status tools, disk/memory status, and port checks.

Codex must **not**:

- kill/pause/renice/restart another user's process;
- attach debugger/profiler to an unrelated process;
- delete another user's Ray/Docker/Apptainer/tmp/cache state;
- run broad destructive process commands such as `pkill`, `killall`, or global `ray stop --force`;
- run `docker system prune` or global cache cleanup;
- clear shared `/tmp` or `/dev/shm`;
- take over ports already in use;
- remove lock files owned by another process/user;
- change global services to make this project work.

Codex may terminate only processes it started for this project and can positively identify as project-owned.

## 4. GPU/resource etiquette

All 8 GPUs are currently available to the user, but resource usage should still be deliberate.

Before every GPU-heavy stage:

1. run and record `nvidia-smi`;
2. confirm selected GPUs are free/assigned to this project;
3. set explicit `CUDA_VISIBLE_DEVICES`;
4. start with the minimum GPU count needed for the current correctness question;
5. store logs/PIDs/job metadata inside `YWJ`;
6. avoid unnecessary CPU/RAM/disk-I/O saturation;
7. if another lab user's workload unexpectedly appears, prefer reducing/stopping this project's work rather than touching theirs.

Use 8 GPUs for controlled PoC/training only after smaller correctness gates pass.

## 5. Destructive-command rule

Before any delete/overwrite/recursive permission change/cache cleanup/process termination, verify both:

- the target is project-owned; and
- the target is inside the `YWJ` directory tree, or the process was definitely launched by this project.

If either is uncertain, do not execute the command.

## 6. Server path isolation

Where tools permit configuration, point all mutable paths explicitly under `YWJ`, for example:

```bash
export HF_HOME="$YWJ_ROOT/.cache/huggingface"
export TRANSFORMERS_CACHE="$YWJ_ROOT/.cache/huggingface/transformers"
export TORCH_HOME="$YWJ_ROOT/.cache/torch"
export XDG_CACHE_HOME="$YWJ_ROOT/.cache"
export TMPDIR="$YWJ_ROOT/tmp"
export RAY_TMPDIR="$YWJ_ROOT/tmp/ray"
export APPTAINER_CACHEDIR="$YWJ_ROOT/.cache/apptainer"
export APPTAINER_TMPDIR="$YWJ_ROOT/tmp/apptainer"
```

Exact variables may depend on the installed stack. Do not invent unsupported settings; verify each tool's behavior. The principle is that mutable project state should stay under `YWJ`.

## 7. Mandatory report statement

Every server-validation report must include:

- resolved absolute `YWJ_ROOT`;
- paths used for repo/env/model/data/cache/tmp/logs;
- GPU IDs actually used;
- list of server processes/services started by the project if material;
- confirmation that no non-project process was killed/modified;
- confirmation that no system-wide configuration was changed;
- any blocker that would have required privileged/global changes.

## 8. Stop rather than disturb the server

If completing a step would require touching another user's files/processes, changing shared system state, or using unsafe privileged actions, **stop that step and report the blocker**.

Scientific progress is not a justification for destabilizing a shared laboratory server.