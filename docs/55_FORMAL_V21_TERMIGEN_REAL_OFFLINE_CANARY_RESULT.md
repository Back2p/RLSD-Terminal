# Formal v2.1 Real Offline TermiGen Canary Result

Status: `BLOCKED_LOCAL_IMAGE_BUILD`

## Result

The real relay canary did not start because the current local machine is an
arm64 macOS host without `docker` or Docker BuildKit:

```text
docker: command not found
```

The frozen local build script was therefore not invoked. No floating source was
checked out, no Dockerfile was modified, no image/archive was created, and no
artifact was transferred to the lab server. I did not install Docker or use an
alternate builder because the task requires the exact local Docker/BuildKit
Stage A path.

## Server state

The server relay directory remains empty and the canonical canary SIF is absent.
The hardened server validator was not run. Server free space changed only by
`4,096` bytes between the two read-only measurements:

- before: `537,960,488,960` bytes;
- after: `537,960,484,864` bytes.

No server network access, GHCR access, apt/pip operation, SIF import, shell
smoke, verifier, or teardown occurred.

## Scientific and safety boundary

- source commit, task identity, and frozen Dockerfile were not changed;
- no target-model reward rollout, optimizer update, training, or evaluation;
- no new DEV or confirmatory identity was consumed;
- no prior scientific file was deleted or modified;
- no other-user process or file was touched.

To continue, run the already-committed
`tools/termigen/build_canary_relay_image.sh` on a networked machine with Docker
BuildKit, then relay only its archive and manifest to
`/mnt/data/ywj/formal_v21_runtime/relay/`. The server-side hardened validator
can then be run exactly once.
