# Final User-Space Fakeroot Retry Report

Date: 2026-09-14

Repository commit at start: `327c55c3fe869ea6866080d6d877da8c652b1b76`

Host: `lh4090-node031`

## Safety and execution boundary

This run followed:

- `codex/07_FINAL_USERSPACE_FAKEROOT_HELPER_RETRY.md`
- `codex/EXECUTION_ENVIRONMENT_POLICY.md`
- `codex/SHARED_LAB_SERVER_SAFETY.md`

Resolved `YWJ_ROOT`:

```text
/mnt/data/ywj
```

All mutable server-side files for this attempt were placed below:

```text
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry
```

No `sudo` was used. No files under `/etc`, `/usr`, or `/opt` were modified;
no system package was installed; no setuid, subuid/subgid, Docker, service, or
shared configuration was changed. No non-project process was killed or
modified. No GPU was allocated. No lingering Apptainer instance or project
process remained after validation.

## Gate A — official relocatable toolchain

The official installer was saved and executed without piping an unrecorded
script directly to a shell:

```text
Source URL: https://raw.githubusercontent.com/apptainer/apptainer/main/tools/install-unprivileged.sh
Installer SHA256: a097956eafa6ab3dd843ee429d0b774ed029753bfadf013b8046556228fac6f2
Install root: /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3
Apptainer: 1.5.3-3.el8
```

The installer-provided helper is named `fakeroot-sysv`:

```text
command -v fakeroot:       empty
command -v fakeroot-sysv:  /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64/utils/bin/fakeroot-sysv
fakeroot-sysv --version:   fakeroot version 1.33
```

The generic `fakeroot` name is not exposed by this official bundle, but the
Apptainer-compatible `fakeroot-sysv` helper is present and executable. Gate A
is therefore PASS based on the actual helper discovered and used by
Apptainer, with the naming detail recorded above.

The installer prerequisite `rpm2cpio` was supplied only by downloading and
extracting Ubuntu packages below the retry root. No package was installed into
the server environment.

## Gate B — helper active in Apptainer

The debug log explicitly records the intended combined mode:

```text
User not listed in /etc/subuid, trying root-mapped namespace
Found "fakeroot-sysv" at "/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64/utils/bin/fakeroot-sysv"
Using fakeroot command combined with root-mapped namespace
```

For builds, Apptainer additionally reported:

```text
The %post section will be run under the fakeroot command
```

The base SIF identity check succeeded under this mode with Ubuntu 22.04.5,
`x86_64`, and root-mapped container identity. Gate B is PASS.

Evidence:

```text
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/logs/fakeroot_active_debug.log
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/logs/toolchain_identity.log
```

## Gate C — Ubuntu apt canary

The canary used the verified Ubuntu 22.04 base SIF and ran `apt-get update`,
installed `ca-certificates`, and executed a `%test` check for `/usr/bin/openssl`.
It completed without the prior UID/GID transition failure:

```text
Build complete: /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/images/apt_canary.sif
apt_canary_rc=0
```

Gate C is PASS. Canary SIF SHA256:

```text
00925de769d6faf4d9efe1773b55cb2cf076d93b81728a243ad75a6c366c832f
```

Evidence:

```text
Canary definition: codex/07_ubuntu_apt_canary.def
Build log: /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/logs/apt_canary_build.log
```

## Gate D — one real Endless task build

The unmodified source task was staged without changing its official definition:

```text
Source: /mnt/data/ywj/rlsd_terminal_server_unblock/data/endless_smoke/task_000000_02c76919
Staged: /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/tasks/task_000000_02c76919
container.def SHA256: 21b7c3194d2d0ef349ae394039d486c04ad52bfc0aa2ff9834b6344546667de7
```

The verified base SIF was supplied through the staged `ubuntu_22.04.sif`
symlink. The build used the isolated Apptainer/fakeroot toolchain, project-local
cache/temp paths, and `--ignore-subuid --fakeroot`. It completed in 36 seconds:

```text
build_start=2026-09-14T08:32:29Z
build_end=2026-09-14T08:33:05Z
real_task_build_rc=0
```

Resulting task SIF:

```text
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/images/task_000000_02c76919.sif
SHA256: 3f3b02b6f6a76e2bac92db25df4ac9d1b1577e51bc08cf34e71f76fca8e4e75d
```

The log shows the official `%post` completed `apt-get update`, installed
Python, pip, pytest, and assembled the final SIF. Gate D is PASS.

Evidence:

```text
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/logs/task_000000_02c76919_fakeroot_build.log
```

## Gate E — real task verifier

The task's initial pytest verifier ran in a fresh writable-tmpfs execution and
passed all three absence checks:

```text
3 passed
initial_verifier_rc=0
```

The task did not provide a separate final verifier or solve script. The exact
three actions stated in `task.json` were executed by the small reproducible
script `codex/07_endless_task_solution.sh`; a byte-for-byte `cmp` check then
reported:

```text
final_artifact_verifier=PASS
final_verifier_rc=0
```

The clean-reset initial verifier was run again in a new container execution
after the solution step and again passed `3 tests`, confirming that the
writable-tmpfs solution state did not persist outside that execution.

One earlier wrapper invocation failed due to shell quoting in the wrapper
itself; it did not create persistent task artifacts, did not rebuild the task,
and was replaced by the checked-in script above. The corrected Gate E run is
the result reported here. Gate E is PASS.

Evidence:

```text
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/logs/task_000000_02c76919_initial_verifier.log
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/logs/task_000000_02c76919_final_verifier_writable_tmpfs.log
/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/logs/task_000000_02c76919_reset_verifier_after_solution.log
```

## Deferred research stages

This task explicitly stops after container/verifier validation. The following
were not run:

```text
GPU-pinned SkyRL runtime: NOT_RUN
Real Endless rollout: NOT_RUN
Runtime GRPO: NOT_RUN
One optimizer step: NOT_RUN
```

No GPU was used; GPU allocation was `none`.

## Final classification and next step

Gates A–E are PASS. The user-space container/verifier blocker is closed for
this task, so the final classification is `USERSPACE_UNBLOCKED`.

The next permitted workflow is:

```text
real Endless rollout -> runtime GRPO -> one optimizer step
```

Those stages remain server-only and must retain the YWJ-only path boundary.
