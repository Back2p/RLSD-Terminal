# Protocol 170 — TASK04 LR-LOW V5 transport bridge (model-free only)

Starting authoritative `main`: `2509a0ca0a6118e2588ccc9f11107440ee08d505`.
Protocol169 transport Gates A–E are sealed and reverse-verified. This protocol
authorizes implementation and model-free validation of the bridge from that
transport state machine to a future V5 LR-LOW scientific launcher. It does not
authorize V5 scientific execution.

## Frozen scientific scope

The future LOW run remains pristine Qwen3-8B, LR `5e-7`, seed17, H8, four
rollouts per prompt, ten optimizer updates, 160 training rollouts, final-only
U10 checkpoint, frozen 40-trajectory endpoint, no resume, no critic, and no
teacher. No data, seed map, sampling, optimizer, trainer logic, task order,
endpoint, or checkpoint semantics may change.

## Authorized work

Implement a V5 operational config mechanically derived from the frozen
Recovery167 config. Its only JSON-pointer differences may be the three output
roots and the seven corresponding operational paths/labels: checkpoint,
export, project/run name, accounting, optimizer-event, and provenance paths.
Seal an exact diff and bundle inventory.

Add an independent `launch_task04_lr_low_recovery170_v5.sh`/stdlib preflight
path. It must validate the exact V5 authorization status and canonical SHA,
all binding hashes, frozen config and output roots, no-resume/final-only
semantics, collisions, fresh GPU/process state, and the shared Protocol167
resource projection `projected_free_bytes(free, ())`. It may create a run root
or exclusive `RUN_STARTED` only after every check and an enabled V5 switch.
The immutable Protocol170 switch is `V5_EXECUTION_ENABLED = False`; the real
authorization is absent. A real V5 dispatcher/launcher request must therefore
stop before writing any claim or scientific output.

Extend the Protocol169 dispatcher/wrapper to support that future V5 branch
without changing Protocol169 canary behavior. Preserve the acceptance boundary
at exclusive, fsynced `DISPATCH_CLAIM`; durable ordering remains claim,
accepted, launcher-entered, then scientific launcher. Bind authorization,
dispatcher, wrapper, launcher, fixed session, run namespace, and host. Session
identity is `task04_lr_low_v5_<AUTH_SHA_PREFIX>`. After claim, any failure is
fail-closed: no second scientific dispatch and no resume.

The only executable V5 path in this protocol is an explicit model-free fixture
path. Its synthetic V5 auth lives only in a dedicated test fixture namespace;
it must be rejected by the real authorization validator and can never be
copied to the official V5 authorization path. The fixture fake executor uses
stdlib only, writes one exclusive execution marker with `execution_count=1`,
and exits zero. A failure fixture writes its one execution marker and exits
nonzero; duplicate dispatch must still be blocked by the durable claim.
Process matching requires exact wrapper basename, `--mode v5`, and exact
identity; status-query processes must never match.

## Gates

- **A — tests:** run the full pinned server Python suite. Cover V5 contract and
  V1–V4 rejection, deterministic session, exact mode/identity process matching,
  status-query exclusion, exact output roots, scientific config invariance,
  marker order, duplicate prevention, post-accept failure blocking,
  pre-accept no-state retry, wrong auth/launcher hashes, collision/no-resume,
  and final-only U10. All tests and imports remain model-runtime-free.
- **B — bundle/config:** seal and verify the bundle. Machine-compare frozen
  Recovery167 config to V5 config; only the allowlisted operational paths and
  labels differ. Check LR, seed, H8, rollouts, updates, checkpoint steps, and
  resume exactly.
- **C — live host:** on `lh4090-node031`, verify eight idle RTX4090s, no NVIDIA
  compute or TASK03/TASK04 process, unchanged V2/V3/V4 evidence, absent real
  V5 auth/run/endpoint/compat/dispatch roots, absent fixture root before
  canaries, and projected disk free at least 1.1 TB. Do not touch
  `docker_registry_proxy_20260901` or perform cleanup.
- **D — detached bridge canary:** on the real server, use a synthetic auth in
  the isolated fixture namespace through dispatcher V5 path, exclusive claim,
  tmux, wrapper V5 path, accepted/entered markers, and stdlib fake executor.
  Exactly one session/execution; duplicate dispatch is query-only.
- **E — bridge disconnect:** run the V5 fixture through the same real detached
  path, disconnect the client after remote claim, reconnect, and verify the
  same completed state, `execution_count=1`, and duplicate dispatch blocked.
  Tests also prove a pre-accept transport failure may be retried only while no
  remote state exists, while a post-accept fake failure may not be retried.

### Marker-order evidence and filesystem timestamp resolution

Filesystem `mtime_ns` is an ordering cross-check, not a unique event sequence:
adjacent atomic marker writes may receive equal timestamps on the server
filesystem. Accept only nondecreasing marker mtimes, report every adjacent tie,
and verify the exact hash-bound dispatcher/wrapper source call order
(`DISPATCH_CLAIM` before tmux; then accepted, entered, executor, exit, complete).
Never infer reversed order from equal timestamps, and never rerun an accepted
fixture merely to obtain distinct timestamps.

## Explicit prohibitions and stop

Do not create or install `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5`; do not set
the V5 switch true; do not perform a real V5 dispatch, load Qwen, generate,
train, evaluate, create scientific outputs, launch LR-HIGH/V6, resume/retry
V2/V3/V4, or clean up files/processes. Gates A–E and evidence commit plus
GitHub reverse-fetch/hash verification are the entire authorization. Then
stop. Every model-related counter must remain zero.

Report main SHA, test count, dispatcher/wrapper/launcher/config/inventory
hashes, Gate D/E execution and duplicate-prevention evidence, disk/GPU/process
state, immutable V2/V3/V4 hashes, and zero model-related counters.
