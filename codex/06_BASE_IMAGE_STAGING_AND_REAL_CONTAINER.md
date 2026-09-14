# Codex Task 06 — Offline Ubuntu Base Image Staging + Real Endless Container Validation

## 0. Role and scope

You are continuing the server-side unblock after:

- Ray/Python userspace gate PASS;
- root-mapped Apptainer minimal build PASS;
- three real Endless tasks PASS;
- real task build blocked only because `ubuntu_22.04.sif` is absent and Docker Hub times out.

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/09_USERSPACE_SERVER_UNBLOCK_REPORT.md`
4. `docs/11_APPTAINER_ROOTMAPPED_RETRY_REPORT.md`
5. `docs/12_SUPERVISOR_BASE_IMAGE_REVIEW.md`

Start from project commit:

`c3091814fd0235820259c6a9bee3012e3bab1e68`

This is still a correctness/integration task, not formal RL training.

The objective is:

> Acquire a reproducible canonical Ubuntu 22.04 amd64 base image without changing the shared server, build at least one real Endless task container, validate the real verifier, then—only if that passes—resume the smallest real Endless rollout/runtime integration checks.

---

# 1. Hard shared-server safety rules

These override convenience.

All mutable work MUST stay under the user's own `YWJ` directory tree, currently resolved as:

```text
/mnt/data/ywj
```

Do not:

- use `sudo`;
- install system packages;
- edit `/etc/subuid`, `/etc/subgid`, `/etc/docker`, sysctl, AppArmor, system CUDA, system Ray, or system Python;
- alter Docker daemon configuration;
- use `docker system prune`, global `ray stop`, `pkill`, `killall`, or broad cleanup commands;
- stop or modify another user's process;
- write into another user's directory;
- modify the existing shared/system runtime merely to make this task pass.

All new cache/tmp/log/image/environment/data paths must be under `YWJ`.

Before stopping any process, positively verify that it was started by this exact task and is owned by the current user.

If any required action would violate this boundary, stop and report.

---

# 2. Current known-good state

Reuse rather than recreate where safe:

- user-space Apptainer 1.5.3 already extracted under `YWJ`;
- root-mapped execution with `--ignore-subuid --fakeroot` PASS;
- minimal root-mapped local definition build PASS;
- Python 3.12 + Ray 2.44 userspace environment PASS;
- three real Endless task artifacts already staged under `YWJ`;
- no GPU is required until the container/verifier gate passes.

Do not modify the previous evidence directories destructively. Create a new task-specific working root under `YWJ`, e.g.:

```text
/mnt/data/ywj/rlsd_terminal_baseimage_retry
```

with project-local:

```text
images/
archives/
cache/
tmp/
logs/
tasks/
envs/
ray/
```

---

# 3. Gate A — establish canonical Ubuntu 22.04 base-image provenance

The pinned Endless task expects:

```text
Bootstrap: localimage
From: ./ubuntu_22.04.sif
```

The pinned Endless repository itself provides `scripts/get_ubuntu_sif.sh`, which obtains this from:

```text
docker://ubuntu:22.04
```

The source of truth for this task is therefore the Canonical-maintained Docker Official Image `ubuntu:22.04`, platform `linux/amd64`.

Do not substitute a random Ubuntu image merely because it is reachable.

For whatever acquisition path succeeds, record:

- source reference;
- platform/architecture;
- repository digest if available;
- acquisition tool and command;
- raw archive SHA256 if an archive is used;
- resulting SIF SHA256;
- `/etc/os-release` from the resulting SIF;
- `uname -m` / architecture evidence.

---

# 4. Gate B — one bounded server-side alternate-registry/cache attempt

Docker Hub timed out from the server. You may make **one bounded, project-local attempt** against a Docker Hub cache / alternate OCI endpoint that serves the same official Ubuntu image.

A reasonable candidate is the Google Artifact Registry Docker Hub cache namespace if directly reachable, e.g. conceptually:

```text
docker://mirror.gcr.io/library/ubuntu:22.04
```

Do not modify the Docker daemon or `/etc/docker` to configure mirrors.

Use Apptainer directly and keep all cache/tmp below `YWJ`.

Example shape only; adapt exact paths:

```bash
export APPTAINER_CACHEDIR=<YWJ>/cache/apptainer
export APPTAINER_TMPDIR=<YWJ>/tmp/apptainer
apptainer build --ignore-subuid --fakeroot \
  <YWJ>/images/ubuntu_22.04.sif \
  docker://mirror.gcr.io/library/ubuntu:22.04
```

Bound the attempt. If it times out, is unavailable, or cannot be confidently tied to the Docker Official Image, stop this gate and move to the offline archive path. Do not try a long list of unofficial mirrors.

If this gate succeeds, validate the SIF before proceeding.

---

# 5. Gate C — offline canonical Docker archive fallback

If Gate B does not produce a verified base SIF, use an external/local machine with working Docker Hub access.

The earlier Endless task download already demonstrated that external download + controlled copy into `YWJ` is acceptable.

## 5.1 Preferred external acquisition

If Docker is available on the external machine, use the exact canonical image and explicit architecture:

```bash
docker pull --platform linux/amd64 ubuntu:22.04
```

Record repository digest if available, for example via `docker image inspect` / RepoDigests.

Then export:

```bash
docker save ubuntu:22.04 -o ubuntu_22.04_linux_amd64.tar
```

Compute SHA256 on the external side.

Do not commit this archive to Git.

If Docker is not available externally, use another reputable OCI-image tool only if it can preserve a verifiable canonical Docker Hub image digest and produce a standard Docker/OCI archive. Do not install privileged/system-wide tooling solely for this task.

## 5.2 Transfer

Copy the archive into the server's `YWJ` task tree only.

Compute SHA256 again on the server and require an exact match with the source-side SHA256.

If hash verification fails, stop.

## 5.3 Build SIF from local archive

Use Apptainer's local archive support rather than any registry call.

For a Docker archive:

```bash
apptainer build --ignore-subuid --fakeroot \
  <YWJ>/images/ubuntu_22.04.sif \
  docker-archive:<absolute-path-to-archive>
```

If the external tool produced a standards-compliant OCI archive instead, use the corresponding Apptainer local archive input only after verifying it is supported by the installed Apptainer version.

The server must not need Docker daemon access for this conversion.

---

# 6. Gate D — validate base SIF identity and execution

Before using the base image for a real task, run a root-mapped read-only sanity check.

At minimum capture:

```text
/etc/os-release
uname -m
id
python/bash availability as relevant
```

Expected essentials:

- Ubuntu 22.04 family;
- `x86_64` / amd64 host architecture;
- container executes under the already proven root-mapped userspace workflow.

Record base archive and SIF SHA256 in the report.

Do not commit the SIF/archive.

---

# 7. Gate E — build one real Endless task SIF

Use the previously staged real task:

```text
task_000000_02c76919
```

first, unless there is a documented reason another of the three is materially simpler.

Create a task-specific copied staging directory under the new `YWJ` root. Do not edit the immutable downloaded source artifact in place.

The original definition expects:

```text
From: ./ubuntu_22.04.sif
```

Preferred ways to satisfy this without semantic change:

1. make the verified base SIF available at that relative path inside the staging build directory (copy or safe user-owned symlink); or
2. make a copied definition where only the filesystem path in `From:` changes to an absolute `YWJ` base-SIF path.

If using a copied definition, diff it against the official definition and prove that only the base-image filesystem path changed.

Run the real build with project-local Apptainer cache/tmp and the already proven root-mapped flags.

Capture the full build log.

Do not silently rewrite apt sources, package versions, verifier scripts, task setup, or solution files.

If `%post` fails only because Ubuntu package mirrors are unreachable, stop and report that exact network blocker. Do not change task semantics to make it pass.

---

# 8. Gate F — real initial/final verifier validation

Only after a real task SIF builds successfully.

Use the pinned Endless runtime / verifier path and the task's original tests.

Validate:

1. container starts with the project-local SIF;
2. initial-state verifier/test behaves as expected;
3. run the provided official/reference `solution/solve.sh` or faithfully execute its operations;
4. final-state verifier reports success;
5. recreate/reset the environment and demonstrate the unmodified state does not falsely pass final verification when appropriate.

Do not modify verifier tests.

Record:

- task ID;
- SIF SHA256;
- initial test result;
- solution execution result;
- final test result;
- failure-control result.

If the pinned `InteractiveContainerEnvironment` tries to rebuild because of path assumptions, stage the already-built SIF where the environment expects `container.sif` so `initialize()` takes the existing-image path. Do not use its historical hard-coded `/data/v-kangandhi/...` rewrite as a reason to write outside `YWJ`.

---

# 9. Gate G — validate the other two real task containers if inexpensive

If Gate F passes cleanly, repeat container build + verifier validation for the two remaining staged tasks.

This is useful but subordinate to proving one full real path.

Stop after one task if the remaining builds introduce a new systematic blocker; document it instead of spending unbounded time.

---

# 10. Gate H — prepare a GPU-capable pinned SkyRL runtime only after container PASS

The existing userspace Ray 2.44 environment was intentionally CPU-oriented. Do not mutate it into an uncontrolled GPU environment.

Create a separate environment under `YWJ` for GPU integration.

Use the pinned SkyRL commit's declared versions as the starting contract:

```text
Python == 3.12.*
Ray == 2.44.0
vLLM == 0.9.2
Torch == 2.7.0 (CUDA path)
```

Use the pinned `skyrl-train/pyproject.toml` / `vllm` extra rather than inventing package versions.

Keep all environment files/caches under `YWJ`.

Do not alter the server's provided Python/Ray/vLLM environment.

Required checks before running Ray:

- `python --version` is 3.12.x;
- `ray.__version__ == 2.44.0`;
- CUDA-enabled Torch sees the intended GPU(s);
- vLLM imports;
- patched `skyrl_train` imports;
- project Terminal-RLSD modules import;
- existing six project unit tests still pass.

If dependency resolution fails, report the exact conflict. Do not patch package internals ad hoc.

---

# 11. Gate I — isolated Ray process policy

If/when Ray is started:

- use a project-specific Ray temp directory under `YWJ`;
- choose/check a project-owned free port rather than assuming the default is unused;
- record the exact Ray head PID/session and command;
- do not attach to another user's Ray cluster;
- do not run global `ray stop`;
- clean up only the exact Ray processes started by this task after positive PID/session verification.

For GPU smoke, start with GPU 0 only unless the pinned topology requires more.

---

# 12. Gate J — smallest real Endless rollout

Only if the container/verifier path and GPU runtime both pass.

Use one real task and the existing small local model already validated on the server when compatible, rather than downloading a larger model just for integration.

Exercise:

```text
real task
→ model action
→ real Apptainer command
→ environment observation
→ another model action
→ final verifier
→ binary reward
```

Verify again at runtime:

- multi-turn observation enters context;
- observation/template tokens have `loss_mask=0`;
- action tokens have `loss_mask=1`;
- reward remains the original binary verifier reward;
- Terminal-RLSD does not alter the environment/verifier path.

One or two rollouts are enough for this gate.

---

# 13. Gate K — runtime GRPO + one optimizer-step smoke

Only after Gate J passes.

Use explicit:

```text
advantage_estimator=grpo
```

Verify the actual runtime branch, not only config text.

A homogeneous all-zero/all-one reward group is acceptable for **integration** verification as long as it is clearly reported as having no useful learning signal. Do not spend unbounded time hunting for a mixed group.

Then run the smallest one-step Terminal-RLSD training smoke:

- real sampled response;
- real `loss_mask`;
- real same-module privileged teacher forward;
- real GRPO tensor path;
- existing PPO/GRPO policy loss;
- one backward + optimizer step;
- no continuation into multi-step training.

Success requirements:

- no OOM;
- no NaN/Inf;
- teacher remains no-grad;
- observation positions remain excluded;
- Terminal-RLSD diagnostics appear;
- baseline mode remains independently runnable.

---

# 14. Hard stop conditions

Stop instead of improvising if:

- canonical Ubuntu base-image provenance cannot be established;
- transferred archive hashes do not match;
- task build requires system/global modification;
- `%post` network access fails and would require changing task/package semantics;
- verifier fails after the official reference solution;
- the GPU pinned environment cannot be resolved cleanly;
- Ray would require touching another user's processes/session;
- teacher/student token alignment regresses;
- observation tokens enter effective policy loss;
- runtime resolves to GAE instead of GRPO;
- NaN/Inf/OOM persists after reasonable smoke-scale reduction.

Do not switch to Docker execution, current SkyRL main, dense reward, or a different algorithm without a new Supervisor decision.

---

# 15. Deliverables

Create:

```text
docs/13_BASE_IMAGE_AND_REAL_CONTAINER_REPORT.md
```

The report must include:

1. safety boundary / working root;
2. base-image acquisition path;
3. canonical source/digest/hash evidence;
4. base SIF hash and identity checks;
5. real task build result;
6. initial/final verifier evidence;
7. other task build/verifier results if attempted;
8. GPU pinned environment result if reached;
9. real rollout result if reached;
10. runtime GRPO result if reached;
11. one optimizer-step result if reached;
12. exact remaining blocker if stopped;
13. system/global modifications (`NONE` expected);
14. confirmation that no other user/process was affected.

Commit only small reproducibility artifacts, scripts, checksums, and docs.

Never commit:

- Docker/OCI archives;
- SIF files;
- model weights;
- virtual environments;
- caches;
- Ray temp trees;
- credentials;
- huge raw logs.

Suggested commit message:

```text
test: stage Endless base image and validate real container path
```

---

# 16. Completion reply

Reply only with:

```text
Base-image / real-container validation complete.

Commit: <sha>
Canonical Ubuntu base image: PASS / FAIL
Base SIF build: PASS / FAIL
Real Endless task build: PASS / FAIL
Real verifier: PASS / FAIL / NOT_RUN
Other task builds: ...
GPU pinned runtime: PASS / FAIL / NOT_RUN
Real Endless rollout: PASS / FAIL / NOT_RUN
Runtime GRPO: PASS / FAIL / NOT_RUN
One optimizer step: PASS / FAIL / NOT_RUN
GPU allocation used: ...
System/global modifications: NONE / <explain>
Other users/processes affected: NONE / <explain>
Main remaining blocker: ...
Report: docs/13_BASE_IMAGE_AND_REAL_CONTAINER_REPORT.md
```

Do not paste the full report into chat.