# Endless Readiness Runtime Incident: verifier transport and umask

- Date: 2026-09-20
- Project/context: Formal v2.2 public Endless environment readiness audit
- Status: mitigated for one canary; broader verifier path unresolved
- Affected layer: environment/runtime and external verifier transport
- Severity/impact: blocks broad formal materialization; does not affect historical results

## Executive summary

The first public fresh Endless canary built successfully in a root-mapped Apptainer instance, but the official verifier path exposed two runtime preconditions. The task's external `example.com` check was intermittent, and `tests/test.sh` timed out while downloading `uv` from `astral.sh`; neither failure indicates a model or algorithm failure. Separately, the server's inherited `umask 0002` made the official solution create a directory with mode `0775`, while the verifier requires `0755`. An explicit `umask 022` produced a passing reference-solution/final-verifier replay, so the canary is usable for further model-free audit only after these conditions are frozen.

## Expected versus actual

- Expected: build fresh task, pass initial contract, fail pristine final verifier, replay official solution, pass final verifier, reset cleanly.
- Actual: build/reset/persistence/teardown passed; pristine final failed as expected; reference/final passed with `umask 022`; official wrapper was blocked at external `uv` download.
- Minimal reproduction: fixed dataset revision, `task_000000_015c9641`, root-mapped Apptainer 1.5.3, `container.sif` SHA256 `670163db...ded74f`.

## Evidence

- Build log: `/mnt/data/ywj/formal_v22_endless_readiness/logs/task_000000_015c9641_build.log`, SHA256 `09a1465a...e4aae2fa`.
- Base SIF: `/mnt/data/ywj/rlsd_terminal_baseimage_retry/images/ubuntu_22.04.sif`, SHA256 `05ee501e...d427b1`.
- Task SIF: `/mnt/data/ywj/formal_v22_endless_readiness/staged/task_000000_015c9641/container.sif`, SHA256 `670163db...ded74f`.
- Runtime: Apptainer `1.5.3-3.el8`, `--ignore-subuid --fakeroot --userns`.
- Initial suite: two local checks passed; external endpoint check was flaky across bounded retries.
- Official wrapper: reached Ubuntu package update, then stalled at `https://astral.sh/uv/0.9.5/install.sh` until the bounded timeout.
- Confirmed facts: no Qwen/model calls, no reward screening, no training, no formal evaluation.
- Unknowns: whether the full public pool has a sufficiently large RL-friendly subset under one frozen verifier/runtime policy.

## Causal chain

```text
fresh task assets → Apptainer build → instance runtime → official verifier dependency/network → final contract
```

The first divergence was runtime configuration/transport, not task semantics: inherited `umask 0002` changed file mode, and the wrapper's external `uv` download was not stable.

## Attempts

| Attempt | Hypothesis | Result | What it taught us |
|---|---|---|---|
| 1 | Existing Ubuntu SIF plus root-mapped Apptainer can build the fresh task | PASS | Public task build is materially reproducible on the server. |
| 2 | Initial/final lifecycle works in one instance | Partial | Local state checks pass; endpoint access must be treated as an explicit transport gate. |
| 3 | Official solution is verifier-compatible under server defaults | FAIL on mode only | Runtime umask is part of reproducibility and must be frozen. |
| 4 | Explicit `umask 022` restores the task contract | PASS | Reference and final verifier pass without changing task files. |
| 5 | Official `tests/test.sh` is server-stable | BLOCKED | It dynamically downloads `uv`; broad audit needs a predeclared dependency strategy. |

## Root cause and fix

- Root cause: the container inherited a permissive `umask`; the verifier wrapper also depended on an unstable external download path.
- Why the final fix addresses the cause: setting `umask 022` makes the reference-created directory match the frozen verifier contract; the transport issue is left visible instead of hidden by retries or task edits.
- Why earlier fixes were insufficient: increasing timeouts or rerunning the same wrapper cannot make an external dependency reproducible; modifying the task/verifier would change the source contract.

## Verification

- Original reproduction: final verifier observed `0775` with inherited `umask 0002`.
- Counterexample: a fresh instance with `umask 022` produced `0755`; four final tests passed.
- Regression check: a second command observed the file created by the first; a new instance had no prior state; teardown left no instance.
- Remaining limitations: only one fresh task was audited; official wrapper transport is unresolved; no model-facing isolation or reward screening was run.

## Transferable principles

1. Runtime defaults such as `umask` are part of reproducibility, even when source files and container hashes are fixed.
2. A verifier that downloads dependencies during evaluation creates a separate transport gate; it must not be conflated with task difficulty.
3. Preserve pristine-negative, reference-positive, reset, and teardown evidence before scaling to model screening.

## Next experiment

Supervisor review is required before selecting a larger fresh Endless sample or starting any Qwen screening.
