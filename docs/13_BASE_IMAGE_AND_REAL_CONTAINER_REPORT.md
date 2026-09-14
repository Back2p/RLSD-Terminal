# Base Image and Real Container Validation Report

Date: 2026-09-14

Repository starting point: `d32eb1bc2ef2064d61327b02cb1fb0c58ddf751a`

Host: `lh4090-node031`

## Scope and safety boundary

This run followed `codex/06_BASE_IMAGE_STAGING_AND_REAL_CONTAINER.md`,
`codex/EXECUTION_ENVIRONMENT_POLICY.md`, and
`codex/SHARED_LAB_SERVER_SAFETY.md`.

All server-side writes were confined to:

```text
/mnt/data/ywj/rlsd_terminal_baseimage_retry
```

No `sudo` was used. No system configuration, system package, Docker daemon,
setuid configuration, or shared environment was changed. No other user's
files or processes were touched. No GPU was allocated and no formal training
was started.

## Gate results

| Gate | Result | Evidence |
|---|---|---|
| Alternate registry/cache attempt | FAIL (bounded) | `mirror.gcr.io` request timed out; log: `/mnt/data/ywj/rlsd_terminal_baseimage_retry/logs/alternate_registry_build.log` |
| Canonical Ubuntu image provenance and transfer | PASS | Docker Official Image `docker.io/library/ubuntu:22.04`, `linux/amd64`, registry digest and archive hash below |
| Offline base SIF build | PASS | `docker-archive:` conversion completed; SIF hash below |
| Base SIF identity execution | PASS | Ubuntu 22.04.5, `x86_64`, root-mapped execution, exit code 0 |
| Real Endless task build | FAIL | `task_000000_02c76919` reached the official `%post`, then Ubuntu `apt-get update` failed during root-mapped UID/setgroups transitions |

## Canonical Ubuntu base image

The image was obtained externally with the user-space
`go-containerregistry` `crane` v0.22.1 binary. The release checksum was
verified before use:

```text
2231fc8df8806d20d680ff1225db44e095a55dd6ac1ae8eced4faf4b278b78fb
```

The canonical platform-specific registry digest was resolved with:

```text
crane digest --platform linux/amd64 docker.io/library/ubuntu:22.04
sha256:281c5745f657873d78e5531fc5ba8575f46ab7769b94550ac99543f122679986
```

The Docker archive was exported with `--platform linux/amd64 --format legacy`.
Its manifest identified `docker.io/library/ubuntu:22.04`; the image config
identified `os=linux`, `architecture=amd64`, and config digest:

```text
bf7f4568d95723d2148bb19c688526d1404ef3302ef024bc1513ad8f533d46c8
```

Archive transfer evidence:

```text
Archive: ubuntu_22.04_linux_amd64.tar
Size: 80650240 bytes
SHA256: 9d3f1b9ccf1dace4b8cef04242d3d7720c907476736c1223cbd42d677dfbeef1
Server SHA256: 9d3f1b9ccf1dace4b8cef04242d3d7720c907476736c1223cbd42d677dfbeef1
```

The archive is located at:

```text
/mnt/data/ywj/rlsd_terminal_baseimage_retry/archives/ubuntu_22.04_linux_amd64.tar
```

## Base SIF conversion and identity

Apptainer converted the archive using the official local input form:

```text
docker-archive:/mnt/data/ywj/rlsd_terminal_baseimage_retry/archives/ubuntu_22.04_linux_amd64.tar
```

The first conversion exposed two missing dynamic libraries for the packaged
user-space `proot`. The corresponding `.deb` files were downloaded only into
the task root and extracted there; no system installation occurred:

```text
libprotobuf-c1 SHA256 0bd8b807de20e7a0298b43e532493571a2a5e28f617fe253f0dd977d0d772c53
libtalloc2     SHA256 0910059bb0329add8d13b502f5a10d18d5b3c5202fbbbe25ef4f6d58e7edfe6c
```

The retry succeeded. Resulting SIF:

```text
/mnt/data/ywj/rlsd_terminal_baseimage_retry/images/ubuntu_22.04.sif
SHA256: 05ee501ee7f4e17e3d9403ceb0a5ee48a571fc65a70030317f2d49d828d427b1
```

Root-mapped execution returned exit code 0 and reported:

```text
PRETTY_NAME="Ubuntu 22.04.5 LTS"
VERSION_ID="22.04"
x86_64
uid=0(root) gid=0(root) groups=0(root),65534(nogroup)
```

Identity log:

```text
/mnt/data/ywj/rlsd_terminal_baseimage_retry/logs/base_sif_identity_exec.log
```

## Real Endless task build

The source task was copied without modifying the original:

```text
Source:  /mnt/data/ywj/rlsd_terminal_server_unblock/data/endless_smoke/task_000000_02c76919
Staged:  /mnt/data/ywj/rlsd_terminal_baseimage_retry/tasks/task_000000_02c76919
```

The staged `environment/container.def` matched the source SHA256:

```text
21b7c3194d2d0ef349ae394039d486c04ad52bfc0aa2ff9834b6344546667de7
```

Only the staged base-image path was supplied via a symlink to the verified SIF.
The build reached `Verifying bootstrap image`, extracted the local image, and
entered the official `%post`. It then failed at `apt-get update` with:

```text
E: setgroups 65534 failed - setgroups (1: Operation not permitted)
E: setegid 65534 failed - setegid (22: Invalid argument)
E: seteuid 100 failed - seteuid (22: Invalid argument)
E: setgroups 0 failed - setgroups (1: Operation not permitted)
E: Method http has died unexpectedly!
E: Sub-process http returned an error code (112)
```

This is a root-mapped Apptainer limitation in Ubuntu `apt`'s `_apt` privilege
drop and group transition during `%post`; it is not evidence that the
canonical image or archive transfer failed. The full build log is:

```text
/mnt/data/ywj/rlsd_terminal_baseimage_retry/logs/task_000000_02c76919_real_build.log
```

Per the task hard stop, no additional task builds or privilege workarounds were
attempted after this failure.

## Deferred validation

The following were not run because the real task build gate failed:

```text
Initial verifier: NOT_RUN
Final verifier: NOT_RUN
Other Endless task builds: NOT_RUN
GPU-pinned SkyRL runtime: NOT_RUN
Real Endless rollout: NOT_RUN
Runtime GRPO: NOT_RUN
One optimizer step: NOT_RUN
```

## Remaining blocker

The verified canonical base image and offline base SIF path are usable. The
remaining blocker is that root-mapped Apptainer cannot satisfy Ubuntu's
`apt-get` `_apt` UID/GID transitions inside the real Endless `%post`.

Resolving this requires an administrator-supported container runtime/path or an
externally prepared immutable task SIF. This run did not attempt further
privilege bypasses, setuid changes, system changes, or task-definition/source
rewrites.
