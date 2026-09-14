# Codex Task 05 — Root-mapped Apptainer Retry

## 0. Purpose

Resolve the final Endless runtime blocker without modifying the shared laboratory server globally.

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/09_USERSPACE_SERVER_UNBLOCK_REPORT.md`
4. `docs/10_SUPERVISOR_APPTAINER_BLOCKER_REVIEW.md`

Start from the latest `main`.

This is a **single bounded compatibility experiment**. Do not start formal RL training.

---

## 1. Hard safety boundary

All writes must remain below the user's YWJ tree, currently resolved as:

```text
/mnt/data/ywj
```

Use an isolated work root such as:

```text
/mnt/data/ywj/rlsd_terminal_rootmapped_retry
```

Forbidden:

- `sudo`;
- modifying `/etc/subuid` or `/etc/subgid`;
- adding/changing setuid bits;
- installing system `uidmap` / `fakeroot` / Apptainer packages;
- changing sysctl, AppArmor, systemd, CUDA, Docker daemon, Ray globally;
- killing processes not positively identified as created by this task;
- using `docker system prune`, global Ray cleanup, or shared `/tmp` cleanup;
- writing into another user's directory.

If any required step needs administrator/system changes, STOP and report it.

---

## 2. Known state

Already verified on the server:

- unprivileged user namespaces enabled;
- `unshare -Ur true` succeeds;
- user-space Apptainer 1.5.3 binary runs;
- local sandbox `exec`, `instance start/list/exec/shell/stop` pass;
- full fakeroot build fails because configured subuid/subgid mode requires missing `newuidmap/newgidmap`;
- Python 3.12 + exact Ray 2.44 environment passes;
- three real Endless tasks are available under the YWJ tree.

Do not redo unrelated setup unless required for reproducibility.

---

## 3. Gate A — verify root-mapped fallback support

Using the existing user-space Apptainer 1.5.3, verify whether the binary accepts the hidden/test option:

```text
--ignore-subuid
```

Do not assume it from documentation alone.

Run a harmless command that proves the option is parsed and that the resulting fakeroot mode no longer tries `newuidmap/newgidmap`.

Capture the INFO/WARNING lines that identify which fakeroot mode is active.

### PASS condition

- `--ignore-subuid` is accepted;
- Apptainer uses a root-mapped user namespace rather than the subuid mapping path;
- no `newuidmap/newgidmap` error appears.

If the option is unavailable or still requires the helpers, STOP and write the blocker report described below.

---

## 4. Gate B — minimal local build in root-mapped mode

Before touching a real Endless task, perform a minimal local build using only already downloaded/local artifacts so registry timeout is not confused with fakeroot failure.

Prefer reusing the validated local Alpine minirootfs/sandbox from the previous run.

Test both of these modes only when needed:

1. root-mapped namespace with `--ignore-subuid`;
2. root-mapped namespace + a user-space `fakeroot` command.

Do not modify system PATH permanently; use a task-local PATH prefix.

### User-space fakeroot installation

First check whether `fakeroot` is already available.

If not, you may use Apptainer's official `tools/install-unprivileged.sh` approach to install a relocatable unprivileged toolchain **only under the task YWJ directory**, but:

- inspect the script/source before running;
- confirm all destination paths are under YWJ;
- do not invoke a system package manager with elevated privileges;
- do not write to `/usr`, `/etc`, `/opt`, or system library paths;
- record exact downloaded versions/hashes where practical.

If the official install script cannot operate fully in user space on this host, STOP that path; do not improvise privileged installation.

### PASS condition

A local definition-file build completes and the resulting sandbox/SIF can be executed.

A plain pre-existing sandbox exec does **not** count as this gate; the definition build must actually run.

---

## 5. Gate C — build one real Endless task

Select the simplest of the three already downloaded tasks, preferably:

```text
task_000000_02c76919
```

Its definition includes real `%post` operations such as apt and pip installation, making it a meaningful test.

Do not alter the task semantics or verifier.

If the task's `container.def` references a relative base image such as:

```text
./ubuntu_22.04.sif
```

resolve/stage the required base image only inside the YWJ work root. Do not use the upstream hard-coded `/data/v-kangandhi/...` path.

Run a root-mapped build using the smallest necessary flags, including `--ignore-subuid` where required.

Record full stderr/stdout to task-local logs.

### Diagnose failures by category

Distinguish at least:

- user namespace / UID mapping failure;
- package-manager permission failure;
- network/registry failure;
- missing local base image;
- filesystem/overlay failure;
- task definition error.

Do not label all failures as "Apptainer failed".

### PASS condition

The real task's image builds successfully from its definition without administrator changes.

---

## 6. Gate D — real container and verifier

Only if Gate C passes:

For the same task:

1. start the image using the pinned Endless execution style;
2. run initial-state tests;
3. execute the known `solution/solve.sh` or equivalent verified actions;
4. run final-state tests;
5. confirm successful verifier result;
6. recreate/reset the environment and confirm the task starts cleanly.

Prefer using the actual `InteractiveContainerEnvironment` path once the underlying image/runtime is proven.

Do not modify verifier tests to make them pass.

---

## 7. Gate E — validate the other two task builds

If the first real task passes, test the other two downloaded smoke tasks sufficiently to show the root-mapped build path is not task-specific.

At minimum record:

- build PASS/FAIL;
- instance start PASS/FAIL;
- verifier/reference-solution result when feasible.

One fully validated real task is enough to resume the integration smoke; three successful builds are preferred before formal PoC training.

---

## 8. Resume previous server validation only after runtime PASS

If Gate D passes, resume the previously blocked stages from `codex/03_8X4090_SERVER_VALIDATION.md` rather than redesigning anything:

```text
real Endless multi-turn rollout
-> runtime GRPO branch
-> same-batch baseline vs RLSD
-> one optimizer step
```

Use the already-created isolated Python 3.12 + Ray 2.44 environment.

Do not start multi-step/formal training.

The shared-server safety policy remains in force.

---

## 9. Hard stop / administrator escalation

If the real Endless definition cannot build in root-mapped mode, STOP.

Do not try additional privilege workarounds, Docker-daemon substitutions, setuid copies, or system changes.

Create:

```text
docs/11_APPTAINER_ROOTMAPPED_RETRY_REPORT.md
```

and state that an administrator-supported prerequisite is required.

The smallest clean admin choices are:

- provide `newuidmap` and `newgidmap` / distro `uidmap` package while retaining the user's authorized subuid/subgid mapping; or
- provide a supported system Apptainer/Singularity runtime.

Alternative without changing this server:

- build immutable task `.sif` images on another trusted Linux machine with a supported Apptainer build environment;
- record SHA256 hashes;
- copy the SIFs into the user's YWJ directory;
- use this server only for execution.

Do not make this choice automatically; report it for supervisor/user decision.

---

## 10. Deliverable

Create/update:

```text
docs/11_APPTAINER_ROOTMAPPED_RETRY_REPORT.md
```

Include:

1. exact Apptainer binary/version;
2. YWJ-only paths used;
3. `--ignore-subuid` support result;
4. active fakeroot mode evidence;
5. whether user-space `fakeroot` was needed and how it was installed;
6. minimal definition build result;
7. real task build result;
8. real initial/final verifier result;
9. other two task results if reached;
10. whether real rollout/GRPO/one-step was resumed;
11. system/global modifications: must remain NONE;
12. other-user impact: must remain NONE;
13. exact remaining blocker if any.

Commit only small project-owned scripts/docs/configs. Do not commit SIFs, caches, environments, model files, or large logs.

Suggested commit message:

```text
test: retry Endless runtime with root-mapped Apptainer
```

---

## 11. Completion reply

Reply only with:

```text
Root-mapped Apptainer retry complete.

Commit: <sha>
Gate A --ignore-subuid: PASS / FAIL
Gate B minimal build: PASS / FAIL
Gate C real Endless build: PASS / FAIL
Gate D real verifier: PASS / FAIL / NOT_RUN
Other task builds: ...
Real Endless rollout: PASS / FAIL / NOT_RUN
Runtime GRPO: PASS / FAIL / NOT_RUN
One optimizer step: PASS / FAIL / NOT_RUN
System/global modifications: NONE
Other users/processes affected: NONE
Main remaining blocker: ...
Report: docs/11_APPTAINER_ROOTMAPPED_RETRY_REPORT.md
```

Do not paste the full report into chat.