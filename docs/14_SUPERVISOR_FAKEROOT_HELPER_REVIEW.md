# Supervisor Review — Final User-Space Fakeroot Helper Attempt

Date: 2026-09-14

## Conclusion

The current blocker is no longer image provenance, base SIF conversion, Ray, tokenizer alignment, or the Terminal-RLSD implementation itself.

The real Endless build reaches the official `%post` section and then fails because the current Apptainer execution mode is only a **root-mapped user namespace** with one host UID/GID mapped. Ubuntu `apt` attempts to drop privileges to `_apt` and perform `setgroups`, `setegid`, and `seteuid`, which the single-ID mapping cannot satisfy.

The decisive log evidence is:

```text
fakeroot command not found, using only root-mapped namespace
```

followed by the real task failure:

```text
E: setgroups 65534 failed - setgroups (1: Operation not permitted)
E: setegid 65534 failed - setegid (22: Invalid argument)
E: seteuid 100 failed - seteuid (22: Invalid argument)
```

## Why one final user-space attempt is justified

Apptainer's official fakeroot documentation describes four modes. When `/etc/subuid` / `/etc/subgid` mappings are unavailable, Apptainer can combine a root-mapped user namespace with the host `fakeroot` command. The documentation explicitly states that this combination allows most package installations to work.

The official installation documentation also recommends the relocatable `install-unprivileged.sh` path because it bundles dependencies and provides a fakeroot helper built for broad libc compatibility.

Therefore the project has **not yet tested the strongest purely user-space fakeroot mode available without administrator changes**.

## Decision

Allow exactly one final bounded attempt:

1. install an official relocatable unprivileged Apptainer/fakeroot bundle entirely under the user's `YWJ` directory;
2. verify that Apptainer explicitly reports use of the `fakeroot` command, not only the root-mapped namespace;
3. run an Ubuntu package-manager canary inside the same fakeroot mode;
4. if the canary passes, retry exactly one real Endless task build;
5. if the real task build passes, continue to initial/final verifier only;
6. if the canary or real task build still fails, stop all user-space privilege/runtime workarounds.

## Hard stop after this attempt

If the official fakeroot-helper mode cannot build the real Endless task, the blocker is classified as infrastructure-level.

The only acceptable next routes would then be:

- administrator-provided `newuidmap/newgidmap` + valid `/etc/subuid`/`/etc/subgid` mappings (or a centrally supported Apptainer fakeroot setup); or
- externally prebuilt, immutable, provenance-recorded task SIF images generated from the unmodified official Endless definitions in a trusted Linux environment.

Do **not** rewrite the official task definitions to disable apt's privilege drop, patch `_apt`, alter package-manager sandbox behavior, use privileged Docker, modify system files, or introduce other ad-hoc privilege emulation. Those would weaken reproducibility and change the environment-building semantics we intend to validate.

## Research status

This infrastructure issue does not invalidate the Terminal-RLSD design. The following have already passed:

- real tokenizer / chat-template teacher-target alignment;
- real same-model teacher forward;
- action-only `loss_mask` behavior;
- real tensor-level baseline vs RLSD advantage transformation;
- pinned Ray 2.44 user-space environment;
- three real Endless task artifact acquisition;
- canonical Ubuntu 22.04 base image provenance and offline SIF construction;
- root-mapped Apptainer execution.

What remains blocked is the construction and execution of the real task image, which gates verifier, real rollout, runtime GRPO, and one optimizer step.
