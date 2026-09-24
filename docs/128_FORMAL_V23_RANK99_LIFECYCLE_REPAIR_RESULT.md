# Formal v2.3 Batch-1 Rank99 Lifecycle Repair Result

Date: 2026-09-25
Status: `REPAIR_AND_MODEL_FREE_REGRESSION_PASS_PENDING_GITHUB_MAIN_VERIFICATION`

Authority: incident protocol
[`docs/127_FORMAL_V23_BATCH1_RANK99_BACKGROUND_LIFECYCLE_INCIDENT.md`](127_FORMAL_V23_BATCH1_RANK99_BACKGROUND_LIFECYCLE_INCIDENT.md),
protocol commit `417b87d726bb56d18d025c8c1ae09ba1f5925547`.

This report records the diagnosis and engineering gate only. The exact
rank99/slot1 target-model retry has **not** been authorized in the event ledger
or executed. GitHub-main verification is the remaining gate before that
single retry.

## Authoritative screening state before retry

The immutable screening ledgers and preserved incident inputs still support:

| Scope | Canonical outcomes | Target-model rollout attempts | Infrastructure failures | Retries |
|---|---:|---:|---:|---:|
| Batch-1 | 16 | 17 | 1 | 0 |
| Cumulative Formal v2.3 | 784 | 786 | 2 | 1 |

Unresolved key: rank 99, slot 1, ordered index 259, task
`task_000000_f624c286`, seed `70784`. It has no canonical outcome and no
reward value. It is neither reward=0 nor an exclusion.

Diagnostic model calls, optimizer updates, critic calls, teacher forwards,
blind-evaluation trajectories, and formal-evaluation trajectories are all 0.
The diagnostic work did not alter the screening ledgers, frozen manifests,
task/SIF bytes, prompts, seeds, sampling settings, or outcomes.

## Root cause

Classification: `SHARED_RUNTIME_APPTAINER_STREAM_LIFECYCLE_GAP`.

The raw failed action was:

```text
cd /home/user && python3 /home/user/repo_api.py &> /dev/null &
```

Before repair, that exact logged shell form and a generic
`cd /home/user && sleep 300 &> /dev/null &` control both raised
`OuterLifecycleTimeoutError` under the real Apptainer SIF (15.283s and
15.243s, respectively, at the diagnostic safety cap). The simpler persistent
background controls returned normally. This localizes the hang to the
compound `cd && command` list being backgrounded while retaining Apptainer's
container-side forwarded stream, not to `repo_api.py`, a long foreground task,
or the host regular-file capture.

The adapter now redirects the **whole task shell/inner-timeout invocation**
to private stdout/stderr files inside a unique mode-0700 temporary directory
in the active instance.
After the foreground shell returns, it relays the files to Apptainer, appends
the existing timeout marker to captured stderr when applicable, removes only
those exact temporary files/directory, and returns the original exit status.
The model command bytes and background process tree are unchanged; no process
is killed to force return. Temporary output is not verifier material.

An environment observation is recorded separately: this frozen SIF has no
`sudo` executable (`command -v sudo` returned `SUDO_NOT_FOUND`). Consequently
the literal `sudo ... &` control returns quickly but does not start the
service; the no-sudo equivalent and the actual failed no-sudo `cd && ...`
command both start it and allow a next-turn HTTP 200. No sudo shim or student
command rewrite was introduced. This is not the cause of the observed outer
lifecycle timeout, whose failing command was the no-sudo compound list.

## Real-Apptainer regression

The final A–K matrix ran on the original rank99 SIF:

- SIF: 51,068,928 bytes,
  SHA256 `9ead5951d911dcac8f66cd0508f6eabed832ca60ad305e7b4a71e4191b71ba02`
- Apptainer: `1.5.3-3.el8`
- Every case returned from adapter execution and `adapter_close`.
- Every owned instance was absent after close; the global Apptainer instance
  list was empty after the matrix.
- The actual failed command returned in 0.469s; the service answered HTTP 200
  on the next turn. The generic compound-list control returned in 0.411s and
  its shell/sleep descendants remained visible in the next turn.
- Foreground stdout/stderr and exit code 7 were preserved.
- A genuine foreground timeout returned code 124 in 2.403s, retained the
  timeout marker, and the episode remained usable for a following command.
- The verifier-isolation case observed `/tests` and `/logs` absent before
  verification; its diagnostic-only synthetic verifier then ran at the
  verifier boundary.

| Case | Result |
|---|---|
| A. Exact incident command with `sudo` | Returned; no service because frozen SIF has no `sudo` |
| B. Same API command without `sudo` | Returned; next-turn GET HTTP 200 |
| C. `sudo sleep 300` control | Returned; no child because `sudo` is absent |
| D. Plain `sleep 300` | Returned; child persisted to next turn |
| E. Loopback HTTP server | Returned; next-turn HTTP 200 |
| F. Exact command from the recorded failure | Returned; next-turn GET HTTP 200 |
| G. Generic `cd && sleep ... &` control | Returned; shell and sleep persisted to next turn |
| H. Background stdout/stderr writer | Returned; writer persisted to next turn |
| I. Foreground stdout/stderr + exit 7 | Output and exit status preserved |
| J. Genuine foreground timeout | Returned code 124; timeout marker preserved; next turn usable |
| K. Verifier material isolation | Materials absent before verifier; verifier only ran at verify boundary |

Pre-repair A–E and A–G, post-repair A–G, and final post-repair A–K outputs
are retained under
`docs/evidence/formal_v23/batch_001_rank99_incident_20260924/reproducibility/`.
The three earlier copied A–E/A–G directories and the final A–K directory
were compared file-by-file to their server originals; no file was missing or
different. The earlier preliminary A–K snapshot is retained separately and
superseded by the final A–K run after the timeout-marker ordering refinement.

## Retry-safety hardening

The screening runner no longer auto-authorizes the historical rank4 retry.
Any failed key is preflighted before model/runtime setup and hard-stops unless
there is exactly one explicit, identity-matching authorization. The event
must bind the canonical hash of the original failure, task/rank/slot/seed,
one retry, no adaptive resampling, the repair commit, and repaired-adapter
SHA256. Immediately before inference the runner fsync-appends a durable
`EXACT_INFRA_RETRY_ATTEMPT_STARTED` event. A restart after that event without
a canonical outcome is fail-closed. The active authorization is not present
yet; a non-authorizing template is included in the evidence directory.

The runner also checks that an authorization's repair commit and adapter
hash match the committed repair identity and adapter loaded by the runner.

## Verification and hashes

Targeted local tests: **25 passed** across:

- `tests/test_termigen_env.py`
- `tests/test_termigen_stdio_lifecycle.py`
- `tests/test_formal_v23_batch1_screen_runner_compat.py`

`py_compile` and `git diff --check` passed.

Key SHA256 values:

| Artifact | SHA256 |
|---|---|
| Original canonical failure event | `8b3307ffb0a3fc94cfada02bb7ff6af270591960dfd86fde7e1fe118147fe4e3` |
| Repaired `termigen_env.py` | `c4aaeb1670a2c8da37ce3cfbef7e7dcaa83c4a7dd50d265453b87f1b57a75b41` |
| Retry-hardened screening runner | `1b3c79621d626288e708dd5cf6236edf1c8cc2b32935ad89c2539a86642bc2d1` |
| Final real-Apptainer A–K summary | `a519b9df4d0febe0ce042630b75c51f4afb06616e67321168201eade7f9c394b` |
| Final A–K evidence tree | `dc137a08878d771d974a4202dd859913bc84267ffebbc86678d8cc1c4acb26be` |
| Incident evidence manifest | See `docs/evidence/formal_v23/batch_001_rank99_incident_20260924/incident_reproduction_manifest.json` |

See `incident_reproduction_manifest.json` for raw-input, test, script,
reproduction-set, and tree hashes. Server SIF SHA/size remained unchanged.
After regression, Apptainer had no instances, GPUs had no material workload,
and `/mnt/data/ywj` had `1,506,511,523,840` available bytes.

## Next gated action

1. Commit/push this report, immutable incident evidence, adapter repair,
   regression tests, retry-safety patch, and the non-authorizing event
   template to GitHub `main`.
2. Fetch `main` back and verify the commit plus all changed-file/evidence
   hashes.
3. Only after that verification, append exactly one active authorization for
   rank99/slot1/task `task_000000_f624c286`/seed `70784`, with the verified
   commit and adapter hashes.
4. Execute that one same-task/same-seed retry. On success, continue from
   rank99/slot2; on another lifecycle failure, stop at
   `FORMAL_SCREEN_INFRA_BLOCKED_RANK99_SLOT1`.

No training, critic, teacher, DEV benchmark, or evaluation is authorized by
this repair result.
