# Supervisor Review — Base Image Blocker and Next Route

Date: 2026-09-14

Reviewed commit: `c3091814fd0235820259c6a9bee3012e3bab1e68`

Reviewed report: `docs/11_APPTAINER_ROOTMAPPED_RETRY_REPORT.md`

## Decision

The current blocker is **not** an Apptainer privilege failure.

The following are already proven on the shared server without system/global modification:

- root-mapped user namespace path works with `--ignore-subuid --fakeroot`;
- minimal local Apptainer build works;
- three real Endless tasks are available under the user's `YWJ` tree;
- Ray 2.44 / Python 3.12 compatibility environment has already passed separately.

The real Endless build failed because the task definition expects a pre-existing local base image:

```text
Bootstrap: localimage
From: ./ubuntu_22.04.sif
```

The pinned Endless repository itself provides `scripts/get_ubuntu_sif.sh`, whose intended behavior is simply to obtain `ubuntu_22.04.sif` from Canonical's Docker Official Image `ubuntu:22.04`.

Therefore the current issue is an **image acquisition / network transport problem**: the server cannot currently reach Docker Hub reliably.

No administrator intervention is justified yet.

## Approved next strategy

Separate image acquisition from server execution.

### Preferred path A — bounded registry-cache attempt

Try one project-local, time-bounded OCI pull/build through an alternate Docker Hub cache or reachable OCI registry endpoint that serves the same Ubuntu Docker Official Image.

Do not modify the system Docker daemon, `/etc/docker`, system registry configuration, or any shared service.

If this attempt cannot be verified as the canonical `linux/amd64` Ubuntu 22.04 image, do not use it.

### Preferred path B — offline canonical Docker archive

If server registry access remains blocked, acquire the canonical `ubuntu:22.04` `linux/amd64` Docker image on an external machine with working Docker Hub access, then export it as a Docker archive.

Record before transfer:

- exact source image `ubuntu:22.04`;
- platform `linux/amd64`;
- Docker repository digest if available;
- archive SHA256;
- acquisition command/tool.

Copy the archive into the user's `YWJ` project tree only.

On the server, verify the archive SHA256, then use Apptainer's supported local archive input to build the SIF:

```text
apptainer build ... ubuntu_22.04.sif docker-archive:<archive>
```

This avoids Docker Hub access from the server and does not require changing the host Docker daemon or system configuration.

## Real task build rule

Do not alter official task semantics.

For a real task, stage a project-owned copy of the task below `YWJ`. Make the base SIF available to the copied definition either by:

1. staging/symlinking the verified `ubuntu_22.04.sif` at the exact local path expected by the definition; or
2. changing only the `From:` filesystem path in a copied definition to an absolute `YWJ` path.

Do not modify the official downloaded source artifact in place.

If `%post` then fails because Ubuntu package mirrors are unreachable, treat that as a new network blocker. Do not rewrite package sources or introduce untracked mirrors silently.

## Runtime decision

Once at least one real Endless task SIF is successfully built:

1. run initial-state tests;
2. apply/run the provided verified solution;
3. run final-state tests;
4. prove success/failure behavior;
5. only then resume real agent rollout.

After the container/verifier gate passes, build a separate project-local GPU runtime for the pinned SkyRL stack rather than mutating the earlier CPU Ray environment.

The pinned SkyRL commit explicitly expects:

- Python `3.12.*`;
- Ray `2.44.0`;
- vLLM `0.9.2` for the vLLM extra;
- Torch `2.7.0` on the CUDA path.

Any GPU environment must remain under `YWJ` and be independently reproducible.

## Safety boundary

All prior shared-server restrictions remain hard requirements:

- no `sudo`;
- no system package installation;
- no changes under `/etc`, `/usr`, system CUDA, Docker daemon configuration, system Ray, or other users' paths;
- no stopping unrelated Ray/Docker/Apptainer/GPU processes;
- all cache/tmp/model/data/log/container outputs under `YWJ`;
- terminate only positively identified project-owned processes.

## Stop conditions

Stop and report instead of improvising if:

- the canonical base-image identity cannot be established;
- the offline archive cannot be verified after transfer;
- the real task build requires system/global changes;
- package downloads in `%post` are unreachable and would require changing official task semantics;
- verifier behavior differs from the original tests;
- any action may affect another user's process or files.

## Supervisor conclusion

Proceed with one more **controlled base-image staging + real-container validation** task.

Do not ask for administrator changes yet. Do not switch away from Endless/SkyRL yet. The current path remains viable and the missing base SIF is an infrastructure transport issue, not evidence against Terminal-RLSD.