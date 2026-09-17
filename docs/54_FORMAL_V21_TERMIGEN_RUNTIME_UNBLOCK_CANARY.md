# Formal v2.1 TermiGen Runtime Unblock Canary

Status: `READY_FOR_LOCAL_IMAGE_RELAY`

## Scope and preflight

This gate reuses only the already-consumed DEV task
`R_package_dependency_missing_medium` from pinned TermiGen commit
`03bddac74ada2fa344df0e93b4a3ace2034294d1`. No new task identity was frozen or
consumed. No Qwen3-8B rollout, target reward, critic, teacher forward,
optimizer update, or training/evaluation was run.

The source audit, DEV freeze, and prior runtime evidence were checked before
proceeding. The server has project-owned Apptainer 1.5.3 and a root-mapped user
namespace, but no project-owned exact canary archive, compatible OCI cache, or
usable package cache was found in the bounded known locations. The system Docker
daemon was detected but intentionally not used because its storage and state are
system-global.

## Dependency decomposition

The canary Dockerfile is pinned by its task and Dockerfile hashes. It requires:

- remote GHCR base image
  `ghcr.io/laude-institute/t-bench/ubuntu-24-04:20250624`;
- apt packages `python3-pip`, `r-base`, `r-base-dev`, and `build-essential`;
- pip packages `pytest==8.4.1`, `pandas==2.3.2`, and `scipy==1.16.1`;
- local `test_jsonlite.R` copied into `/home/user`;
- frozen task tests mounted at `/tests` and writable verifier output at
  `/logs/verifier`;
- working directory `/home/user` and `TEST_DIR=/tests`.

The base image and apt/pip dependencies are the only network-sensitive build
inputs. A complete prebuilt image archive therefore makes server import and
runtime network-independent.

## Safe relay path

The frozen local build script uses Docker BuildKit/buildx with explicit
`--platform linux/amd64`, the pinned source commit, and the exact canary
Dockerfile. It exports one Docker image archive and writes its SHA256/size/image
metadata to a small manifest. The preferred archive name is:

`termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`

The server script accepts only the manifest-matching archive, verifies its
SHA256 and byte size, converts it through a local `docker-archive://` input to a
project-owned Apptainer SIF, and runs one disposable writable-tmpfs instance.
Frozen tests are mounted read-only; verifier logs and all cache/tmp/import paths
are under `/mnt/data/ywj/formal_v21_runtime/`. It never calls GHCR, apt, or pip.

The archive is not yet present on the server, so import, shell smoke, and
pristine verifier execution were intentionally not run. This is not a science
failure; it is a waiting state for the explicitly specified local relay.

An offline Apptainer parser probe accepted the `docker-archive://` input scheme
and failed only because the intentionally nonexistent test archive was absent;
it did not contact a registry or create a SIF. Real archive conversion remains
pending the relay.

## Portability across the frozen 12 DEV tasks

All 12 frozen DEV Dockerfiles use the same exact GHCR Ubuntu 24.04 base tag.
All use apt and pip during build; three use R/r-base, two use wget/curl, and none
use npm/node. The image-archive approach is therefore uniform at the runtime
boundary, although each task needs its own immutable prebuilt image because its
Dockerfile commands and copied payloads differ. Storage is expected to be
GB-scale per fully provisioned image and low-tens-of-GB for all 12, but no size
claim is treated as measured until a local canary build produces an archive.

## Safety boundary

- no system-global Docker build or pull was used;
- no sudo, system package installation, GHCR retry loop, or GitHub/HF download
  was performed;
- no prior scientific file was deleted or modified;
- no new task identity was selected;
- the only intended next action is relaying the one immutable archive and
  manifest into `/mnt/data/ywj/formal_v21_runtime/relay/`.

See `termigen_canary_dependency_manifest.json`,
`termigen_canary_relay_spec.json`, and
`termigen_runtime_unblock_summary.json` for machine-readable evidence.
