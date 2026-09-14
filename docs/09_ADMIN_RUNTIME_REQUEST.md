# Minimal admin request for rootless Apptainer

Host: `lh4090-node031`
Account: `ywj`
Project recovery root: `/mnt/data/ywj/rlsd_terminal_server_unblock`

## Observed blocker

The host allows unprivileged user namespaces:

- `user.max_user_namespaces=2062426`
- `kernel.unprivileged_userns_clone=1`
- `unshare -Ur true` succeeds

An official Apptainer 1.5.3 release package was extracted under the project-owned recovery root and `apptainer version` works. A sandbox `exec` and instance lifecycle also work.

The required build path fails because the host does not provide `newuidmap` and `newgidmap`:

```
Fakeroot requested with unprivileged workflow, fallback to newuidmap/newgidmap
FATAL: newuidmap was not found in PATH (...),
required with fakeroot and unprivileged installation when user is in /etc/subuid
```

The same failure occurs when `--fakeroot` is omitted because Apptainer implies fakeroot for an unprivileged definition build.

## Smallest requested action

Please provide an administrator-approved rootless Apptainer prerequisite for account `ywj` by either:

1. exposing the correctly installed `newuidmap` and `newgidmap` helpers, with the existing authorized subordinate UID/GID mapping for `ywj`; or
2. providing a supported rootless, non-setuid Apptainer installation/runtime that can be invoked from the project directory.

No sysctl, AppArmor, system-wide cache, Docker daemon, or broad permission change is requested. The user task explicitly forbids sudo/global changes from the experiment account. After the prerequisite is available, validation can continue using only `/mnt/data/ywj/rlsd_terminal_server_unblock`.
