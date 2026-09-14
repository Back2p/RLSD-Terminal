# User-space server unblock report

Date: 2026-09-14
Host: `lh4090-node031`
Repository: `RLSD-Terminal`
Repository HEAD at execution: `80f46fa7d2ff8f99c20ccd55a1bf0914d28e431f`

## Scope and safety

This run followed `codex/EXECUTION_ENVIRONMENT_POLICY.md` and `codex/SHARED_LAB_SERVER_SAFETY.md`.

Primary server-created recovery artifacts are below:

```
/mnt/data/ywj/rlsd_terminal_server_unblock
```

This includes `repo/`, `upstreams/`, `envs/`, `tools/`, `cache/`, `tmp/`, `data/endless_smoke/`, and `logs/`.

Apptainer's per-user instance metadata/log directory (`/mnt/data/ywj/.apptainer`) and the uv installer helper path (`/mnt/data/ywj/.local`) also remained inside the user's YWJ tree; neither is a system path.

The pre-existing environment, model, and dirty source checkout were not modified:

- `/mnt/data/ywj/rlsd_reproduction_20260907/venv`
- `/mnt/data/ywj/world_model_phase2_pilot_20260827/models/Qwen3-1.7B`
- `/mnt/data/ywj/rlsd_reproduction_20260907/sources/RLSD`

No sudo was used. No system configuration, sysctl, AppArmor, subuid/subgid, system package, service, or global cache was changed. The only terminated processes were the exact user-owned stalled package-install/download PIDs started by this run, after read-only PID verification; no other user's process was stopped.

No GPU job was started and no model was loaded.

## Gate A — independent Python 3.12 + Ray 2.44

Result: **PASS**

The independent environment is:

```
/mnt/data/ywj/rlsd_terminal_server_unblock/envs/skyrl-ray244-py312
```

Recorded versions are in [09_USERSPACE_SERVER_ENV_LOCK.txt](09_USERSPACE_SERVER_ENV_LOCK.txt). Key versions:

- uv 0.12.13, installed below the recovery root
- Python 3.12.14, managed below the recovery root
- Ray 2.44.0 exactly
- Ray wheel SHA256: `0d65ac523801e40a397bbf552f406867bb9469dd261046ca63cdc2ec3110db87`
- torch 2.7.0+cpu
- transformers 5.17.0
- func_timeout 4.3.5
- pytest 9.1.1

Pinned source checkouts used:

- Endless: `99f4c74b75faacf21e53d3dc01df170902e924cb`
- SkyRL: `fc591709e31e215c0147db748cb03208bb1c9e8b`

The following imports passed in the new environment:

```python
ray
ray.util.scheduling_strategies.PlacementGroupSchedulingStrategy
skyrl_train
skyrl_gym
generator
skyrl_train.workers.worker
skyrl_train.trainer
skyrl_train.inference_engines.inference_engine_client
skyrl_train.generators.skyrl_gym_generator
train.main_endless
```

The exact Ray version assertion passed. The environment was not used for training or GPU execution.

## Gate B — user-space non-root Apptainer

Result: **BLOCKED**

Read-only host checks:

- Ubuntu 22.04.5
- kernel 5.15.0-186
- `user.max_user_namespaces=2062426`
- `kernel.unprivileged_userns_clone=1`
- `unshare -Ur true` returned 0
- no system Apptainer/Singularity
- no `newuidmap` or `newgidmap`
- no Go compiler
- runtime `libseccomp.so.2` exists, but `pkg-config libseccomp` is unavailable

The official Apptainer 1.5.3 Debian release asset was downloaded and extracted without package installation:

- source: https://github.com/apptainer/apptainer/releases/download/v1.5.3/apptainer_1.5.3_amd64.deb
- SHA256: `82b0bdddf459087d202383360b8318d526ad6826c748a2f669913cc6aef9ee40`
- extracted under `tools/apptainer/`
- `apptainer version` passed and reported 1.5.3

The official Docker Hub smoke was attempted as required but timed out:

```
failed to get checksum for docker://alpine:latest:
pinging container registry registry-1.docker.io:
dial tcp 199.16.158.8:443: i/o timeout
```

A second official minimal path used the Alpine 3.24.1 minirootfs:

- source: https://dl-cdn.alpinelinux.org/alpine/latest-stable/releases/x86_64/alpine-minirootfs-3.24.1-x86_64.tar.gz
- official SHA256 verified: `41f73e3cf5fa919b8aa5ca6b30dc48f0da2720776d7423e2a7748211456fe081`
- sandbox `exec` passed
- prepared sandbox `instance start/list/exec/shell/stop` all returned 0

The required build gate did not pass. Both `apptainer build --fakeroot --sandbox ...` and the implicit-fakeroot form without the flag stopped with:

```
Fakeroot requested with unprivileged workflow, fallback to newuidmap/newgidmap
FATAL: newuidmap was not found in PATH (...),
required with fakeroot and unprivileged installation when user is in /etc/subuid
```

Therefore the installed user-space binary is not claimed as a complete Gate B pass. No helper, setuid bit, system package, or system configuration was added. The precise smallest administrator request is in [09_ADMIN_RUNTIME_REQUEST.md](09_ADMIN_RUNTIME_REQUEST.md).

## Gate C — three real Endless tasks

Result: **PASS**

Source:

- dataset: https://huggingface.co/datasets/obiwan96/endless-terminals
- fixed revision: `eddf3b4683be5d78a22a08423b9d7f90c1221556`
- files were fetched from the official `resolve/<revision>` paths
- server-side HF access timed out, so the same fixed official files were downloaded locally and copied into the server recovery root
- no full dataset was downloaded or committed

All files are below:

```
/mnt/data/ywj/rlsd_terminal_server_unblock/data/endless_smoke/
```

Server-side validation found no missing/empty required artifact, JSON/TOML/Python/bash parse error, or symlink:

| Task | Files | Bytes | Canonical task digest |
|---|---:|---:|---|
| `task_000000_02c76919` | 11 | 230999 | `da69d406abbe3eb122edf5a1d66794243813e09e9afac35a32c62f194e8fa27a` |
| `task_000000_03ff931e` | 11 | 340309 | `3aa75753258b4ba5e93079085cfa5151e26e0ce6b71162c31cd0e6c151179fa1` |
| `task_000000_0b8658d4` | 10 | 62638 | `bd8086d110103a21674e22ef2c9695aaab8ae547a50669a756f414d0b4646df7` |

The optional model summary is absent for `task_000000_0b8658d4`; its non-empty `solution/o3_summary.json` is present and parsed. All three have instruction, task metadata, environment Dockerfile/Apptainer definition, initial-state test, test wrapper/final-state test, solution script, and non-empty `o3_summary.json`.

## Downstream stages

Because Gate B is blocked, the task's recovery rule stopped execution before the dependent stages:

- real container/verifier: **NOT_RUN**
- real Endless rollout: **NOT_RUN**
- runtime GRPO: **NOT_RUN**
- one optimizer step: **NOT_RUN**
- GPU allocation: **none**

## Remaining blocker

The host enables unprivileged user namespaces, but does not expose the `newuidmap/newgidmap` helpers required by Apptainer's unprivileged fakeroot build path. Providing an administrator-approved rootless Apptainer runtime or the narrowly scoped uidmap prerequisite is required before real Endless container/verifier validation can begin. No sudo or global workaround was attempted.
