# Formal v2.1 TermiGen Persistent Multi-Turn Adapter Smoke

Status: `TERMIGEN_ADAPTER_SMOKE_PASS`

## Scope and frozen asset

This gate reused the one already-consumed DEV canary SIF. No image was built,
relayed, or modified, and no new task identity was consumed.

- task: `R_package_dependency_missing_medium`;
- TermiGen source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`;
- SIF SHA256: `3ada442106af3eeffd0003b0544a81214d0c852a6b8722a54f748e4bc9df0bfa`;
- Dockerfile SHA256: `ba8e8352d2ba69e330bb496daa0d0bb0b07b0901641d6633d50bf3a654d6e58b`;
- Apptainer: `1.5.3-3.el8`.

The adapter runs one project-owned Apptainer instance per episode and executes
each command with `apptainer exec instance://name`. The frozen tests are
read-only mounted at `/tests`; episode-local logs are writable under `/logs`.
The instance overlay, including `/tmp`, remains shared across turns and is
discarded when the instance stops.

## Implementation and local validation

The adapter is independent of Ray, SkyRL, CUDA, models, and tokenizers. The
package exports that require PyTorch are lazy-loaded so the pure environment
adapter can run in the server's minimal Python environment.

Execution checkout:

- Git bundle HEAD: `d8766a494ed23265e55a6cd510a9098c744c3655`;
- bundle SHA256: `2ae7b4f664f5f1aeeeebc7245302921bbb9b0545a504abda344adcbd4cd215e8`;
- adapter SHA256: `f7ca9a7cfa9de45b3c70035cedeb74f089ac8aec5c7ef34425d297af4d4c9770`;
- smoke runner SHA256: `e449e77643d308fbcab75c4defd01c11f2395e37194ae29c4f86c3afe13c07b6`;
- unit-test SHA256: `d1550e48cf2f0d465654c19ed3b264a156d9c8f33d0922f304b80c1769ba6f26`.

Local unit and regression tests passed: `30 passed`. This includes the new
adapter lifecycle/trace/timeout/cleanup tests and the existing RLSD,
provenance, turn-credit, and analysis tests.

Two pre-outcome engineering recoveries were recorded append-only and were not
used as scientific results:

1. The first server checkout could not import the package because its Python
   environment has no PyTorch. Lazy-loading tensor-dependent exports fixed this
   without installing packages or changing the environment contract.
2. The first real instance reached the verifier, but the adapter had not
   created `/logs/verifier`. Creating this episode-local directory fixed reward
   file capture. The SIF, frozen tests, and task identity were unchanged.

## Episode 1: persistence and same-episode verifier

Episode ID:
`episode_73c17379010b441597fe4ea7ac469564`.

The three scripted turns all returned code `0`:

1. `pwd` observed `/mnt/data/ywj`;
2. created and printed `termigen-adapter-smoke` in
   `/tmp/termigen_adapter_smoke_marker`;
3. a separate command observed the same marker, proving filesystem state
   persisted across turns.

The frozen verifier then ran in the same instance without reset or stop:

- verifier return code: `1`;
- numeric `reward.txt`: `0`;
- verifier runnable: PASS;
- interpretation: expected pristine unsolved-task failure, not a runtime
  contract failure.

The verifier result is not a task solution: the marker was placed in the
episode's temporary filesystem and no `/tmp/solution.txt` was created.

## Episode 2: reset isolation

Episode ID:
`episode_feee023921b1418db20c6c61d42d1524`.

After episode 1 teardown, a fresh instance's first command was
`test ! -e /tmp/termigen_adapter_smoke_marker`, which returned `0`. The marker
was absent, proving that reset did not accidentally reuse episode state.

Both instances were stopped cleanly. The adapter-owned instance check reported
`0` remaining instances/processes.

## Provenance bridge boundary

The adapter exposed the ordered fields required by the existing provenance
layer: task ID, rollout/episode ID, environment action texts, observation texts,
turn count, terminal reward, termination reason, source commit, and SIF hash.
A synthetic token-ID/loss-mask fixture passed through
`build_trajectory_provenance(...)`; action ownership and observation masking
were unchanged.

Validated in this gate:

- persistent turn ordering and state mutation;
- same-episode verifier execution and terminal reward file;
- clean reset isolation;
- text trace to existing provenance interface;
- existing action-token/loss-mask regression invariants.

Not validated in this gate:

- real Qwen tokenizer alignment;
- SkyRL flattening or model rollout integration;
- teacher forward, Hindsight critic, RLSD teacher scoring, or optimizer use.

## Safety and resources

- server free before: `536967217152` bytes;
- server free after: `536967180288` bytes;
- server network used: `false`;
- target-model reward rollouts: `0`;
- critic/teacher forwards: `0`;
- optimizer updates: `0`;
- formal evaluation: not started;
- new identities consumed: `0`;
- prior assets deleted: none.

The old dirty server checkout was not modified. The code ran from a separate
project-owned bundle checkout under `/mnt/data/ywj/formal_v21_runtime`.

This establishes the TermiGen persistent environment primitive. It does not
authorize building more images, model rollout integration, or Formal v2.1
training.
