# Formal v2.3 External Verifier Blocker Triage Result

Date: 2026-09-21  
Protocol: `docs/100_FORMAL_V23_EXTERNAL_VERIFIER_BLOCKER_TRIAGE.md`  
Protocol commit: `845a3650a971b840b2b6589540f82931308a6f04`

## Result

```yaml
status: TRIAGE_COMPLETE_STOP
classification: SHARED_RUNTIME_RELAY_OMISSION
ordered_index: 218
task_id: task_000000_cfe02312
role: TRAINING_SCREEN_PROPOSAL
```

The Phase A runner remains stopped. Ordered index 219 and later were not
started. No repair, requalification, Qwen inference, screening, training,
critic, teacher, or evaluation was started by this triage.

## State at the stop

The append-only Phase A ledger contained 86 rows:

- 82 `RUNTIME_QUALIFIED`;
- 3 candidate-specific `RUNTIME_QUALIFICATION_FAILED` rows;
- 1 `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY` row at index 218.

The following counters remained zero:

```yaml
model_calls: 0
target_model_reward_rollouts: 0
optimizer_updates: 0
critic_calls: 0
teacher_forwards: 0
formal_evaluation_trajectories: 0
```

## Identity and artifact evidence

The canonical source is:

`/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_02/task_000000_cfe02312`

The staged runtime input is:

`/mnt/data/ywj/formal_v22_endless_scale_v22/staged/task_000000_cfe02312`

Recorded identity evidence:

| Artifact | Evidence |
|---|---|
| canonical source tree SHA256 | `bb87f4c53824dbb800ea381efa50ea14161495125f95ba013000dd81f41a74d9` |
| staged tree SHA256, using the Phase-A runner's tree hash function | `180ca7b5b6c125acf339aac54fd3482aaa90109384f7de00dbace6628a542edd` |
| SIF bytes | `49,569,792` |
| SIF SHA256 | `daa12265794caf96e348f9da65978dffff99102648f5a7f0bb2a9bf46de65467` |
| source commit supplied to qualifier | `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| dataset revision | `26ecf78458e7f756e4d06780d5fbf3dd78e91815` |
| `task.toml` SHA256 | `5e8c77884777068ff42eeac6cccbaa5336c212e92137649eecc38f31dcd11d6d` |
| `tests/test.sh` SHA256 | `52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298` |
| `tests/test_final_state.py` SHA256 | `291b8a6be84f26265ab433d686583faa698135abbd715ce38aebf5a86b972191` |
| `solution/solve.sh` SHA256 | `69d439c25c4e7c3a35ed3b25f3f7f5e296db896b38eb0975b56438ea04808ed5` |
| `environment/container.def` SHA256 | `09dd76ad0a9eb402a74f742b1892a836fce6fcf0d9c88de6f188c19e5b2be0a1` |
| `environment/Dockerfile` SHA256 | `487ae4b586660c46285ce88e38711ce9287470d9ba455bc272015c895ad4d207` |

The staged tree is intentionally a flattened runtime copy with staging
metadata and the base SIF. The canonical source hash above is the hash used by
the frozen Phase-A runner; no canonical task source was modified.

## Failure boundary

The task-specific lifecycle before final verification was healthy:

- SIF build: `BUILD_PASS`;
- initial state: `PASS`;
- student isolation: `PASS`;
- persistent episode: `PASS`;
- pristine verifier: runnable, reward `0.0`;
- official reference solution: return code `0`, `PASS`;
- reset isolation: `PASS`;
- teardown: `PASS`.

The first failing boundary was the final verifier:

```yaml
status: DEPENDENCY_TRANSPORT_BLOCKED
error_type: VerifierContractError
error: verifier command timed out
qualifier_returncode: 2
```

The verifier wrapper is the canonical `tests/test.sh`. Its relevant sequence
is:

```bash
apt-get update
apt-get install -y curl
curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh
source "$HOME/.local/bin/env"
uvx --python 3.12 --with pytest==8.4.1 pytest /tests/test_final_state.py -v
```

The task declares `verifier.timeout_sec = 300.0` in `task.toml`, while the
current shared qualifier invocation uses its fixed default
`--verifier-timeout 240.0`. Thus the current runtime both depends on a live
APT transport during verification and gives it a shorter timeout than the
canonical task declaration.

## Relay and image inspection

The SIF does not contain `curl`; a read-only SIF inspection found `apt-get`
and `python3`, but no `curl` executable. The project-owned relay contains:

- a user-space `curl` wrapper at `/root/.local/bin/curl` that only handles
  the exact frozen Astral installer URL;
- project-owned `uv`, `uvx`, and `uvx-real` binaries;
- an `env` helper that prepends `/root/.local/bin` to `PATH`;
- a populated `uv_cache`;
- an `apt_archives` directory containing only `lock` and `partial`, with no
  cached `curl` package or APT index mirror.

The user-space `curl` wrapper does not intercept or satisfy the preceding
`apt-get update` and `apt-get install -y curl` operations. Those operations
still require the container's external Ubuntu APT route. The observed timeout
is therefore attributable to the shared verifier dependency path and its
timeout contract, not to a unique dependency declared by task 218.

## Sharedness check

The exact `tests/test.sh` hash
`52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298`
appeared in all 85 rows before index 218 (82 qualified and 3
candidate-specific failures), and is also the hash of task 218. All 86 rows
used the same dependency strategy:

`project_owned_uv_relay_and_writable_apt_cache`

This establishes that the failing verifier transport path is shared across
the already processed panel. It is not evidence of a task-unique external
service. The 82 successful rows are useful historical observations under the
current runtime; they are not silently invalidated by this triage. However,
any shared relay or timeout repair changes the qualification runtime, so the
final clean-pool manifest must not mix pre-repair and post-repair evidence.

## Classification

```yaml
classification: SHARED_RUNTIME_RELAY_OMISSION
```

Rationale:

1. The canonical task and verifier are internally coherent: build, pristine
   verifier, reference replay, reset, and teardown all reached their expected
   contracts.
2. The first failure is the verifier's runtime dependency path.
3. The same verifier script and dependency strategy are present across the
   earlier panel.
4. The current relay covers Astral/uv user-space artifacts but does not cover
   the verifier's APT update/package-install path.
5. The qualifier also fails to honor the task-declared 300-second verifier
   timeout, which is a shared runner/runtime contract issue.

## Impact on existing evidence

The 82 earlier `RUNTIME_QUALIFIED` rows remain valid as historical
model-free observations under the exact runtime that produced them. No model
or reward screening contamination occurred. They must nevertheless be
requalified before final manifest freeze if the shared relay or verifier
timeout contract is repaired, because the repaired runtime would be a new
qualification environment.

The minimum clean requalification plan is:

1. Freeze one repaired relay/runtime version and its hashes.
2. Add a model-free positive control that exercises the canonical verifier
   dependency path before resuming the ordered stream.
3. Requalify the previously qualified panel under that same repaired runtime;
   at minimum this includes all 82 `RUNTIME_QUALIFIED` rows, with the
   Supervisor deciding whether the three earlier task-specific failures are
   also replayed for a complete panel ledger.
4. Only after the requalification ledger is consistent may the Supervisor
   authorize deterministic continuation at index 219.

No task source, verifier script, reward definition, or canonical SIF was
modified in this triage. No task-local accommodation is proposed.

## Next action

`STOP_FOR_SUPERVISOR_REVIEW`

The next action requires an append-only Supervisor amendment authorizing a
shared relay/runtime repair and a single-runtime requalification plan. Until
that amendment exists, index 218 remains unresolved and index 219+ remain
untouched.

