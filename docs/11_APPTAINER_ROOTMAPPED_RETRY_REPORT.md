# Apptainer root-mapped retry report

Date: 2026-09-14
Host: `lh4090-node031`
Repository HEAD at start: `728db909b3e8ab7fd95bdd2b61188a8aa3e0fc2d`

## Scope and safety

This was one bounded root-mapped Apptainer compatibility experiment following:

- `codex/05_ROOTMAPPED_APPTAINER_RETRY.md`
- `codex/EXECUTION_ENVIRONMENT_POLICY.md`
- `codex/SHARED_LAB_SERVER_SAFETY.md`

Resolved user root:

```
/mnt/data/ywj
```

Retry root:

```
/mnt/data/ywj/rlsd_terminal_rootmapped_retry
```

All new retry logs, temporary build directories, and staged image paths are below the user's YWJ tree. The existing Python/Ray environment, model, Endless task artifacts, and previous project checkout were not modified. No sudo, system package manager, setuid bit, `/etc/subuid`/`/etc/subgid` edit, sysctl/AppArmor change, system install, Docker-daemon change, or global cleanup was performed. No other user's process or file was modified.

No GPU was allocated.

## Apptainer binary

The existing user-space binary from the previous unblock run was reused:

- version: Apptainer 1.5.3
- source: https://github.com/apptainer/apptainer/releases/download/v1.5.3/apptainer_1.5.3_amd64.deb
- package SHA256: `82b0bdddf459087d202383360b8318d526ad6826c748a2f669913cc6aef9ee40`
- executable: `/mnt/data/ywj/rlsd_terminal_server_unblock/tools/apptainer/usr/bin/apptainer`

The new run used project-local cache/tmp settings:

- `/mnt/data/ywj/rlsd_terminal_rootmapped_retry/cache`
- `/mnt/data/ywj/rlsd_terminal_rootmapped_retry/tmp`
- logs under `/mnt/data/ywj/rlsd_terminal_rootmapped_retry/logs`

## Gate A — `--ignore-subuid`

Result: **PASS**

Command execution against the existing local Alpine sandbox accepted `--ignore-subuid --fakeroot`. The captured runtime evidence was:

```
INFO: User not listed in /etc/subuid, trying root-mapped namespace
INFO: fakeroot command not found, using only root-mapped namespace
```

The command completed with return code 0 and reported:

```
uid=0, gid=0
uid_map: 0 1002 1
gid_map: 0 1002 1
```

No `newuidmap` or `newgidmap` error appeared. This demonstrates the root-mapped namespace fallback rather than the configured subordinate-ID helper path.

The exact log is retained under:

```
/mnt/data/ywj/rlsd_terminal_rootmapped_retry/logs/gateA_ignore_subuid.log
```

## Gate B — minimal local definition build

Result: **PASS**

Using only the already downloaded Alpine 3.24.1 rootfs and the existing local definition, the following root-mapped build completed:

```
apptainer build --ignore-subuid --fakeroot --sandbox <project-local-sandbox> <project-local-definition>
```

Build evidence:

```
INFO: User not listed in /etc/subuid, trying root-mapped namespace
INFO: fakeroot command not found
INFO: Installing some packages may fail
INFO: Build complete
```

The resulting project-local sandbox executed successfully under `--ignore-subuid --fakeroot`, including root-map inspection. The build and exec logs are:

- `logs/gateB_minimal_build.log`
- `logs/gateB_minimal_exec.log`

A user-space `fakeroot` command was not installed: it was not needed for the minimal root-mapped build, and no official unprivileged toolchain installation path was attempted.

## Gate C — real Endless task build

Result: **FAIL**

The preferred real task was:

```
task_000000_02c76919
```

Its official `environment/container.def` contains:

```
Bootstrap: localimage
From: ./ubuntu_22.04.sif
```

No `ubuntu_22.04.sif` existed in the bounded YWJ project roots. The required base image was therefore staged only through the permitted root-mapped official-source path:

```
apptainer build --ignore-subuid --fakeroot <YWJ>/images/ubuntu_22.04.sif docker://ubuntu:22.04
```

That attempt reached OCI image fetching, selected root-mapped mode, and failed with a network/registry error:

```
FATAL: While performing build: conveyor failed to get:
pinging container registry registry-1.docker.io:
dial tcp 174.37.154.236:443: i/o timeout
```

This is a **missing local base image plus Docker Hub registry timeout**, not a fakeroot UID-mapping error. The task's `container.def` build could not start without the base image. The full log is:

```
/mnt/data/ywj/rlsd_terminal_rootmapped_retry/logs/base_image_rootmapped_build.log
```

The `pull` subcommand was not used as a workaround because Apptainer 1.5.3 does not accept `--ignore-subuid` on that subcommand; the supported `build --ignore-subuid` path above was the single root-mapped base-image attempt.

Per the hard-stop rule, no alternate base source, privilege workaround, Docker substitution, setuid path, or system change was attempted after this failure.

## Gates D/E and downstream stages

Because Gate C failed:

- real Endless container/verifier: **NOT_RUN**
- initial/final verifier: **NOT_RUN**
- other two task builds: **NOT_RUN**
- real Endless rollout: **NOT_RUN**
- runtime GRPO: **NOT_RUN**
- one optimizer step: **NOT_RUN**
- GPU allocation: **none**

## Remaining blocker

The root-mapped Apptainer path is viable for a local definition build, but the preferred real Endless task still lacks its required `ubuntu_22.04.sif` base image. The only allowed preparation attempt was blocked by the server's Docker Hub registry timeout. Continued execution requires either an administrator-supported Apptainer/base-image path or an immutable, hash-verified base/task SIF built on another trusted Linux environment. No further privilege bypass was attempted.
