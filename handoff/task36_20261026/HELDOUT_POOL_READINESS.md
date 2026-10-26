# Task36 — Evaluation pool readiness

## Decision summary

The frozen Phase-A pool contains a usable **prospective outcome-held-out** primary cohort: 16 tasks, with 8 frozen alternates. Metadata shows no recorded model-outcome exposure for these candidates, and the primary/alternate roles are disjoint from Task86 TRAIN10 and the previously used Step3 DEV40 by task ID, task-tree hash, and SIF hash.

This is **not strict identity-blind testing**. All 24 primary/alternate identities overlap a prior repository proposal, and the final Phase-A report also published task identities. The candidates have no recorded model scoring in the exposure ledger, but identity confidentiality cannot be restored. Treat a future result as a preregistered, outcome-held-out pilot—not as a pristine blind benchmark.

## Frozen pool metadata

Dataset: `obiwan96/endless-terminals`, revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`.

| Role | Count | Current manifest status | Recorded model/training counters | Overlap with Task86 TRAIN10 | Overlap with Step3 DEV40 |
|---|---:|---|---:|---:|---:|
| Blind primary candidate | 16 | `FROZEN_MODEL_FREE` | all zero | 0 | 0 task IDs, trees, and SIFs |
| Blind alternate reserve | 8 | `FROZEN_MODEL_FREE` | all zero | 0 | 0 task IDs, trees, and SIFs |
| Training-screen candidates | 96 | `FROZEN_MODEL_FREE` | all zero | 4 | 2 task IDs, trees, and SIFs |

The primary, alternate, and training-screen roles have no task-ID or task-tree overlap with one another. Every role has unique task IDs, task trees, and SIF hashes. The 96 training-screen rows are **not** an independent evaluation pool: they overlap both Task86 training and DEV40, and 92 rows appeared in the earlier training proposal.

## Exposure and blinding

- The current Phase-A manifests and contamination ledger record zero model calls, target-model reward rollouts, formal evaluation trajectories, optimizer updates, Teacher forwards, or Critic calls on these frozen roles; selected candidates also have no positive historical exposure flags in that ledger.
- The broader historical ledger records 18 actually screened tasks with 144 invalidated rollouts and 624 unresumed rollouts. Those historical totals are not evidence that the present 24 primary/alternate candidates were scored; the selected-candidate ledger rows show no such exposure.
- The 24 primary/alternate identities were already present in an earlier proposal. Identity-level blindness is therefore compromised even though no model outcomes are recorded. Do not inspect task descriptions, tests, or reference solutions during training/configuration work; keep evaluation content and outputs with an independent evaluator where practical.
- Phase-A qualification was model-free and froze source/task/runtime/SIF/verifier metadata. Task36 itself read only manifests, ledgers, config metadata, and the Step3 evaluation manifest; it did not open hidden tests, solutions, verifier assertions, or task descriptions.

The Step3 DEV40 manifest was fetched read-only from the R4 run and its SHA256 matched the sealed R4 report (`2f51bf2ff5cc17ba27eac5a9834395e9e3c700fa8a04ff835ce9201acb073f5c`). It has 40 slots. The primary/alternate candidate sets have zero exact task, source-tree, and SIF overlap with it.

Reproducible aggregate counts and manifest hashes are in [EVALUATION_SPLIT_PROVENANCE.json](EVALUATION_SPLIT_PROVENANCE.json). No task IDs are included in this handoff.
