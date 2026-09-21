# Formal v2.2 Endless — Interim Zero-Reward Health Audit Result

Date: 2026-09-21
Scope: the 144 canonical screening outcomes finalized at the safe pause
Protocol: `docs/93_FORMAL_V22_ZERO_REWARD_HEALTH_AUDIT.md`

## Final decision

`SCREENING_HEALTH_FAIL_POSITIVE_CONTROL_RESTART_REQUIRED`

The Formal v2.2 screening remains paused and must not resume from this audit.
The positive-control gate failed: all four model-free official-reference
replays returned a runnable verifier result but final `reward=0`, rather than
the required `reward=1`. Independently, the current screen also failed the
frozen Stage 0A.1 full-rollout action-format gate (`104/144 = 72.22%`, below
the required `80%`). These are pipeline/scaffold blockers, not an algorithm
or training result.

The audit did not discard or rewrite any canonical outcome. No remaining
screening key was sampled, and no training/evaluation work was started.

## Safe pause and resource state

- Canonical outcomes finalized: `144/768`.
- Completed ranks: `1..18`, exactly `8/8` slots for every rank.
- Next rank was never started: rank 19 and ranks 20–96 remain untouched.
- Every observed reward was `0.0`; observed distribution: `144 × 0.0`.
- The earlier rank-1/slot-1 pre-output `KeyError('engine_stop_details')` is
  retained as one historical integrity incident. Its canonical key was later
  recovered under the same frozen key/seed; the ledger contains one canonical
  row for that key and no duplicate canonical outcome.
- Screening runner PID was no longer alive after the safe stop.
- The positive-control process also exited; its four teardown checks passed.
- At the final read-only check, GPU memory was `0 MiB` on all eight GPUs and
  `/mnt/data` had `478,991,663,104` free bytes.
- No other process was stopped or modified by this audit.

## Frozen input fingerprints

The compact machine-readable result is
[`endless_v22_interim_health_audit.json`](evidence/formal_v22/endless_v22_interim_health_audit.json).

| Input | Bytes | SHA256 |
|---|---:|---|
| Boundary-A execution manifest | 546,669 | `38b463edf73847fc859494ec9e76681bfbbbdb0109e22bf8e9b4c42d65496ba4` |
| Canonical rollout ledger | 788,409 | `590518d182ffa6576e0fc670de8463f1bdb7fac9b26a2ceb7594d12198db271e` |
| Screening summary | 22,112 | `cf38a0f1f93e3dea93cdcea545455cfd0c854350b28aaab2a46c3c997f87c2a4` |
| Event ledger | 427 | `affb984f980e7c6066106e733c2ccfdc0c2dc43579239c55d74ea19de958ff1e` |
| Positive-control compact evidence | 14,473 | `533cabb917c0e25cd20dac215aaa6cf02853b4c12ead8f3fb8efa8695e44c7c1` |

The screening manifest records Qwen3-8B, dataset revision
`26ecf78458e7f756e4d06780d5fbf3dd78e91815`, thinking-on mode, `G=4096`,
`max_input_length=36608`, horizon `4`, seed formula
`42000 + (screen_rank - 1) * 8 + (slot - 1)`, and stops
`</command>` / `</action>`.

## Audit A — canonical-key and identity integrity

PASS for the sealed canonical population.

- Unique canonical keys: `144`; duplicate/noncanonical keys: `0`.
- Completed ranks and slots exactly match the manifest: `1..18 × 1..8`.
- Task ID, rank, slot, effective seed, ordered index, task-tree hash, and SIF
  SHA256 mismatches: `0`.
- Runner/model/generation/horizon/sampling configuration mismatches: `0`.
- Missing raw journals: `0`; raw-journal SHA256 mismatches: `0`.
- Raw-output hash mismatches: `0`.
- All observed ordered indices were in the post-blind training-screen window
  (`25` and above); no blind-primary or blind-alternate model call was found.
- The event ledger contains only the already-recorded pre-output rank-1/slot-1
  `engine_stop_details` incident. It was not counted as a reward-0 trajectory.

The raw journal records that expose the student-side action metadata report
`tests_exposed_to_student=false`; no `true` value was found. Two edge journals
contain only engine records without that separate action-metadata field, so
the audit does not overclaim a field value that was not written.

## Audit B — action-format and generation health

The frozen Stage 0A.1 mechanical thresholds were applied without change.

| Metric | Observed | Frozen gate | Result |
|---|---:|---:|---|
| Fully parser-valid rollouts | `104/144 = 72.22%` | `>= 80%` | **FAIL** |
| Parser-invalid turns | `49/553 = 8.86%` | `<= 20%` | PASS |
| Valid command turns | `483/553 = 87.34%` | diagnostic | — |
| Valid done turns | `21/553 = 3.80%` | diagnostic | — |
| Near-cap turns | `24/553 = 4.34%` | `<= 20%` | PASS |
| Command-timeout turns | `0/553 = 0%` | `<= 5%` | PASS |
| Unexplained lifecycle failures | `0` | `= 0` | PASS |

Other sealed generation diagnostics:

- Parser classes: `483 valid_command`, `21 valid_done`, `49 parser_invalid`.
- Finish reasons: `531 stop`, `22 length`.
- Structured stop causes: `483 </command>`, `21 </action>`, `49 missing`
  (the parser-invalid turns did not have a structured stop cause).
- Actual generated-token count: `min=11`, `mean=760.821`, `max=4096` over
  553 turns.
- `think_open` was recorded on 217 turns and `think_closed` on 520 turns;
  these instrumentation flags are not mutually exclusive partitions.

The full-rollout gate failure alone forbids resuming the current screen. It is
not evidence that the model cannot solve the tasks; it says this frozen
screening population did not meet the already-frozen action-format health
criterion.

## Audit C — horizon pressure

| Turn count | Rollouts |
|---:|---:|
| 2 | 10 |
| 3 | 3 |
| 4 | 131 |

`131/144 = 90.97%` reached the frozen four-turn boundary. Among those 131
trajectories, the final parsed action was:

- valid command: `104` (`79.39%`);
- parser-invalid: `19` (`14.50%`);
- valid done: `8` (`6.11%`).

Only `13/144` trajectories emitted a done action before the four-turn
boundary. Command-count distribution was `0:2`, `1:11`, `2:4`, `3:44`,
`4:83`. Every observed reward was zero at every trajectory length.

This is strong horizon pressure: most episodes are still producing commands
at turn four. It is diagnostic only; this audit does not authorize changing
the horizon or re-running a subset.

The deterministic slot-1 representative table is embedded in the JSON
evidence. It contains no reference-solution text.

## Audit D — environment state and reward plumbing

The sealed screening rows show:

- all `144` rows have a verifier reward field and `valid_outcome=true`;
- all `144` final verifier states are marked terminal/runnable in the retained
  rollout metadata;
- no current screening row has a command-timeout flag;
- no verifier contract exception/default-fallback event was recorded;
- command return codes were retained rather than collapsed into reward: `0`
  (`365`), `1` (`66`), `2` (`33`), `126` (`5`), `127` (`14`), and `None`
  (`70` for non-command/invalid final actions).

Thus the current ledger records verifier-produced zero outcomes rather than a
runner exception silently converted to zero. This does not make the screen
scientifically usable, because the independent positive-control gate below
failed.

## Audit E — model-free positive control

The first four training-screen tasks were run in fresh diagnostic episodes,
using the same SIF/runtime/verifier path and the official reference solution.

| Check | Result |
|---|---:|
| Tasks tested | 4 |
| Pristine verifier runnable, reward 0 | 4/4 |
| Reference solution shell return code 0 | 4/4 |
| Persistent episode / reset / teardown checks | 4/4 |
| Final verifier reward 1 | **0/4** |
| Model calls / optimizer / critic / teacher | 0 / 0 / 0 / 0 |

All four final verifier calls were runnable and wrote `reward.txt=0`. A shell
return code of zero from `solution/solve.sh` is not equivalent to a passing
verifier; the compact control evidence correctly keeps these two facts
separate. The frozen `tests/test.sh` files invoke external package/dependency
steps such as `apt`, `curl`, and `astral.sh/uv`; the compact evidence does not
retain their stdout/stderr, so this audit does not claim a more specific root
cause. Regardless of whether the cause is reference-state mismatch or that
dependency path, the required 4/4 `reward=1` gate failed.

This is the decisive fail-closed condition. Screening must not resume until a
newly reviewed protocol explains and repairs the positive-control path.

## Audit F — historical scaffold comparison

| Dimension | Current Formal v2.2 | Historical evidence |
|---|---|---|
| Model | Qwen3-8B | Qwen3-8B is recorded for Task 09/14/16 artifacts |
| Endless source | revision `26ecf784...` | Task 14 records the same revision |
| Selection | 120 model-free-qualified tasks; blind split first; 96 post-blind screen tasks | Earlier pilots used much smaller, outcome-informed pools |
| Horizon | `4` turns | Task-10 scientific screening recommendation explicitly used `max_turns=8` |
| Generation budget | `4096` | Exact Task-10/14/16 screening budget is not uniformly verified in the retained reports |
| Thinking mode | thinking-on | Not uniformly recorded in earlier pilot reports |
| Parser/action contract | canonical `<command>` / `<action>done</action>` parser | Historical reports record an equivalent Terminal action contract, but do not provide a single cross-task hash here |
| Stop strings | `</command>`, `</action>` | Earlier exact stop-string configuration is not uniformly verified |
| Screening policy | all 96 tasks × 8 rollouts, no early stop | Task 09/14 used smaller discovery/confirmation screens; Task 16 used fixed mixed-task confirmation |

The known horizon difference is material: the current screen has 90.97% of
observed trajectories reaching four turns, while the earlier Task-10 protocol
explicitly recommended eight turns for scientific Endless screening. This is
consistent with a scaffold mismatch hypothesis, but it does not override the
positive-control failure or authorize a horizon change in this audit.

## Audit G — qualitative slot-1 sanity sample

The following summaries cover slot 1 for ranks 1–16 only. They describe
student-side commands and outcomes without using or exposing reference-solution
text.

| Rank | Observation |
|---:|---|
| 1 | Plausible virtual-environment/package setup, then `done` after two turns; no horizon pressure, but the task remained unsolved. |
| 2 | Repeated directory/permission commands with mixed return codes; still issuing setup commands at turn four. |
| 3 | First action malformed, followed by repeated script construction attempts returning code 126; format and command-execution failure. |
| 4 | Plausible CSV/data-processing commands, one malformed turn, then a failing final command; incomplete correction. |
| 5 | Repeated script creation/execution with return code 0 but no terminal completion by turn four; active repetition. |
| 6 | Repeated setup commands, eventually using an unrelated `/mnt/data/ywj` path; environment/path misunderstanding at the horizon. |
| 7 | Plausible SQL/report command repeated twice, then `done` at turn three; early termination without verifier success. |
| 8 | Repeated report-writing command with successful shell returns, but still active at turn four; no observed completion. |
| 9 | Plausible log extraction command, then `done` at turn two; early partial attempt. |
| 10 | Iterative CSV transformation commands with successful returns; still refining at turn four. |
| 11 | Initial command failures, retries, and a malformed final turn; command failure plus format failure. |
| 12 | Plausible virtual-environment/YAML setup, later return-code-2 edits; active debugging at turn four. |
| 13 | Plausible localization edits repeated through all four turns; active but not verifier-complete. |
| 14 | Initial failure, malformed second turn, then a path drift to `/mnt/data/ywj`; environment misunderstanding. |
| 15 | Plausible configuration edits followed by path drift and a malformed final turn; incomplete action sequence. |
| 16 | Repeated report-directory setup, ending with path drift to `/mnt/data/ywj`; active at horizon without completion. |

The sample is compatible with a mixture of semantic near-misses, repeated
actions, path hallucinations, malformed turns, and four-turn truncation. It is
not a basis for task replacement or reward-conditioned resampling.

## Scientific counters and mandatory stop

| Counter | Value |
|---|---:|
| optimizer_updates | 0 |
| RL_training_trajectories | 0 |
| critic_calls | 0 |
| teacher_forwards | 0 |
| privileged_guideline_uses | 0 |
| blind_primary_model_calls | 0 |
| blind_alternate_model_calls | 0 |
| formal_evaluation_trajectories | 0 |

The 144 canonical outcomes, raw journals, positive-control compact evidence,
and audit JSON remain preserved. The remaining 624 screening keys were not
sampled. No task, threshold, seed, parser, horizon, or model setting was
changed as a response to the observed rewards.

Per the protocol, this report is the end of the audit. Do not resume Formal
v2.2 screening, training, critic, teacher, or blind evaluation until a
Supervisor reviews this fail-closed result and issues a new frozen task.
