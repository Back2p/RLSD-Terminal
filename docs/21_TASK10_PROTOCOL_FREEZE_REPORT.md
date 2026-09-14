# Task 10 protocol/task-set freeze report

Date: 2026-09-15

## Gate result

Overall: PASS. Task 10 stopped before formal training. No baseline or RLSD
optimizer process, teacher forward, checkpoint, or formal outcome was started
in this task.

The repository was fast-forwarded to main at
`167db7dd7b90a8dda5ff101e50c6116c07661768` before execution. The mandatory
execution and shared-server safety policies were read first. All mutable server
state, task images, caches, Ray temp directories, logs, and reports were kept
under `/mnt/data/ywj/rlsd_terminal_runtime10` or other pre-existing read-only
paths in `/mnt/data/ywj`. No sudo, system configuration change, global cleanup,
or unrelated-process mutation was used. The unrelated lab process PID 1297595
was left untouched.

## Screening evidence

The deterministic Task 10 pool contains 24 additional official Endless tasks,
selected from dataset revision
`26ecf78458e7f756e4d06780d5fbf3dd78e91815` using salt `task10-v1`. All 24 task
directories contain the nine required official files. All 24 user-space
Apptainer builds passed with `--ignore-subuid --fakeroot`; all 24 reference
initial/solution/final verifier checks passed with per-process `umask 022`.
Verifier bytes were unchanged.

The Qwen3-8B discovery screen used the validated SkyRL generator on GPUs 0--1,
four stochastic rollouts per task, screen seed 42, max turns 8, and the real
multi-turn Endless environment. It produced 24 task rows and 96 rollout rows.
The six discovery mixed candidates were confirmed with four additional
rollouts each, for 24 further rows. The three original Task 09 mixed tasks were
also confirmed with four additional rollouts each. The aggregate, non-raw
evidence is in `data/task10_screen_results.jsonl`; raw conversations were not
committed.

The server-side aggregate JSON SHA256 values were recorded as discovery
`212c3d971379ef7f5b9dc92aa86bc12d3f92104de6d7a25a686ef956291783cd`, new
candidate confirmation
`10296ce577a451fd76f78a393e4ff0568491f8e5cb9af7fafe15cb985d5750c8`, and
original-task confirmation
`9150e5473448c9005fb93392ce2c83f41557a94079ce6a77fddd6846c03920e7`.

The resulting confirmed counts were:

| task | total success |
|---|---:|
| `task_000000_4b6539fe` | 2/8 |
| `task_000000_06845958` | 3/8 |
| `task_000000_56187cec` | 5/8 |
| `task_000000_02c27199` | 2/8 |
| `task_000000_283f8836` | 1/8 |
| `task_000000_511e8746` | 7/8 |
| `task_000000_0063591c` | 3/8 |
| `task_000000_009a1afa` | 6/8 |
| `task_000000_00b7d96d` | 4/8 |

The four new-pool preferred rows (`4b6539fe`, `06845958`, `56187cec`, and
`02c27199`) and the first two original rows in the declared deterministic
preference order form the six-task training set. The two new-pool boundary rows
plus four lowest-rank verifier-valid discovery-hard rows and the two
verifier-valid discovery-easy rows form the eight-task new-only held-out set.
No treatment result informed either selection.

## Frozen artifacts

- `data/task09_repro_manifest.jsonl`: original 12-task provenance and screen buckets.
- `data/task10_candidate_manifest.jsonl`: deterministic 24-task source manifest.
- `data/task10_screen_results.jsonl`: aggregate discovery/confirmation results.
- `data/formal_train_tasks.jsonl`: six training tasks.
- `data/formal_oracle_guidelines.jsonl`: six teacher-only guidelines with provenance.
- `data/formal_heldout_tasks.jsonl`: eight disjoint new-pool held-out tasks.
- `data/formal_training_schedule.json`: five-seed balanced pre-generated schedule.
- `experiments/formal_poc_v1/protocol.yaml`: resolved protocol and metrics.
- `experiments/formal_poc_v1/baseline_config.json`: baseline overlay.
- `experiments/formal_poc_v1/rlsd_config.json`: RLSD overlay.
- `scripts/analyze_formal_poc.py`: pre-outcome analysis.
- `scripts/check_formal_config_equivalence.py`: condition-diff gate.
- `scripts/generate_formal_schedule.py`: schedule generator.
- `tests/test_formal_poc_analysis.py`: synthetic analysis/schedule tests.

The analysis and config tests passed in the validated Python 3.12 environment
on the server. Local syntax compilation and `git diff --check` also passed.
The config checker reports only the declared condition differences.

## Cost estimate and handoff

The frozen schedule is 20 updates x 16 trajectories x 10 condition-seed runs,
or 3,200 training trajectories. Using the accepted Task 09 timing, the
training estimate is 56.8 GPU-hours on the 8-GPU split topology. The final
primary evaluation is 8 held-out tasks x 8 rollouts x 10 runs = 640 evaluation
trajectories; allow approximately 2--6 GPU-hours including startup and
teardown. Formal training is explicitly `NOT STARTED` and is handed off to
Task 11 only after review of this freeze.
