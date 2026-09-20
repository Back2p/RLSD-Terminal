# Formal v2.2 Dataset Difficulty Calibration Audit

Date: 2026-09-20  
Status: `AUDIT_COMPLETE_WITH_HISTORICAL_EVIDENCE`  
Formal v2.2 training: `NOT_AUTHORIZED`

## Executive result

The accessible Endless-style assets do contain an RL-friendly difficulty
region, but the evidence is historical Task 10 evidence rather than a new
clean v2.2 calibration run. The 24-task Task 10 pool exactly matches the
current audit's two-stage accounting (`4` coarse rollouts, followed by `4`
additional rollouts for every `1--3/4` candidate):

| Stage A class | Tasks | Definition |
|---|---:|---|
| `HARD` | 16 | `0/4` |
| `CANDIDATE` | 6 | `1--3/4` |
| `EASY` | 2 | `4/4` |

The six candidates received the required four additional rollouts. Five
ended in the preferred `1--6/8` region and one ended at the `7/8` ceiling
boundary:

| Task | Total success |
|---|---:|
| `task_000000_4b6539fe` | `2/8` |
| `task_000000_283f8836` | `1/8` |
| `task_000000_06845958` | `3/8` |
| `task_000000_56187cec` | `5/8` |
| `task_000000_02c27199` | `2/8` |
| `task_000000_511e8746` | `7/8` (ceiling boundary) |

This is sufficient to reject the claim that the Endless task format is
intrinsically incapable of producing mixed reward. It is not sufficient to
authorize a new formal v2.2 pool: all 24 identities were already screened and
some were used by earlier formal experiments, so they are permanently
excluded from a fresh confirmatory pool.

## Track A — Endless source recovery and availability

The pinned upstream checkout is present under the user's server tree:

`/mnt/data/ywj/rlsd_terminal_runtime08/tmp/endless-terminals-upstream`

Its source commit is `99f4c74b75faacf21e53d3dc01df170902e924cb`, but the checkout
contains **zero** `task_*` directories. The historical task artifacts are
available only in project-owned server roots. The Task 10 source manifest
points to dataset revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`.

Read-only server inventory at audit time:

| Root | Task directories | Bytes |
|---|---:|---:|
| `/mnt/data/ywj/rlsd_terminal_runtime10/tasks` | 24 | 1,859,713,339 |
| `/mnt/data/ywj/formal_poc_v1/tasks` | 14 | 1,045,657,156 |
| `/mnt/data/ywj/turn_credit_pilot_v1/tasks` | 24 | 1,753,478,346 |
| `/mnt/data/ywj/rlsd_terminal_runtime09/tasks` | 12 | 884,184,389 |
| `/mnt/data/ywj/rlsd_terminal_runtime08/tasks` | 1 | 49,590,834 |

All 24 Task 10 candidates have the required local task artifacts, including
the SIF, task metadata, instruction, solution, and test files. The upstream
checkout itself is not an expandable task pool, and the previously attempted
remote dataset acquisition did not provide a fresh replayable pool. Therefore
Endless is **recoverable as a historical runtime/evidence source**, but a new
fresh Endless confirmatory pool is not currently available under the server
constraints.

The server had `491,268,096,000` free bytes at the read-only audit. No audit
process, model process, training process, or evaluation process was started;
unrelated user processes were left untouched.

## Track B — Calibration evidence

The evidence reused here is:

- candidate identities: `data/task10_candidate_manifest.jsonl`;
- aggregate rollout results: `data/task10_screen_results.jsonl`;
- protocol/context: `docs/21_TASK10_PROTOCOL_FREEZE_REPORT.md`.

For the selected 24-task manifest, the evidence contains `24 * 4 = 96`
coarse rollouts and `6 * 4 = 24` extension rollouts, for `120` rollouts in
total. The aggregate file also contains three older Task 09 rows; the
aggregation utility records and excludes those three rows instead of silently
mixing them into the 24-task distribution.

The historical screen used Qwen3-8B, seed `42`, and `max_turns=8` in the real
multi-turn Endless environment. Its exact historical runner/config is not a
new v2.2 freeze, so this audit does not claim equivalence with the later
Stage 0A.1 TermiGen scaffold (`G=4096`, dual stop strings). In particular,
the result is a dataset/runtime calibration observation, not a prediction of
the exact success rate under a future v2.2 runner.

The reusable validator is:

`scripts/aggregate_formal_v22_calibration.py`

It fail-closes on missing tasks, duplicate IDs, non-contiguous ranks, missing
Stage B extensions, inconsistent totals, and structural failures. It emits:

`docs/evidence/formal_v22/dataset_calibration_manifest.json`

The manifest records both input SHA256 values, all task-level classifications,
the three excluded historical rows, and the explicit rule that these task
identities are not eligible for future formal reuse.

## Interpretation

The observed Endless distribution is far more promising than the Formal v2.1
TermiGen screen that produced only one qualifier among 48 candidates. Under
the historical Endless screen, `5/24` tasks were in the preferred `1--6/8`
region, with one additional near-ceiling task. This supports the hypothesis
that the earlier `BLOCKED_TRAIN_POOL` result was at least partly a task-source
and scaffold calibration issue, not an algorithmic result against Hindsight
or Hierarchical Credit.

The observation has two important limitations:

1. It is not a fresh blind split. The 24 identities were already used for
   previous screening/selection and are excluded from any new confirmatory
   experiment.
2. It was collected under the historical Endless runner configuration. It
   must not be pooled numerically with the TermiGen `G=256` screen or with
   the later Stage 0A.1 `G=4096` action-format audit.

## Recommendation

`CONTINUE_ENDLESS_ONLY_IF_FRESH_SOURCE_IS_RESTORED`; otherwise calibrate a
new TermiGen pool under a separately frozen, current action-format scaffold.
Do not start v2.2 training from this report. Before any outcome-producing
experiment, freeze a new source manifest, exclusion list, runner/config
hashes, and a fresh Stage A/B calibration execution manifest.

## Integrity boundary

This audit performed no optimizer update, backward pass, critic call, teacher
forward, privileged-guideline use, or held-out evaluation. It did not modify
Formal v1, Task 14, Task 16, Formal v2.1, or Stage 0A.1 result artifacts.
