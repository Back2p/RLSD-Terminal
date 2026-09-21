# Formal v2.2 Positive-Control Root Cause and Repair Result

Status: `POSITIVE_CONTROL_RUNTIME_REPAIRED_8_OF_8_PASS`

This result executes the repair gate in
`docs/94_FORMAL_V22_POSITIVE_CONTROL_ROOT_CAUSE_AND_REPAIR.md`. The 144
previous screening outcomes remain immutable and are classified as
`INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`. The remaining 624 screening keys
were not resumed.

## Diagnosis

The first four training-screen tasks were run through two model-free runtime
contracts using the same task trees, SIFs, tests, reference solutions, and
Apptainer binary.

| Path | Runtime contract | Pristine reward | Reference final reward |
| --- | --- | ---: | ---: |
| Q: historical qualification | `project_owned_uv_relay_and_writable_apt_cache` | 0/4 | **4/4** |
| S: screening before repair | `official_tests_direct` | 0/4 | **0/4** |

The identity comparison is exact for all four tasks: task tree, SIF, test
tree, `tests/test.sh`, and `solution/solve.sh` hashes match between Q and S.
The reference solution and verifier bytes were not changed.

The complete Path S verifier output identifies the causal runtime difference:

- apt could not write `/var/cache/apt/archives/partial/*.deb` (`Permission denied`);
- `curl` was not present;
- `/root/.local/bin/env` was not present;
- `uvx` was not present.

Path Q mounted the already accepted project-owned relay and set the matching
`HOME=/root` and `/root/.local/bin:...` `PATH`; its verifier installed and ran
the same tests successfully. This satisfies the causal standard: the relay
was the concrete runtime difference, it changes dependency/verifier
semantics, restoring it converts the positive control to reward 1, and task
identity is unchanged.

Raw, verbose Q/S artifacts remain on the server:

- Q: `/mnt/data/ywj/formal_v22_positive_control_root_cause/path_q.json`
- S: `/mnt/data/ywj/formal_v22_positive_control_root_cause/path_s.json`

Their hashes and the per-task identity summaries are in
`docs/evidence/formal_v22/endless_v22_positive_control_root_cause.json`.

## Minimal engineering repair

Only runtime plumbing changed:

1. `TermiGenSkyRLEnv` now propagates frozen `instance_binds` and
   `instance_environment` from screening metadata to `TermiGenSifEnv`.
2. The screening runner requires `--dependency-relay` and constructs the
   historical qualification contract:

   - `root_local_bin:/root/.local/bin:ro`;
   - `apt_archives:/var/cache/apt/archives`;
   - `uv_cache:/root/.cache/uv`;
   - `HOME=/root` and the accepted relay-first `PATH`.

No task, verifier, reference solution, model, prompt, parser, horizon,
sampling parameter, blind identity, or screening manifest changed.

The repaired runner and adapter were syntax-checked. The project-owned
pytest environment reported `19 passed` for the adapter and screening
contract regression tests. A real SkyRL-wrapper model-free reference
regression also produced 8/8 reward 1.

## Repair validation gate

Fresh model-free positive controls were run for screen ranks 1–8. Each used a
fresh episode, pristine verifier, the official reference solution, and the
relay-backed repaired screening contract:

- pristine reward: `0/8`;
- reference solution return code: `0` on all 8;
- final reward: **`8/8 = 1`**;
- reset/teardown: PASS;
- blind tasks touched: `0`.

The raw validation artifact is retained at:

`/mnt/data/ywj/formal_v22_positive_control_root_cause/path_s_repaired_ranks_1_8.json`

The real wrapper regression is retained at:

`/mnt/data/ywj/formal_v22_positive_control_root_cause/runtime_skyrl_wrapper/skyrl_wrapper_repair.json`

## Boundary and final state

At the final check:

- Qwen/model calls: `0`;
- optimizer updates: `0`;
- critic calls: `0`;
- teacher forwards: `0`;
- formal evaluation trajectories: `0`;
- current Apptainer instances: `0`;
- formal v2.2 processes: none;
- GPU use: `0 MiB` on all eight 4090s;
- free server bytes: `478,980,022,272`;
- files deleted: none;
- other-user processes affected: none.

The task stops here for Supervisor review. It does **not** authorize resuming
the invalidated 144-row screening, the remaining 624 keys, or the separate
horizon-4-versus-8 calibration. That calibration remains a later DEV-only
task.
