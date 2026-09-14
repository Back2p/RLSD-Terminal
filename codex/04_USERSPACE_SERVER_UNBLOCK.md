# Codex Task 04 — User-Space Server Runtime Unblock

## 0. Goal

Resolve the infrastructure blockers from `docs/07_GPU_SERVER_VALIDATION_REPORT.md` **without modifying the shared lab server globally**.

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/07_GPU_SERVER_VALIDATION_REPORT.md`
4. `docs/08_SUPERVISOR_SERVER_BLOCKER_REVIEW.md`

Start from the latest `main`.

This task is an **infrastructure recovery task**, not a formal training experiment.

Do not redesign Terminal-RLSD.
Do not migrate frameworks in this task.
Do not run long RL training.

---

# 1. Non-negotiable shared-server boundary

All mutable state must remain below the user's own `YWJ` directory tree.

The previous validation resolved:

```text
YWJ_ROOT=/mnt/data/ywj
```

Re-confirm this path at task start. If it differs, use the user's actual YWJ root and record it.

The following must all live under `YWJ_ROOT`:

- project checkout;
- upstream checkouts;
- Python installations / virtual environments;
- pip/uv caches;
- Hugging Face caches;
- model files;
- datasets;
- Apptainer installation;
- Apptainer cache/tmp;
- SIF/sandbox/container artifacts;
- Ray session/tmp directories;
- logs;
- checkpoints;
- test outputs;
- temporary files.

Forbidden:

- `sudo`;
- modifying `/etc`, `/usr`, `/opt`, system CUDA, system Python, global Ray, or global Docker configuration;
- installing global packages;
- `pkill`, `killall`, global `ray stop`, `docker system prune`, or cleanup of processes/containers not positively identified as this project's own;
- modifying or deleting another user's files;
- disabling AppArmor / changing sysctl / changing user namespace settings;
- changing server firewall/network configuration;
- using all 8 GPUs for a runtime-install check.

If a required operation needs administrator privilege or host-wide configuration, **stop that gate and report the exact admin requirement**.

---

# 2. Workspace layout

Use one isolated recovery root, e.g.:

```text
$YWJ_ROOT/rlsd_terminal_server_unblock/
  repo/
  upstreams/
  envs/
  tools/
  cache/
    uv/
    pip/
    hf/
    apptainer/
  tmp/
    ray/
    apptainer/
  data/
    endless_smoke/
  logs/
```

Set project-local environment variables before package/runtime work where applicable:

```bash
export YWJ_ROOT=/mnt/data/ywj
export RLSD_UNBLOCK_ROOT="$YWJ_ROOT/rlsd_terminal_server_unblock"
export UV_CACHE_DIR="$RLSD_UNBLOCK_ROOT/cache/uv"
export PIP_CACHE_DIR="$RLSD_UNBLOCK_ROOT/cache/pip"
export HF_HOME="$RLSD_UNBLOCK_ROOT/cache/hf"
export TRANSFORMERS_CACHE="$RLSD_UNBLOCK_ROOT/cache/hf/transformers"
export RAY_TMPDIR="$RLSD_UNBLOCK_ROOT/tmp/ray"
export APPTAINER_CACHEDIR="$RLSD_UNBLOCK_ROOT/cache/apptainer"
export APPTAINER_TMPDIR="$RLSD_UNBLOCK_ROOT/tmp/apptainer"
```

Create only directories under `YWJ_ROOT`.

---

# 3. Gate A — isolated Python 3.12 + Ray 2.44 environment

The existing server environment has Ray 2.58 and must remain untouched.

Create a **new user-owned environment** under:

```text
$RLSD_UNBLOCK_ROOT/envs/skyrl-ray244-py312
```

## 3.1 Python

First check, read-only:

```bash
command -v python3.12 || true
python3.12 --version || true
command -v uv || true
uv --version || true
```

Preferred:

- Python 3.12;
- exact `ray==2.44.0`;
- pinned SkyRL commit `fc591709e31e215c0147db748cb03208bb1c9e8b`;
- pinned Endless commit `99f4c74b75faacf21e53d3dc01df170902e924cb`.

If Python 3.12 is not system-available but `uv` can install a managed Python entirely under `YWJ_ROOT`, that is allowed. Configure its install/cache path under the project root.

Do not modify the existing `/mnt/data/ywj/.../venv` from the previous validation.

## 3.2 Dependency install

Install into the new environment only.

Use the pinned SkyRL dependency metadata as the source of truth. Ensure at minimum that the imports required by the pinned Endless/SkyRL path are present, including `func_timeout` if required.

Do not silently use Ray 2.58.

Verify:

```python
import sys, ray
print(sys.version)
print(ray.__version__)
assert ray.__version__ == "2.44.0"

from ray.util.scheduling_strategies import PlacementGroupSchedulingStrategy
import skyrl_train
import skyrl_gym
```

Then import the actual pinned trainer/worker/inference modules used by Endless.

Record all versions in a lock/report file.

## 3.3 Ray isolation

Any Ray process started in this task must be project-owned and use project-local temp/session state.

Before starting Ray, inspect running Ray processes read-only. Do not stop other users' Ray clusters.

Prefer a task-local `ray.init(...)` / isolated session rather than a global `ray start --head` until required.

If a CLI Ray cluster is required later, give it explicit project-local temp state and only stop the exact cluster/processes started by this task.

### Gate A PASS

Gate A passes when the pinned SkyRL worker/inference imports succeed in the new environment with `ray==2.44.0`.

If this cannot be achieved without touching global state, stop and report.

---

# 4. Gate B — unprivileged Apptainer under YWJ

The pinned Endless runtime invokes Apptainer. Do not replace it with Docker in this task.

## 4.1 Host capability checks — read-only only

Run and record:

```bash
uname -a
uname -r
cat /etc/os-release
sysctl user.max_user_namespaces 2>/dev/null || true
sysctl kernel.unprivileged_userns_clone 2>/dev/null || true
sysctl kernel.apparmor_restrict_unprivileged_userns 2>/dev/null || true
command -v unshare || true
unshare -Ur true; echo "unshare_rc=$?"
command -v curl || true
command -v rpm2cpio || true
command -v cpio || true
command -v fuse-overlayfs || true
command -v newuidmap || true
command -v newgidmap || true
```

These checks are diagnostic only. Do not alter sysctl/AppArmor/subuid/subgid configuration.

## 4.2 Installation route

If unprivileged user namespaces are usable, attempt an official **relocatable non-setuid / unprivileged Apptainer installation** entirely under:

```text
$RLSD_UNBLOCK_ROOT/tools/apptainer
```

Use an official stable Apptainer release / official installation mechanism. Record exact version and source URL/tag.

Prefer downloading the official installer script/file first, inspecting the command/source, then running it with the install prefix under `YWJ_ROOT`; do not pipe unreviewed moving code directly into a privileged shell.

No root/sudo/system install is allowed.

Add only the user-owned binary to this task's `PATH`, e.g.:

```bash
export PATH="$RLSD_UNBLOCK_ROOT/tools/apptainer/bin:$PATH"
```

Set `APPTAINER_CACHEDIR` and `APPTAINER_TMPDIR` to project-local paths.

## 4.3 Minimal runtime checks

Verify:

```bash
apptainer version
apptainer exec docker://alpine:latest /bin/echo hello
```

or another minimal official smoke that does not write outside YWJ.

Then test whether the exact operations used by pinned Endless are supported in this non-setuid environment, especially:

- build / prepare image or sandbox;
- `instance start`;
- `shell` / `exec`;
- `instance stop`.

Do not claim PASS merely because `apptainer version` works.

### Gate B hard stop

If any host policy prevents unprivileged Apptainer — for example disabled user namespaces, AppArmor restrictions requiring sysctl changes, or missing admin-configured prerequisites that cannot be supplied locally — **do not bypass it**.

Create a precise admin request describing only what the administrator would need to provide/enable.

Do not use sudo.

---

# 5. Gate C — obtain exactly three official Endless tasks

The official public dataset is approximately 406 MB and contains per-task directories with environment/solution/tests artifacts.

Do not download thousands of tasks for this gate if targeted download is possible.

Use three task IDs known to expose complete-looking public artifact structure, preferring:

```text
task_000000_02c76919
task_000000_03ff931e
task_000000_0b8658d4
```

If one is incomplete/corrupted, replace it with another complete task and document why.

For each task obtain, under:

```text
$RLSD_UNBLOCK_ROOT/data/endless_smoke/<task_id>/
```

at least:

```text
instruction.md
task.toml                       # if present
environment/Dockerfile
environment/container.def
environment/task.json
environment/test_initial_state.py
tests/test.sh
tests/test_final_state.py
solution/solve.sh
solution/o3_summary.json        # if non-empty/available
```

Use official/reproducible sources only.

Do not commit the full downloaded dataset into GitHub.

## 5.1 Historical-layout staging

The public release layout may differ from the pinned repository's expected task layout.

If needed, write a **project-owned staging adapter** that copies/symlinks the three tasks into the historical layout expected by pinned Endless.

The adapter may change paths only; it must not change:

- task instruction semantics;
- container definition;
- initial/final verifier tests;
- reference solution;
- reward semantics.

Document the mapping exactly.

### Gate C PASS

For all three tasks, confirm the required environment/verifier/solution artifacts exist locally under YWJ and can be parsed/read.

---

# 6. Recovery integration — only if Gate A + B + C all PASS

If all three gates pass, rerun only the previously blocked validation stages from Task 03.

## 6.1 Three real artifact inspections

Inspect all three tasks and their solution artifacts.

For each task:

- verify instruction;
- inspect `solve.sh` / successful solution source;
- inspect `o3_summary.json` when usable;
- reconstruct at least one successful reference path;
- manually author one abstract oracle guideline;
- record source provenance.

Store only the three small oracle records in the project repo.

## 6.2 Real container/verifier gate

For at least one task, then ideally all three:

1. build/prepare environment with project-local Apptainer cache/tmp;
2. run initial-state test if supported;
3. run verified solution;
4. run final verifier;
5. demonstrate success;
6. demonstrate a clean/incorrect control fails when appropriate.

All generated container artifacts stay under YWJ and are not committed.

## 6.3 Real Endless multi-turn rollout

Use the pinned `SkyRLContainerEnv` and the isolated Ray 2.44 environment.

Begin with GPU 0 only if feasible.

Confirm:

```text
Task
-> assistant action
-> terminal execution
-> observation
-> next assistant action
-> ...
-> final verifier
-> binary reward
```

and confirm observation/template tokens remain `loss_mask=0`.

## 6.4 Runtime GRPO

Explicitly verify runtime config resolves to GRPO, not GAE.

Use a tiny group (`n=2` initially, `n=4` only if useful) and verify the actual GRPO code branch executes.

Do not launch a long search for mixed outcomes.

## 6.5 One optimizer-step smoke

Only after container + rollout + runtime GRPO pass:

- one tiny batch;
- real student model;
- real same-module teacher forward;
- real oracle guideline;
- action-only `loss_mask`;
- one baseline computation / one RLSD-enabled step as practical;
- one optimizer step maximum per variant;
- no long training.

Use the minimum GPU count that works. There is no need to occupy all 8 GPUs.

Record peak memory and step time.

---

# 7. Decision tree if still blocked

## Case 1 — Ray user environment fails

Do not patch random Ray APIs.

Report:

- exact Python version;
- exact Ray install error/import error;
- pinned SkyRL requirement producing the failure;
- whether a different isolated Python minor version is likely sufficient.

## Case 2 — Apptainer user-space install fails due host policy

Stop container work and create:

```text
docs/09_ADMIN_RUNTIME_REQUEST.md
```

It should contain the smallest administrator request necessary to support pinned Endless, without asking for broad sudo rights.

Do not automatically switch to Docker.

## Case 3 — public Endless artifacts cannot be downloaded

Record HTTP/tool/data errors and try targeted official download using another supported client. Do not fabricate tasks.

## Case 4 — A/B/C pass but runtime still fails

Treat this as a genuine pinned-stack compatibility issue. Capture exact traceback and then stop before architectural migration.

---

# 8. Deliverables

Create:

```text
docs/09_USERSPACE_SERVER_UNBLOCK_REPORT.md
```

Report:

1. safety compliance / YWJ paths;
2. Gate A Python/Ray result;
3. Gate B Apptainer result;
4. Gate C three-task artifact result;
5. exact environment versions;
6. if recovered: container/verifier result;
7. if recovered: real rollout result;
8. if recovered: runtime GRPO result;
9. if recovered: one-step result;
10. remaining blocker and recommendation.

Commit only small reproducibility files, e.g.:

- environment lock/version file;
- setup script that writes only to YWJ;
- dataset staging adapter;
- 3-task oracle guideline sidecar;
- lightweight smoke tests/configs.

Do not commit caches, venvs, model weights, full dataset, SIF images, Ray temp dirs, or credentials.

Suggested commit message:

```text
chore: recover pinned Terminal-RLSD runtime in user space
```

---

# 9. Completion reply

Reply only with:

```text
User-space server unblock complete.

Commit: <sha>
Gate A Ray 2.44 env: PASS / BLOCKED
Gate B user-space Apptainer: PASS / BLOCKED
Gate C three Endless tasks: PASS / BLOCKED
Real container/verifier: PASS / NOT_RUN / BLOCKED
Real Endless rollout: PASS / NOT_RUN / BLOCKED
Runtime GRPO: PASS / NOT_RUN / BLOCKED
One optimizer step: PASS / NOT_RUN / BLOCKED
GPU allocation used: ...
System/global modifications made: NONE
Other users/processes affected: NONE
Main remaining blocker: ...
Report: docs/09_USERSPACE_SERVER_UNBLOCK_REPORT.md
```

Do not paste the full report into chat.