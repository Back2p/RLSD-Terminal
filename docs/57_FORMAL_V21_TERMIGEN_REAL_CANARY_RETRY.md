# Formal v2.1 TermiGen Real Offline Canary Retry

Status: `RUNTIME_CANARY_PASS`

## Scope

This append-only record retries exactly one previously frozen DEV canary after
the approved engineering fix in `6f92e09226a48f7287223b374775585b51566ac3`.
The fix lowercases only the local Docker repository tag. The TermiGen task
identity, source commit, Dockerfile, dependencies, archive name, and target
platform were unchanged.

- Task: `R_package_dependency_missing_medium`
- TermiGen source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- Task tree SHA256: `897131244ce48a76210f534dc5ed54bcab838e7cfb9bc645c638628bc4a7c1c6`
- Dockerfile SHA256: `ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`
- Target: `linux/amd64`
- Local Docker tag: `termigen/r_package_dependency_missing_medium:03bddac-linux-amd64`

## Local build

The bounded Docker preflight remained PASS on Apple Silicon `arm64`:

- Docker Desktop `4.91.0 (239619)`;
- Docker client/engine `29.8.0`, server `linux/arm64`;
- Buildx `v0.37.0`;
- builder `desktop-linux`;
- BuildKit `v0.33.0`;
- `linux/amd64` support: PASS.

The real image build completed successfully. The loaded image reported
`linux/amd64` and image digest
`sha256:9168dabac90a1663e6ea7e0827b5473dbfce4412ee2904688ef485aca44d09bb`.

The exported archive was:

- name: `termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.tar`;
- bytes: `502011392`;
- SHA256: `c4aa4ce571d4ff7c3e2e599e0ede8390d6b9ba8d58a5cc369e54ab6f906215b5`.

The local manifest SHA256 was
`bac8b0728af1e24e026c18a1c671798c4c99cd0588d34d882d214ebd10565afb`.

## Relay and server execution

The archive and manifest were relayed unchanged into
`/mnt/data/ywj/formal_v21_runtime/relay/`. Server-side archive bytes and SHA256
matched the local manifest exactly.

The server's existing GitHub remote could not authenticate (`Permission denied
(publickey)`). To avoid touching its dirty checkout, a complete Git bundle of
local HEAD `543cc93409b13dab9a489651b7a3e73938e784c5` was transferred under
`/mnt/data/ywj/formal_v21_runtime/repo_sync/` and checked out separately. The
synced validator SHA256 matched the local validator. The original dirty
checkout was not modified.

The hardened validator then ran once from the synced checkout. Import used the
local `docker-archive:` input only; no registry, GHCR, apt, or pip access was
used on the server.

- SIF: `/mnt/data/ywj/formal_v21_runtime/import/termigen_R_package_dependency_missing_medium_03bddac_linux_amd64.sif`;
- SIF bytes: `469966848`;
- SIF SHA256: `3ada442106af3eeffd0003b0544a81214d0c852a6b8722a54f748e4bc9df0bfa`;
- import log SHA256: `9bd8eeecd1bb14e64a09fc42c0a10034ce4994efafe4652a650ec1793c9f40e4`;
- runtime log SHA256: `ddda0e6590230b5a1e84a90de87b7fa0d8d92afaf5e5f043baa750e0c4e93b03`;
- shell smoke: PASS, return code `0`;
- pristine verifier: runnable;
- pristine verifier return code: `1`;
- pristine `reward.txt`: `0`;
- pristine classification: expected unsolved task failure;
- teardown: PASS.

The verifier's nonzero return is expected because no `/tmp/solution.txt` was
provided. The important runtime contract passed: the frozen tests executed,
the verifier produced a numeric reward, and the disposable workspace was
removed.

Server free space was `537960484864` bytes before import and
`536983257088` bytes after. No prior experiment files were deleted.

## Scientific boundary

- target-model reward rollouts: `0`;
- optimizer updates: `0`;
- new DEV/confirmatory identities consumed: `0`;
- training: not started;
- evaluation: not started;
- Hindsight/RLSD teacher path: not invoked;
- prior scientific assets: not deleted or modified.

This establishes `RUNTIME_CANARY_PASS` for one offline TermiGen environment.
It does not authorize bulk image relay, broad DEV validation, adapter work, or
Formal v2.1 training; those remain Supervisor decisions.
