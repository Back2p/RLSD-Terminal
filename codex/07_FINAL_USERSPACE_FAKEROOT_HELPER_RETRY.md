# Codex Task 07 — Final User-Space Fakeroot Helper Retry

## 0. Role and scope

This is the **last permitted pure user-space attempt** to build a real Endless task on the shared lab server without administrator changes.

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/13_BASE_IMAGE_AND_REAL_CONTAINER_REPORT.md`
4. `docs/14_SUPERVISOR_FAKEROOT_HELPER_REVIEW.md`

Starting point:

- project commit containing the prior report: `28a0432d5f35f8835d8b5f57bbc679adc8b3c0a8`
- current repository main after supervisor review
- user root: `/mnt/data/ywj`

This task is not allowed to modify the system or other users' resources.

---

# 1. Hard safety boundary

All new mutable files must remain under a dedicated subdirectory of:

```text
/mnt/data/ywj
```

For example:

```text
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry
```

Do not:

- use `sudo`;
- install system packages;
- edit `/etc/subuid`, `/etc/subgid`, `/etc/passwd`, `/etc/group`, sysctl, AppArmor, system services, or Docker daemon config;
- add setuid bits;
- modify system Apptainer/Singularity;
- kill or restart processes not positively identified as project-owned;
- run global `ray stop --force`, `pkill`, `killall`, `docker system prune`, or global cache cleanup;
- rewrite official Endless task semantics to bypass package-manager privilege behavior;
- disable apt sandboxing / `_apt` privilege drop as a workaround;
- use privileged Docker.

If any required step needs administrator privileges, stop and report it.

---

# 2. Goal

The previous run proved:

```text
root-mapped Apptainer namespace: PASS
minimal build: PASS
canonical Ubuntu base SIF: PASS
real Endless %post entry: reached
```

but logs also showed:

```text
fakeroot command not found, using only root-mapped namespace
```

and Ubuntu apt failed on UID/GID transitions.

This task tests the official stronger unprivileged mode:

```text
root-mapped user namespace + fakeroot command
```

The task succeeds only if a real unmodified Endless task image can be built and its verifier can be executed.

---

# 3. Gate A — install official relocatable unprivileged toolchain under YWJ

Use the official Apptainer `install-unprivileged.sh` mechanism or an equivalently official relocatable bundle path.

Requirements:

- install only below the new YWJ retry root;
- record exact Apptainer version/revision/source URL;
- record hashes for downloaded scripts/assets where feasible;
- do not replace or modify system binaries;
- do not alter the previous project-owned Apptainer extraction in place; keep this attempt isolated;
- prefer a version compatible with the already validated Apptainer 1.5.x behavior. If the installer necessarily chooses another official current version, record it explicitly and do not claim exact-version equivalence.

The key required capability is a working user-space `fakeroot` command compatible with Ubuntu 22.04 containers.

After install, record:

```bash
<install-root>/bin/apptainer version
command -v fakeroot
fakeroot --version || true
```

If the official installer cannot complete without system changes, STOP.

---

# 4. Gate B — prove Apptainer is actually using the fakeroot command

Use the verified canonical Ubuntu 22.04 base SIF from the previous run or copy it into the isolated retry root without modifying the source.

Run a minimal `--fakeroot` / root-mapped check with the new toolchain and capture verbose logs.

The gate passes only if logs demonstrate that Apptainer is using the external `fakeroot` command in addition to the root-mapped user namespace.

Do not accept a log that still says only:

```text
fakeroot command not found
```

Record inside-container identity and relevant mapping evidence.

If the helper has a GLIBC compatibility failure inside Ubuntu 22.04, stop and report it unless the official relocatable bundle itself provides a documented compatible helper path.

---

# 5. Gate C — Ubuntu apt canary

Before touching a real Endless task, validate the exact failure class with a tiny immutable test definition based on the verified Ubuntu 22.04 SIF.

The canary should execute a minimal `%post` such as:

```bash
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y <small harmless package>
```

Choose a very small package already available from normal Ubuntu repositories, and clean apt metadata if useful for image size. Do not change apt's `_apt` sandbox configuration.

Build with the exact fakeroot mode intended for Endless.

PASS requires:

- no `setgroups/setegid/seteuid` fatal error;
- apt update completes;
- package install completes;
- resulting image/sandbox executes successfully.

If Gate C fails with the same UID/GID transition error or another fakeroot limitation, STOP. Do not try package-manager semantic hacks.

---

# 6. Gate D — retry exactly one real Endless task build

Only if Gate C passes, retry:

```text
task_000000_02c76919
```

Use:

- the unmodified official task artifacts previously validated;
- the already provenance-verified Ubuntu 22.04 base SIF;
- the new official user-space Apptainer/fakeroot toolchain;
- project-local cache/temp paths.

Do not edit the official `%post` logic.

PASS requires full task image construction.

Record:

- exact command;
- build duration;
- SIF path;
- SIF SHA256;
- meaningful build logs;
- confirmation that apt/package steps completed.

If the build fails, stop immediately. This is the final user-space attempt.

---

# 7. Gate E — real verifier only

Only if the real task image builds:

1. start the actual Apptainer task environment using the pinned Endless execution semantics as closely as possible;
2. run the initial verifier/test;
3. execute the official known solution / solve script or verified solution actions;
4. run the final verifier/test;
5. confirm success;
6. recreate/reset the environment and, when practical, confirm the untouched/incorrect state does not falsely pass.

Do not start GPU RL yet in this task.

If the runtime itself requires a flag adjustment only to locate the project-owned Apptainer/fakeroot binary, use a project-owned wrapper/PATH and document it. Do not patch environment semantics.

---

# 8. If Gates A–E all pass

Do not start formal training.

Prepare a short handoff showing that the container/verifier blocker is closed and that the next task can resume:

```text
real Endless rollout
→ runtime GRPO
→ one optimizer step
```

The already validated Ray 2.44 user-space environment and prior Terminal-RLSD implementation should remain unchanged unless a later task explicitly requires integration work.

---

# 9. If any gate fails

Stop all further user-space privilege/runtime experiments.

Classify the remaining blocker as **INFRASTRUCTURE_REQUIRED**.

Recommend only one of these routes:

### Route A — administrator-supported proper fakeroot

Request narrowly scoped support for:

- `newuidmap` / `newgidmap`;
- valid `/etc/subuid` and `/etc/subgid` range for the user;
- or an administrator-supported Apptainer installation/fakeroot configuration.

Do not ask for blanket root access.

### Route B — external immutable task SIF build

Build the unmodified official Endless task definitions in a trusted Linux environment that supports proper fakeroot/root container build, then transfer only immutable SIFs to the server with:

- source task digest;
- base-image digest;
- definition-file SHA256;
- SIF SHA256;
- build command/tool version;
- provenance record.

The server may then execute the SIF without rebuilding if execution works in unprivileged mode.

Do not rewrite the task definition simply to make root-mapped apt work.

---

# 10. Deliverable

Create:

```text
docs/15_FINAL_USERSPACE_FAKEROOT_RETRY_REPORT.md
```

Include:

1. safety statement;
2. official unprivileged toolchain source/version;
3. fakeroot helper evidence;
4. Gate B log evidence;
5. apt canary result;
6. real Endless task build result;
7. verifier result if reached;
8. exact remaining blocker;
9. final recommendation: continue to rollout or infrastructure-required.

Commit only small scripts/config/log excerpts needed for reproducibility. Do not commit SIFs, caches, model weights, large task images, credentials, or secrets.

Suggested commit:

```text
test: run final user-space fakeroot helper validation
```

---

# 11. Completion reply

Reply only with:

```text
Final user-space fakeroot retry complete.

Commit: <sha>
Gate A official unprivileged bundle: PASS / FAIL
Gate B fakeroot helper active: PASS / FAIL
Gate C Ubuntu apt canary: PASS / FAIL
Gate D real Endless task build: PASS / FAIL / NOT_RUN
Gate E real verifier: PASS / FAIL / NOT_RUN
System/global modifications: NONE
Other users/processes affected: NONE
Final classification: USERSPACE_UNBLOCKED / INFRASTRUCTURE_REQUIRED
Main remaining blocker: ...
Report: docs/15_FINAL_USERSPACE_FAKEROOT_RETRY_REPORT.md
```
