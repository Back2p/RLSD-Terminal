# Formal v2.1 Docker Proxy-Path Recovery

Status: `BLOCKED_LOCAL_STORAGE_CACHE`

Proxy probe and ordered indices 32–33 both passed; the overall ordered
materialization is now stopped by the local storage gate below.

Task commit: `f672a44088cc1a6931878db3cff7b44ee7eb5298`

This report records the non-candidate Docker integrity probe and the authorized
ordered retries. The initial proxy/index32 phase did not touch index 33+;
the continuation phase below touched index 33 only.

## P0: cache and runtime baseline

The active `desktop-linux` BuildKit cache was measured at 1.766 GB before the
authorized prune. `docker buildx prune --builder desktop-linux --all --force`
removed only BuildKit cache. After pruning, `docker system df` and
`docker buildx du` reported zero build cache. No images, containers, volumes,
source files, or server scientific assets were removed.

The active builder was Docker Desktop 4.91.0 / Docker Engine 29.8.0,
Buildx 0.37.0, BuildKit v0.33.0, with `linux/amd64` available. The host had
approximately 36 GiB free before the probe/retry. After candidate cleanup,
the internal filesystem reported 26,131,064 KiB available
(26,758,209,536 bytes). The temporary candidate image and archive were removed
after server verification.

## P1: proxy provenance

- Host proxy environment variables: none present.
- macOS effective HTTP/HTTPS/SOCKS proxies: disabled.
- `~/.docker/config.json` proxy mapping: empty.
- `docker info`: HTTP/HTTPS proxy `http.docker.internal:3128`; No Proxy
  `hubproxy.docker.internal`.
- A throwaway `linux/amd64` base-image container exposed no proxy variables.
- Mode A BuildKit RUN exposed `{}` for proxy-related environment variables.
- Mode B BuildKit RUN exposed explicitly empty standard proxy variables and
  `NO_PROXY=no_proxy=pypi.org,files.pythonhosted.org`.

No global Docker proxy setting was changed.

## P2: exact Torch artifact probe

Artifact:

`torch-2.14.0-cp312-cp312-manylinux_2_28_x86_64.whl`

Official size: `554,620,488` bytes

Official SHA256:
`fecffb58f51fd643d213acd68da21cc3fc19bea05a3bc64b4ee55128f47a4963`

Both non-candidate probes used the frozen `linux/amd64` base image and
`--network=host`, downloaded the exact official `files.pythonhosted.org` URL
inside Docker, and hashed the bytes inside the build. Neither probe mounted,
injected, or reused the host-downloaded wheel.

| Mode | Proxy settings | Result | Bytes | SHA256 | Log SHA256 |
|---|---|---|---:|---|---|
| A | Current Docker path; no overrides | PASS | 554,620,488 | `fecffb58...` | `ebc874c5adaff5fe036f5505b16e8b76e08cac41a61a49bc347e8598df8c62da` |
| B | Empty HTTP/HTTPS/ALL proxy variables; PyPI in NO_PROXY | PASS | 554,620,488 | `fecffb58...` | `8393bbdce82c5dc308074d0766ff6afbaee151313d41425ae4999d6dd1ec455a` |

Mode B therefore passed the required exact-artifact gate. Because Mode A also
passed after cache pruning, this run does not establish that the Docker proxy
was the unique cause of the earlier corruption; it establishes that the
approved generic bypass transport is valid and reproducible.

## P3: ordered index 32 retry

Candidate: `memory_leak_training_medium` (ordered index 32)

The retry used:

- unchanged source commit `03bddac74ada2fa344df0e93b4a3ace2034294d1`;
- unchanged task tree and Dockerfile;
- `linux/amd64`;
- `--network=host`;
- the exact Mode-B build arguments recorded in the machine-readable evidence;
- no mirror, wheelhouse, host-wheel injection, TLS weakening, or checksum bypass.

The minimal generic builder wiring was recorded and pushed in commit
`9038960`.

Result: `STRUCTURALLY_QUALIFIED`.

- Dockerfile SHA256:
  `47d34952dc7626bbd343c244babc6a1fc9778188ff6d876ef8ed2d888b1e7f61`
- archive: 3,367,205,888 bytes,
  `2f58ac9b3ad34504a9bae6710ca0df1ca6e939527afb44434b5520f8f79b31e7`
- retained server SIF: 3,320,164,352 bytes,
  `3bbb2494d6ce63d39faad3157283a536106d2f6df6143d4d2db96e63dc8fe59d`
- server import: PASS, network used: false
- pristine verifier: PASS, reward `0.0`
- persistent multi-turn state: PASS
- reset isolation: PASS
- student-phase verifier isolation: PASS
- teardown: PASS, adapter-owned instances `0`
- server free space: `507,185,324,032` bytes before qualification and
  `503,865,098,240` bytes after

The temporary server archive/manifest and local archive/image were deleted only
after their hashes and SIF/evidence had been verified. The local build log was
retained with SHA256
`c0ecb9aa2dbba00d4e0158d82f760b71fc01ff2146f6f9993e73d6284a8c7bcf`.

## Scientific boundary

- Non-DEV model calls: `0`
- Target-model reward rollouts: `0`
- Optimizer updates: `0`
- Formal evaluation trajectories: `0`
- Training-screen rank advanced from 18 to 20; index 32 is rank 19 and index 33 is rank 20.
- Ordered index 34 and later remain untouched.

Index 32 is no longer unresolved infrastructure; it is structurally qualified.
## Continuation and storage stop after index 33

Ordered index 33, `label_smoothing_implementation_medium`, was processed with
the same generic transport and was also `STRUCTURALLY_QUALIFIED`.

- screen rank: `20`
- archive: 3,351,232,000 bytes,
  `4dedc1e98405642188b08c9a5b0064705a7710ae6aea983280c9185bd6222d46`
- retained SIF: 3,304,562,688 bytes,
  `05dff2fb0e9036b3bb857c4caf23981f8206f4524e8b33be8a454446c2940ac2`
- server import/qualification: PASS, network used: false
- pristine verifier, persistence, reset isolation, student isolation, and
  teardown: PASS
- archive/manifest and local image: deleted after verification

After this cleanup, the internal filesystem had `21,866,958,848` bytes free.
BuildKit cache had grown to 18.65 GB. The already-authorized full BuildKit
prune reduced that cache to zero, but the host free space remained
`21,866,958,848` bytes, below the required 25 GiB restart gate
(`26,843,545,600` bytes). No broader cleanup is authorized, so the task stops
as `BLOCKED_LOCAL_STORAGE_CACHE`.

Ordered index 34 and later remain untouched. No Qwen screening is authorized
by this recovery report.

Machine-readable evidence:
`docs/evidence/formal_v21/formal_v21_docker_proxy_path_recovery.json`
