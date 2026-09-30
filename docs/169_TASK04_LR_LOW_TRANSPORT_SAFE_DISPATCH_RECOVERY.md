# Protocol 169 — TASK04 LR-LOW transport-safe dispatch recovery

**Status: model-free engineering authorization only.** This protocol does not
authorize a V5 authorization record, V5 runtime installation, scientific
launcher, model load, generation, optimizer update, endpoint, cleanup, or any
other experiment. The V4 slot remains retired and its evidence is immutable.

Authoritative starting `main`: `a009cbd662e24d7a81659978bb05bcae4d2f70d4`.

## Incident and objective

The V4 client invoked the frozen recovery launcher once. SSH then closed
without a client-visible result, while postchecks found no resource-preflight,
run root, `RUN_STARTED`, runner, exit record, or model activity. This was
correctly sealed as a pre-model transport/session ambiguity, not a scientific
run. The engineering defect was treating a local SSH command invocation as
the one-shot consumption event even though that does not establish whether
the remote host accepted a detached job.

Protocol 169 separates four events:

```text
client transport attempt
  → remote atomic dispatch claim (acceptance boundary)
  → fixed detached tmux session / wrapper receipt
  → future scientific launcher (not authorized here)
```

A transport failure before the remote claim/session/receipt/run evidence may
be retried as transport only. Once an exclusive remote claim or fixed remote
session exists, the dispatch is accepted and a second launcher is forbidden,
even if the client never receives the response. A failed/ambiguous accepted
dispatch is terminal for that future authorization; no automatic V6 or
scientific retry is permitted.

## Implementation contract

The Protocol169 dispatcher and wrapper are standard-library-only. Importing
or querying them must not import Torch, Ray, or vLLM. V5 scientific execution
is hard-disabled in this implementation.

For future V5 only, a session name is deterministically derived from the
canonical authorization identity:

```text
task04_lr_low_v5_<first-16-hex-of-authorization-sha256>
```

Canaries use a separate `task04_p169_canary_<identity-prefix>` namespace.
The V5 durable namespace is `status/v5_dispatch/<identity>/`; canary state is
separate under `status/protocol169_canary/<canary-id>/`. Neither canary may
write a V5 authorization or scientific output.

Remote acceptance uses an `O_EXCL` claim marker, written and fsynced on the
remote host before creating the unique tmux session. The wrapper then writes
`DISPATCH_ACCEPTED.json` and `LAUNCHER_ENTERED.json` via same-directory
temporary file, fsync, atomic hard-link publication (which cannot overwrite),
and directory fsync. The wrapper must verify the claim identity and session
before it records acceptance. A partial/ambiguous claim, marker, fixed
session, resource-preflight, `RUN_STARTED`, output root, or matching process
blocks every subsequent dispatch. Repeated requests are read-only status
queries; they never invoke a second session or launcher.

The local SSH request is not the source of truth. Remote durable state is.
`DISPATCH_CLAIM` is the acceptance point; the detached wrapper's
`DISPATCH_ACCEPTED` receipt confirms it ran. If a claim exists without the
wrapper receipt, fail closed and do not re-dispatch.

### Prepared future V5 contract (not an authorization)

The validator in `scripts/formal_v23/task04_lr_low_recovery169_contract.py`
defines a future V5-only LOW contract and rejects V1/V2/V3/V4. It requires
all of these flags to be exactly true:

```json
{
  "one_scientific_dispatch": true,
  "transport_dispatch_is_idempotent": true,
  "transport_failure_before_remote_acceptance_does_not_consume_run": true,
  "no_retry_after_remote_acceptance": true,
  "no_resume": true,
  "no_high": true,
  "fresh_initialization": true
}
```

The frozen scientific scope remains Qwen3-8B, LR `5e-7`, seed 17, H8, four
rollouts per prompt, ten optimizer updates, 160 training rollouts,
final-only U10, and the frozen 40-trajectory endpoint. This contract file
does not create a V5 authorization. A later authorization requires separate
Supervisor approval and a later protocol; this protocol explicitly stops
before it.

## Gates

### Gate A — source and regression

- Reverse-fetch the authoritative starting `main` and verify source hashes.
- Run the full pinned TASK04 model-free suite plus Protocol169 tests.
- Cover deterministic session identity; rejection of retired V1–V4;
  duplicate dispatch; existing claim/session/launcher/resource/run/process
  evidence; wrong hashes; exclusive non-overwriting markers; model-free
  imports; V5-disabled behavior; and frozen scientific config.
- Preserve the Protocol167 two-argument disk projection contract and its
  equivalence/guard tests.
- The first remote Gate A attempt on the initial 83-file transfer ran 65
  tests and had 7 errors because the bundle omitted six frozen TASK03 files
  read by the pinned TASK04 tests (resolved config, premodel manifest,
  seed map, schedule, evaluator, and trainer source). This was a package
  dependency-closure failure only: no Qwen/model/runtime was imported and no
  scientific counter changed. Preserve that attempt as a non-PASS record;
  repair by binding those exact six source files in a new inventory and use a
  separate versioned transfer root so the original attempt is not overwritten.
- Gate A runner must durably write its full result record with exclusive
  create/fsync. A failed suite is evidence, not an instruction to edit the
  old bundle in place.
- The failed attempt's complete machine-readable runner output is preserved at
  `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/task04_lr_low_recovery169_gate_a_initial_raw_output.json`
  (SHA256 `9031c26fda01b5ad0a911e67fb4d4397d15ee7d978c8f5e6cd7d7eeb85383dd0`).
  The initial 83-file inventory and Gate B scientific-invariance attestation
  are retained beside it; none is overwritten by the dependency-closure
  reseal.
- The repaired bundle adds exactly the six source-controlled TASK03 test
  inputs as `TASK03_TEST_DEPENDENCY_FILES`, binds them by file SHA256, and
  was first transferred to the isolated child root
  `/mnt/data/ywj/formal_v23_task04_transport169/reseal_11ac82_task03deps_20260930`.
  Gate D/E accept that child root only when the dispatcher and wrapper are
  regular files below the dedicated Protocol169 root. The original transfer
  root remains unchanged as evidence of the initial Gate A failure.
- Before any canary dispatch, a source review caught a stale diagnostic value
  that described tmux creation—not the already-fsynced exclusive
  `DISPATCH_CLAIM`—as the acceptance boundary. The emitted field is corrected
  to `DISPATCH_CLAIM_exclusive_fsync` and regression-tested. The earlier A/B
  passes are retained as historical records; A/B/C are rerun on the corrected
  bundle before Gate D/E.
- Current corrected-source transfer and evidence use the unique root
  `/mnt/data/ywj/formal_v23_task04_transport169/reseal_d622_claim_boundary_20260930`
  and inventory
  `task04_execution_bundle_recovery169_claim_boundary_sha256.json`. Do not
  dispatch canaries from either historical transfer root.
- The first case-1 Gate E controller waited for the later wrapper
  `DISPATCH_ACCEPTED` marker rather than the earlier acceptance-boundary
  `DISPATCH_CLAIM`. Its timed-out client was terminated locally; a fresh
  read-only remote query showed no claim, session, marker, or matching process,
  so no remote dispatch was accepted. That pre-accept transport attempt is
  recorded and does not consume the canary identity. The corrected observer
  waits for `DISPATCH_CLAIM`, also detects an early client exit, and records
  transport diagnostics before any same-identity transport retry.
  The pre-acceptance attempt and post-timeout query are preserved at
  `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/task04_lr_low_recovery169_gate_e_case1_preaccept_attempt.json`.
- Gate D is re-run on the corrected controller under the distinct canary
  identity `gate_d_normal_dispatch_claim_boundary_v2`; its output is kept in
  a separate status directory so the earlier D pass remains immutable.
- The corrected claim-observer bundle uses a new isolated child root
  `/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_claim_observer_20260930`
  and inventory `task04_execution_bundle_recovery169_claim_observer_sha256.json`.

### Gate B — bundle and scientific invariance

- Build a Git-bound Protocol169 bundle inventory without staging unrelated
  scratch files.
- Recheck the frozen recovery167 resolved config against the base config and
  its exact operational-only allowlist. Model path, LR, seed, data/seed map,
  H8, rollouts, update count, optimizer/sampling, final-only U10, and no-resume
  semantics must remain unchanged.
- The only additions are Protocol169 transport code, canary/audit evidence,
  the V5 contract schema, and operational/bundle bindings.

### Gate C — fresh live model-free host audit

On `lh4090-node031`, confirm eight idle RTX 4090s, empty NVIDIA compute list,
no TASK03/TASK04 scientific process, V2/V3/V4 evidence unchanged, all future
V5 auth/output roots absent, the Protocol167 LOW resource projection and
1.1 TB guard, and zero model-related activity. Do not clean up storage. Record
but do not stop unrelated processes or tmux sessions.

#### Gate C historical-canary audit correction

The first claim-observer bundle had already completed the original
`gate_d_normal_dispatch` canary before its later Gate C audit. That audit's
blanket requirement that the entire canary root be absent therefore rejected
the known successful, model-free history. The root is not a V5 output root.
The corrected Gate C must accept only that one historical child when all four
remote markers exactly match the already sealed Gate D record, completion
reports `execution_count=1` and `stdlib_sleep_only`, all model-related counters
are zero, and its fixed tmux session/process is absent. It must reject any
unknown child, changed/missing marker, live historical session, or any
pre-existing state for the pending Gate D v2 / Gate E canary identities. The
unrelated existing tmux session remains observed but untouched. This is an
audit-scope correction only; it does not recreate or rerun the historical
canary and does not authorize scientific execution.

The fresh corrected package is transferred under the isolated child root
`/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_gate_c_history_20260930`.
Gate C reads the sealed historical D record from that verified package, not
from a mutable checkout or an earlier transfer root.

#### Gate E pre-accept process-match correction

During Gate E case 1, the in-flight dispatch and a concurrent remote-status
query shared the same canary identity. The dispatcher process scan searched
for the raw identity substring in every process command line, so the status
query could be mistaken for the detached wrapper and cause a false
`ALREADY_ACCEPTED` before any claim was written. The observed E1 client
returned `ALREADY_ACCEPTED` with only a `matching_process` blocker and no
markers; the immediate independent server inventory found no E1 state
directory, claim, session, or wrapper process. This was pre-acceptance and did
not consume the model-free canary identity.

The regression fix must match only the exact
`task04_lr_low_recovery169_wrapper.py` argv plus its exact `--mode canary` and
`--identity-sha256` values; a `remote-status` process carrying the same hash
must not count. Model-free tests cover both commands. Preserve both completed
Gate D canaries and their marker evidence. The next fresh Gate C must accept
exactly those two sealed D records/remote marker sets, and still require the
two E identities to have no state/session. After a new bundle and A/B/C pass,
retry only the same model-free E1 transport identity because no remote
acceptance occurred, then run E2 once. Do not rerun D or any scientific path.

The corresponding isolated package root is
`/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_gate_e_process_match_20260930`.

### Gate D — normal detached canary

Using the actual SSH host and the same Protocol169 dispatcher/session/marker
code as the future transport boundary, dispatch a standard-library sleep
canary once. Verify a unique remote claim/session, accepted and entered
receipts, one completion marker with `execution_count=1`, then invoke the
same dispatch again. The second call must return existing state and must not
create a session, marker, or second execution.

### Gate E — transport-disconnect canaries

1. **Remote accepted, client disconnects:** start a detached canary while the
   remote dispatcher intentionally delays its response. After a separate SSH
   query observes remote acceptance, terminate only the local SSH client.
   Reconnect; verify accepted state survives, the canary completes once, and
   the same dispatch returns existing state only.
2. **Transport fails before acceptance:** use an SSH proxy that fails before
   remote execution. Reconnect and verify that the unique canary has no
   session, claim, process, marker, or started evidence. Resubmit that same
   model-free canary identity; it must execute exactly once, after which a
   repeated request is query-only.

This demonstrates that transport retry is distinct from scientific retry.
No model authorization, scientific launcher, model/runtime import, generation,
optimizer, critic, teacher, endpoint, or evaluation is involved.

## Evidence and stop condition

Commit the code, Protocol169/CURRENT_TASK update, bundle inventory, test output,
fresh live Gate C audit, Gate D result, and both Gate E results. Fetch the
commit back from GitHub `main` and verify each changed blob and file SHA256.
Then stop. Do not create or install V5, and do not invoke any scientific
launcher.

Report the current `main` SHA; dispatcher/wrapper hashes; full test count;
Gate D session/execution counts; each Gate E outcome; the remote acceptance
semantics; disk free/reservation/projected/guard; GPU/process state; immutable
V2/V3/V4 hashes; and all model-related counters (which must remain zero).

## Incident learning

The first divergence was at the control-plane boundary: the client recorded
that it had sent an SSH command, but there was no durable remote receipt for
whether the host had accepted it. Fix the boundary with a remote exclusive
claim and detached, queryable session; do not infer remote state from a local
socket result. The canaries deliberately exercise both sides of that
boundary, and an accepted-but-incomplete claim remains fail-closed rather
than being “repaired” by a duplicate launch.
