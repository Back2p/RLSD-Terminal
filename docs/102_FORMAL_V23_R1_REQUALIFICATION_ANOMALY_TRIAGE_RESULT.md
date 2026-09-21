# Formal v2.3 r1 Requalification Anomaly Triage Result

Date: 2026-09-22  
Status: **R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED**  
Decision: **STOP_PHASE_A_NO_219_PLUS**

## Scope and boundary

This report closes the anomaly-triage task defined by protocol commit `f95b4b25065a508a4e93d0dc60d5a54cbf1ef291` and `codex/CURRENT_TASK.md` commit `8b0b406b39f45f962bdf99777da92d0573f0d9d4`.

The stopped r1 replay covered ordered indices through 218 only. It was not resumed after the anomaly was found. No task replacement, Qwen screening, H8/H16 calibration, critic, teacher, optimizer update, formal evaluation, deletion, or process termination was performed by this triage.

## Stopped replay snapshot

The r1 replay contains 86 rows under one repaired runtime/relay pair:

| Outcome | Count |
|---|---:|
| `RUNTIME_QUALIFIED` | 81 |
| `RUNTIME_QUALIFICATION_FAILED` | 3 |
| `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY` | 2 |
| Total | 86 |

The two blockers were the original blind identities at ordered indices 137 and 151:

- `task_000000_bd9b4fcf` — index 137
- `task_000000_ae44ef80` — index 151

The three non-blocking failure rows were indices 191, 206, and 217. Ordered index 219 and later were not started.

Runtime identity was uniform across the replay:

- runtime: `formal-v23-qualification-runtime-20260921-r1`
- runtime manifest SHA256: `5da21e4d5933166752d907dfab5044e9b725544006cdef2955332241d33f0fce`
- relay: `formal-v23-shared-runtime-repair-20260921-r1`
- relay manifest SHA256: `7bc2133dcc5e388ef10d5b0556ee6ba5886966818ff450a385e0bffd30e8f436`
- replay ledger SHA256: `c6a8d4436164ea97fd45fe32cf6c8861ccf34cce865b65eba6eabe7f0721cf78`

## Fixed blocker reprobes

Each original blocker received exactly three fresh, identical, model-free r1 repetitions. All six repetitions returned `RUNTIME_QUALIFIED`:

| Task | Original replay | Reprobe 1 | Reprobe 2 | Reprobe 3 | Classification |
|---|---|---|---|---|---|
| `task_000000_bd9b4fcf` | blocked | qualified | qualified | qualified | `3_OF_3_PASS_TRANSIENT_REPLAY_NOT_PROVEN` |
| `task_000000_ae44ef80` | blocked | qualified | qualified | qualified | `3_OF_3_PASS_TRANSIENT_REPLAY_NOT_PROVEN` |

This does not justify silently changing the original replay rows to PASS. It means the original blocker was not reproduced under the same recorded r1 identity, so r1 determinism is not established. The correct aggregate result is therefore `R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED`, and Phase A cannot freeze.

The blocker diagnostics also confirmed the repaired apt/curl/uv relay was actually selected in the diagnostic episodes. The diagnostic evidence is not used to overwrite the original six-repetition ledger.

## Three replay failures

The three failures were each reproduced once with a targeted, model-free diagnostic episode. Their pre-repair and r1 outcomes agree, so they are stable task-specific exclusions rather than evidence for a new shared-runtime repair.

| Index | Task | Classification | Evidence |
|---:|---|---|---|
| 191 | `task_000000_17347837` | `STABLE_TASK_SPECIFIC_FAILURE` | Reference solution exits 127 because `file` is absent; final verifier nevertheless reaches reward 1.0. The same reference-solution failure appears pre-repair and under r1. |
| 206 | `task_000000_8ee6f46a` | `STABLE_TASK_SPECIFIC_FAILURE` | Reference solution exits 0, but creates the two extracted files with mode `0664`; the verifier rejects group/other write bits. Archive and validation-log checks pass. Pre-repair and r1 both yield reward 0.0. |
| 217 | `task_000000_da7d6415` | `STABLE_TASK_SPECIFIC_FAILURE` | The solution snapshots `/usr/local/bin/pip` / Python 3.10 packages, while the verifier compares against its uv Python 3.12 environment (`pytest==8.4.1` versus the saved `pytest==9.1.1` plus extra packages). Pre-repair and r1 both yield reward 0.0. |

These rows may be treated as deterministic candidate-specific exclusions only after a future protocol explicitly permits replacement. They do not authorize continuing this stopped run.

## Accounting and safety checks

All counters remain zero:

```yaml
model_calls: 0
target_model_reward_rollouts: 0
optimizer_updates: 0
critic_calls: 0
teacher_forwards: 0
formal_evaluation_trajectories: 0
ordered_index_219_plus_started: false
```

At closeout, GPU utilization was effectively idle, the triage runner had exited, and the server retained approximately 471.47 GB free on `/mnt/data`. Existing unrelated Apptainer processes were not terminated. No files were deleted.

## Final interpretation

The evidence supports a narrow conclusion:

1. The r1 repair fixed the previously observed blocker for both affected tasks in the six fixed reprobes.
2. The same r1 identity did not reproduce the original replay blocker, so the qualification path is not yet deterministic enough to freeze.
3. The other three failures are stable task-specific reference/verifier contract failures.
4. The correct next state is **not** `TASK_SPECIFIC_EXCLUSIONS_ONLY`; it is `R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED`.

Phase A remains paused. No 219+ continuation, replacement, H8/H16 calibration, screening, or training is authorized by this result.

## Evidence index

Compact evidence is stored in [`docs/evidence/formal_v23/r1_anomaly_triage/`](evidence/formal_v23/r1_anomaly_triage/):

- [`aggregate_triage_final.json`](evidence/formal_v23/r1_anomaly_triage/aggregate_triage_final.json) — final aggregate decision.
- [`failure_classification.json`](evidence/formal_v23/r1_anomaly_triage/failure_classification.json) — pre/r1 comparison and three failure classifications.
- [`stopped_replay_snapshot.json`](evidence/formal_v23/r1_anomaly_triage/stopped_replay_snapshot.json) — compact 86-row stopped-state snapshot.
- [`blocker_reprobes.jsonl`](evidence/formal_v23/r1_anomaly_triage/blocker_reprobes.jsonl) and [`blocker_reprobe_summary.json`](evidence/formal_v23/r1_anomaly_triage/blocker_reprobe_summary.json) — six fixed repetitions.
- [`blocker_diagnostics.json`](evidence/formal_v23/r1_anomaly_triage/blocker_diagnostics.json) — relay/path and verifier diagnostics.
- [`failure_diagnostics.json`](evidence/formal_v23/r1_anomaly_triage/failure_diagnostics.json) — targeted diagnostics for indices 191, 206, and 217.
- [`aggregate_triage_preliminary.json`](evidence/formal_v23/r1_anomaly_triage/aggregate_triage_preliminary.json) — preserved preliminary aggregate before final failure classification.

Files deleted: none.  
Training/evaluation started: no.
