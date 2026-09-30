# Protocol 172 — Enable and Execute the One Authorized TASK04 LR-LOW V5 Run

## Authority and scope

The sealed Protocol171 Gates A–E at GitHub `main` commit
`2348835fdb3dcbc29484b320154253a21fdeeb76` passed and were reverse-verified.
The Supervisor separately authorized exactly one fresh TASK04 LR-LOW V5
scientific run. This protocol supersedes Protocol171 only for the narrow V5
enablement and execution scope below; Protocol169/170 transport behavior and
all Protocol171 historical evidence remain immutable.

The permitted source changes are exactly:

1. `V5_EXECUTION_ENABLED = False` to `True` in the Protocol170 contract,
   Protocol170 scientific launcher, and Protocol169 wrapper.
2. Switch verification changes so the bundle verifier positively requires
   all three source assignments to be `True`, and confirms the dispatcher
   imports the enabled switch from the Protocol170 contract.
3. References and inventory metadata/status change from the Protocol171
   inventory to the unique Protocol172 enabled inventory:
   `manifests/task04_execution_bundle_recovery172_v5_enabled_sha256.json`.
4. In the wrapper, pass only `--bundle-root <sealed bundle>` to the shell
   launcher. Keep the existing `TASK04_AUTH_SHA256` environment binding and
   do not change marker order or any other launch behavior.

No tests, dispatcher control flow, wrapper marker ordering, launcher
preflight, dispatch-state validator, authorization schema, one-shot behavior,
runtime environment, trainer/bootstrap, resource projection, config, optimizer,
sampling, data, seed, output roots, or checkpoint logic may change. The
Protocol171 inventory is immutable. If the semantic/source diff exceeds this
allowlist, stop before creating V5 authorization.

## Frozen scientific run

Use the already sealed
`configs/lr_low_recovery170_v5_resolved.json` and its existing scientific
content without modification:

- pristine `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`;
- LR `5e-7`, seed `17`, H8, four rollouts per prompt;
- ten successful optimizer updates and 160 fresh training rollouts;
- checkpoint only at U10 (`checkpoint_steps=[10]`), resume disabled;
- critic calls `0`, teacher forwards `0`;
- one frozen 40-trajectory endpoint after successful U10 export validation
  and metadata-only compatibility copy.

No U5 checkpoint, resume, extra arm, LR-HIGH, extra seed, blind, or
Terminal-Bench is authorized.

## Enabled bundle and smoke gate

Create an independent bundle at
`/mnt/data/ywj/formal_v23_task04_v5_execution_<SOURCE_SHA>/`; do not overwrite
Protocol169/170/171 bundles. Build and commit a new Git-blob/SHA256 inventory
from the exact enabled source commit. The inventory must include the enabled
switch sources, verifier, dispatcher/wrapper/launchers, frozen config,
runtime-environment contract, TASK03 trainer/bootstrap, training data, seed
map, endpoint manifest, and Protocol171 evidence. Re-fetch the inventory and
verify every listed file against the exact bundle bytes.

Before V5 authorization exists, perform one model-free enablement smoke on the
pinned server Python 3.12.14. Require:

- contract, wrapper, and scientific launcher switches are exactly `True`;
- dispatcher imports the same `True` switch object from the contract;
- the new inventory verifies the exact enabled bundle;
- Protocol171 runtime-environment parity remains empty, with the same nine
  ordered `PYTHONPATH` entries;
- the config still differs from its frozen base only at the seven approved
  operational output pointers;
- `MILESTONE_STEPS == (10,)` and `FUTURE_ARM_PAIRS == 1`;
- `torch`, Ray, vLLM, and transformers remain unimported.

Do not run another synthetic transport canary. Record the smoke result and
source/inventory hashes. All model, generation, optimizer, critic, teacher,
and evaluation counters must remain zero.

## One canonical V5 authorization

Only after the enabled inventory is committed/reverse-verified and the smoke
passes, create one `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5`. The existing
Protocol169 validator must accept it without schema changes. It must contain
exactly one execution arm: `LR-LOW` at `5e-7`, with the frozen scope and
bindings computed from the enabled bundle. Bind the inventory, dispatcher,
wrapper, shell/Python launchers, runtime-environment contract, train parquet,
seed map, endpoint manifest, TASK03 trainer, and Protocol169/170/171
evidence. Require `execution_order=["LR-LOW"]` and every existing one-shot
restriction, including one scientific dispatch, no retry after remote
acceptance, no resume, no HIGH, and fresh initialization.

Commit and push the authorization to GitHub `main`, reverse-fetch it, verify
its canonical authorization SHA256 and exact bytes, then install those exact
bytes at:
`/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json`.
Verify the server file SHA256 against the GitHub bytes before dispatch. Any
binding or byte mismatch is a stop-before-dispatch condition.

## Fresh pre-dispatch audit and one-shot transport

Immediately before dispatch, recheck on `lh4090-node031`:

- eight RTX4090 GPUs idle, no NVIDIA compute process, no TASK03/TASK04 run;
- V5 dispatch root/state, run, endpoint, compatibility, resource-preflight,
  and `RUN_STARTED` outputs are absent;
- V2/V3/V4 immutable evidence hashes remain unchanged;
- free space, frozen reservation `409625000000` bytes, projected free space,
  and the `1100000000000`-byte guard; do not clean assets to manufacture
  capacity;
- observe unrelated tmux/service sessions without stopping or modifying
  them.

Dispatch identity is the canonical V5 authorization SHA256. The durable
consumption boundary is exclusive-create plus fsync of
`DISPATCH_CLAIM`, not the SSH invocation. Use the fixed session
`task04_lr_low_v5_<AUTH_SHA_PREFIX>` and matching
`status/v5_dispatch/<AUTH_SHA_PREFIX>/` state.

If transport returns an error, first make an independent read-only check. If
any claim, accepted/entered marker, fixed session, matching process,
resource-preflight, `RUN_STARTED`, or run root exists, the scientific dispatch
is consumed: query only, never dispatch again. Only if every acceptance signal
is absent may the same authorization identity be retried as a transport-only
retry. Never create V6. Once `DISPATCH_CLAIM` exists, no second scientific
dispatch, resume, or retry is allowed, even if a later stage fails.

## Run closeout

Preserve runner logs, GPU telemetry, transport markers, `RUN_STARTED`, exit
status/end time, accounting/provenance/optimizer events, checkpoint/export
inventory, and endpoint evidence. Training is complete only with 10/10
successful optimizer updates, 160/160 fresh rollouts, runner success, and a
valid final-only U10 checkpoint/export. Validate export files, shard/index
consistency, hashes, config/tokenizer loading, and U10 identity without model
inference. Then create the frozen metadata-only compatibility copy and verify
weight identity. Only then run the single frozen 40-trajectory endpoint.

Seal success or accepted hard-stop evidence to GitHub `main`, reverse-fetch,
and verify every changed file. Report exact source/inventory/auth hashes,
dispatch state, resource audit, counters, export/compatibility validation,
and endpoint result. Stop after the result seal. LR-HIGH, V6, resume/retry,
extra seeds, cleanup, blind, Terminal-Bench, and all other experiments remain
unauthorized.
