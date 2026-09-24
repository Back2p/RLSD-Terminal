# CURRENT TASK — Commit Rank99 Lifecycle Repair, Verify Main, Then One Exact Retry

> Governing incident protocol:
> `docs/127_FORMAL_V23_BATCH1_RANK99_BACKGROUND_LIFECYCLE_INCIDENT.md`
>
> Protocol commit:
> `417b87d726bb56d18d025c8c1ae09ba1f5925547`
>
> Diagnostic result:
> `docs/128_FORMAL_V23_RANK99_LIFECYCLE_REPAIR_RESULT.md`

## Current state

The model-free diagnosis and runtime repair gate passed on the frozen rank99
SIF. The repair and evidence are prepared in an isolated worktree based on
`81aaf6fd3126974f317b235fd69a66a688a2e3df`; they are **not yet committed or
verified on GitHub main**.

Screening remains stopped. Authoritative counts are unchanged:

- Batch-1: 16 canonical / 17 rollout attempts / 1 infrastructure failure /
  0 retries.
- Cumulative Formal v2.3: 784 canonical / 786 rollout attempts /
  2 infrastructure failures / 1 retry.
- Unresolved: rank99 / slot1 / ordered index259 /
  `task_000000_f624c286` / seed70784; no canonical outcome and no reward.

The raw input evidence and pre-repair failure are preserved. Do not rewrite
or reclassify them.

## Confirmed engineering result

Root cause: `SHARED_RUNTIME_APPTAINER_STREAM_LIFECYCLE_GAP`. The actual failed
command was a backgrounded compound `cd && command` list retaining
Apptainer's internal forwarded stream. The runtime repair spools the complete
task shell's stdout/stderr inside the active instance before forwarding it;
it does not rewrite the student command or kill valid background processes.

Real-Apptainer tests on the unchanged rank99 SIF:

- pre-repair exact failed command and generic compound-list control both
  reproduced the outer lifecycle timeout;
- post-repair exact failed command returned and the API answered HTTP 200 on
  the next turn;
- persistent background process/service, foreground stdout/stderr/exit code,
  genuine foreground timeout, next-turn usability, verifier isolation, and
  per-instance teardown were exercised in the final A–K matrix;
- the SIF has no `sudo`. The literal sudo controls return but do not launch
  their child; no sudo shim or task-command rewrite was introduced. The
  failed rank99 action in the event ledger was the no-sudo compound command.

Targeted local tests: 25 passed. Full hashes and server output are recorded in
`docs/evidence/formal_v23/batch_001_rank99_incident_20260924/incident_reproduction_manifest.json`.

## Allowed next actions

1. From this isolated worktree, commit and push the repair, runner fail-closed
   retry protection, tests, incident report, immutable evidence, and the
   explicitly non-authorizing retry-event template to GitHub `main`.
2. Fetch `main` back and verify the resulting commit and all relevant blobs
   against the local/evidence SHA256 manifest. Do not touch the old dirty
   checkout.
3. After successful main verification, recheck the live Batch-1 ledgers and
   SIF/task identities. Append exactly one active
   `APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR` event for rank99 /
   slot1 / task `task_000000_f624c286` / seed70784. Bind it to the verified
   commit, repaired adapter SHA, and original failure-event hash.
4. Run exactly one same-task/same-seed retry with the frozen model and
   screening configuration. The runner must durably append
   `EXACT_INFRA_RETRY_ATTEMPT_STARTED` immediately before inference.
5. On success, continue from rank99/slot2. On another failure, hard-stop at
   `FORMAL_SCREEN_INFRA_BLOCKED_RANK99_SLOT1`; do not retry again.

## Prohibited

Until step 2 succeeds: no active retry authorization and no Qwen request.
At all times in this task: no resampling/replacement, no task/SIF/verifier/
prompt/parser/seed/horizon/sampling changes, no training/optimizer, critic,
teacher, DEV benchmark, blind or formal evaluation, or Terminal-Bench.
