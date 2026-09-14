# Supervisor Review — Apptainer Fakeroot Blocker

Date: 2026-09-14

## Decision

The project remains technically viable. The current blocker is infrastructure-specific, not an RLSD algorithm or model-alignment failure.

Already verified:

- isolated Python 3.12 + Ray 2.44 environment: PASS;
- three real Endless task artifacts: PASS;
- real tokenizer teacher/student target alignment: PASS;
- real same-model privileged teacher forward: PASS.

Remaining blocker:

- unprivileged Apptainer build selects the host `/etc/subuid` mapping path;
- the host has no `newuidmap/newgidmap` helpers;
- therefore normal rootless fakeroot build cannot proceed.

## Important Apptainer fact

Apptainer supports multiple fakeroot modes. When `/etc/subuid` / `/etc/subgid` mappings are present it prefers the full rootless mapping mode, which requires either privileged Apptainer setup or the setuid helpers `newuidmap/newgidmap`.

Apptainer also supports a weaker **root-mapped user namespace** fallback. Since Apptainer 1.1.4, hidden/test options include `--ignore-subuid`, which can be used to force this fallback instead of the configured subuid path. A host/user-space `fakeroot` command can be combined with the root-mapped namespace to improve compatibility with package-install operations in `%post`.

This is worth one final controlled user-space attempt because the server already verifies:

- unprivileged user namespaces are enabled;
- `unshare -Ur true` succeeds;
- sandbox exec / instance / shell work with the extracted user-space Apptainer.

## Why this may still fail

The selected Endless task definitions contain real package installation steps, e.g. `apt-get update`, `apt-get install`, `pip install`, and filesystem permission changes. Root-mapped fakeroot is weaker than full subuid/subgid fakeroot.

Therefore a minimal sandbox smoke is not sufficient. A pass requires at least one real Endless `container.def` to build successfully, start as an instance, execute the verifier, and reset cleanly.

## Approved next attempt

Codex may perform one narrowly scoped retry using only files below the user's `YWJ` tree:

1. verify the installed Apptainer 1.5.3 accepts `--ignore-subuid`;
2. test root-mapped user namespace on a tiny local build;
3. if needed, install/use a relocatable user-space `fakeroot` command under `YWJ` only;
4. build one real Endless task with `--ignore-subuid`;
5. if successful, validate instance start, initial/final tests, and known solution;
6. then validate the remaining two smoke tasks.

No `/etc/subuid`, `/etc/subgid`, package-manager, setuid bit, sysctl, AppArmor, Docker daemon, or system Apptainer changes are permitted.

## Stop / escalation condition

If the root-mapped attempt cannot build the real task definition, stop further workaround attempts on the shared server.

At that point the clean supported choices are:

1. administrator installs/provides `newuidmap` and `newgidmap` (normally the `uidmap` package) and confirms the existing subuid/subgid mapping is authorized; or
2. administrator provides a supported Apptainer/Singularity installation; or
3. build the required `.sif` images on another trusted Linux environment with supported fakeroot/root privileges, verify their hashes, then copy the immutable SIF files into the user's `YWJ` tree for execution.

Do not substitute Docker as the training runtime and do not make global Docker-daemon changes merely to bypass this blocker.

## Research status

No formal baseline-vs-Terminal-RLSD training should start until:

`real container/verifier -> real Endless rollout -> runtime GRPO -> one optimizer step`

all pass on the server.