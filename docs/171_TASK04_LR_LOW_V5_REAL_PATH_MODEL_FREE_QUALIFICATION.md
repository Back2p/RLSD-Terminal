# Protocol 171 — TASK04 LR-LOW V5 Real-Path Model-Free Qualification

## Purpose and authority

Protocol170 Gates A–E were committed and reverse-verified from GitHub `main` at
`df1a1c3f9c2d94ccb98d697ff356f713d6b33347`. A source-level review found two
real-path gaps not exercised by Protocol170's synthetic transport fixtures:

1. the scientific launcher treated the already-required
   `status/v5_dispatch/<AUTH_PREFIX>/` transport state as an output collision;
2. the Python launcher shortened the frozen Protocol167 trainer `PYTHONPATH`
   and did not provide the same complete scientific runtime environment.

Protocol171 authorizes only their operational repair, model-free regression,
bundle/config/runtime reseal, and model-free Gates A–E. It does **not** authorize
or create a V5 authorization. `V5_EXECUTION_ENABLED` remains `False`; no V5
dispatch, Qwen/model load, generation, training, optimizer update, or evaluation
may occur. Existing V2/V3/V4 attempt evidence is immutable.

## A. Exact real dispatch-state contract

The intended real sequence remains:

```text
dispatcher -> DISPATCH_CLAIM -> tmux/wrapper -> DISPATCH_ACCEPTED
           -> LAUNCHER_ENTERED -> disabled scientific launcher validation
```

The scientific launcher's read-only helper must treat the exact authorization-
derived dispatch directory as required input, not an output collision. For a
canonical authorization SHA256 `H`, the only permitted state directory is
`status/v5_dispatch/H[:16]`. The parent may contain no other identity child;
the state directory may contain exactly these regular, non-symlink files:

- `DISPATCH_CLAIM.json`
- `DISPATCH_ACCEPTED.json`
- `LAUNCHER_ENTERED.json`

Each marker must have an exact schema, correct sequence status, zero integer
counters, timezone-aware timestamp, positive integer PID, and identical
bindings for protocol/mode, full dispatch identity and authorization SHA256,
dispatcher SHA256, wrapper SHA256, shell launcher SHA256, Python launcher
SHA256, fixed session name, host, and exact state/run namespace. Unknown fields,
files, identities, missing markers, symlinks, changed hashes, or nonzero/non-
integer counters fail closed. Marker mtimes may tie at filesystem resolution,
but may not be reversed.

The real helper is
`task04_lr_low_recovery170_launcher.validate_v5_dispatch_state_and_outputs`.
It is called by the future scientific launcher and directly by the isolated
Protocol171 Gate C. It continues to require all official scientific outputs
to be absent: run, endpoint, compatibility, resource-preflight, and
`RUN_STARTED`. The dispatch directory is not included in those output paths.

## B. Frozen scientific runtime environment

The last validated Protocol167/V4 runner is the reference. One shared
stdlib-only builder, `task04_lr_low_recovery171_runtime_env.build_trainer_environment`,
constructs the future launcher's effective environment; the same builder is
used by Gate D. A deterministic machine-readable diff is committed at
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_lr_low_recovery171_runtime_environment_diff.json`.

It compares, in order and by value:

- pinned Python executable;
- the exact 9-entry `PYTHONPATH`, including order;
- `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`;
- `PYTHONUNBUFFERED=1`;
- `TASK03_TRAINER_SOURCE`;
- `TASK04_LR_ARM=LR-LOW`;
- bootstrap path **and bytes/hash**;
- working directory.

The only path normalization allowed is relocation of the TASK04 bundle root.
The only transport-only environment addition allowed at a future launch is
`TASK04_AUTH_SHA256`. No source checkout, framework, package version, runtime
dependency, or scientific input is added or substituted. The existing
Protocol170 resolved config remains unchanged: its diff from the frozen
Recovery167 config must still be exactly the existing seven operational JSON
pointers. Qwen3-8B, LR `5e-7`, seed17, training Parquet, H8, four rollouts per
prompt, ten updates/160 rollouts, optimizer/sampling, final-only U10, and
`resume_mode=none` remain unchanged.

## C. Operational run evidence

The future one-shot V5 run, only if separately authorized later, must preserve
the operational evidence path alongside the already-configured metrics:

- `runner.log`
- `gpu_telemetry.csv` (5-second `nvidia-smi` sampling while the trainer runs)
- `status/exit_code`
- `status/end_time`
- `metrics/accounting.jsonl`
- `metrics/optimizer_steps.jsonl`
- `metrics/provenance.jsonl`

The launcher creates new files exclusively, streams trainer stdout/stderr into
`runner.log`, stops only its own telemetry sampler, and fsyncs the final exit
code/time. This is operational observability only and must not modify trainer,
model, sampling, loss, optimizer, or output budget behavior. No actual run is
part of Protocol171.

## D. Gates and evidence

All commands use the exact committed source bundle. Tests and remote scripts
must remain stdlib/model-free except for the already-pinned test runner and the
explicit model-free trainer import probe. No command instantiates a model or
starts a model service.

### Gate A — full pinned-runtime model-free suite

On `lh4090-node031`, use
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` (Python 3.12.14):

```text
python -B -m unittest discover -s tests -p 'test_task04*.py'
```

The suite must pass in full. It includes executable real-shaped positive and
negative dispatch-state cases, runtime environment parity, disabled-switch,
transport fixture, and existing recovery regressions. Attestation:
`status/task04_lr_low_recovery171_gate_a.json`.

#### Gate A portability note (2026-10-01)

The first pinned-host attempt used source commit `452261d18f84dc4714c259e28e94f08d47fbd3a3` and ran 94 tests: 87 passed and 7 errored during test setup because the new test hard-coded macOS-only `/private/tmp`, absent on Linux. No model/runtime activity occurred. Its failed attestation is preserved as
`status/task04_lr_low_recovery171_gate_a_attempt1_failed.json` (SHA256
`25d673768a2c73aa7192c56faf1f8df82b175c747030b8645b3b07a6b5306c87`).
The test now uses the resolved platform-default temporary directory (so the
synthetic path itself has no symlink component), the Gate A runner records
parsed failure counts, and subsequent Gate A evidence must be written from a
new source/bundle without overwriting this failure record.

### Gate B — execution bundle, config, and environment parity

Rebuild and verify the Protocol171 source inventory against its recorded Git
source commit and every file SHA256. Confirm the resolved Recovery170 config
diff remains exactly the original seven operational pointers and the
Protocol167 runtime comparison has zero differences other than normalized
bundle-root relocation. Attestation:
`status/task04_lr_low_recovery171_gate_b.json`.

The first source inventory remains immutable at
`manifests/task04_execution_bundle_recovery171_sha256.json`. After the Gate A
portability correction, the final requalified source uses the separately
named `manifests/task04_execution_bundle_recovery171_requalified_sha256.json`;
the historical inventory is itself included and hash-bound in the new one.

### Gate C — real-path dry validation, synthetic namespace only

Create a fresh, isolated, synthetic authorization-shaped record and the three
real-shaped markers under a unique child of
`/mnt/data/ywj/formal_v23_task04_transport171/`. Call the exact read-only
validator used by the future real launcher. The official V5 authorization,
official dispatch root, run, endpoint, compatibility, resource-preflight, and
`RUN_STARTED` paths must remain absent before and after. Synthetic files stay
outside official paths and are not an authorization. No marker may report
nonzero counters. Attestation:
`status/task04_lr_low_recovery171_gate_c_real_path_preflight.json`.

### Gate D — exact runtime/import qualification

Use the shared Protocol167-parity environment builder, pinned Python,
`TASK04_ROOT` working directory, frozen bootstrap, and exact TASK03 trainer
source. Confirm all nine PYTHONPATH entries exist and resolve in order; the
bootstrap's exact-two import replacement resolves the unique LOW contract
from the expected bundle runtime with `MILESTONE_STEPS=(10,)`,
`FUTURE_ARM_PAIRS=1`, and the frozen two-positional-argument projection API.
Import the trainer module without running its entrypoint and prove it is not
shadowed. Resolve deferred runtime module specs without importing torch, Ray,
vLLM, transformers, or instantiating a model. V5 auth and run root remain
absent. Attestation:
`status/task04_lr_low_recovery171_gate_d_runtime_import.json`.

### Gate E — fresh live host audit

On `lh4090-node031`, verify 8/8 RTX4090 idle, no NVIDIA compute processes, no
TASK03/TASK04 process or task tmux session, and no official V5 authorization,
dispatch state, run/endpoint/compatibility/resource-preflight output. Verify
the V2/V3 immutable evidence and retired V4 authorization/hard-stop hashes.
Recompute free/reservation/projected/guard bytes using the shared frozen
resource projection; projected free must be at least `1,100,000,000,000`
bytes. Do not delete, move, or clean any asset. Observe but do not stop or
modify the unrelated `docker_registry_proxy_20260901` tmux session. Attestation:
`status/task04_lr_low_recovery171_gate_e_live_audit.json`.

## E. Commit, reverse verification, and stop condition

Push source, runtime-diff/inventory, and gate evidence as fast-forward commits
on `main`, only while `main` remains descended from Protocol170 baseline
`df1a1c3f9c2d94ccb98d697ff356f713d6b33347`. After each commit, fetch from
GitHub `main`, compare commit ancestry and every changed file's Git blob and
SHA256 against the local exact bytes. Preserve the two untracked
Recovery166 inventory JSON files; do not stage or modify them.

After all five gates pass and their evidence is reverse-verified, stop. Do not
create/install `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5`, set any execution
switch true, or launch/dispatch V5. V2/V3/V4 stay retired and immutable; no
resume, HIGH/V6, cleanup, model call, generation, optimizer update, critic,
teacher, or evaluation is authorized by Protocol171.
