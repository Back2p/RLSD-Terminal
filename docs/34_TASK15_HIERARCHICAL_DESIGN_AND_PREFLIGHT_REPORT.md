# Task 15 — Hierarchical Combination Design and Preflight Report

Status: `PASS — DESIGN_AND_PREFLIGHT_ONLY`; no training started

Date: 2026-09-16

## Result

The frozen implementation and one bounded real engineering smoke passed. The
hierarchical path now has an executable, auditable composition:

```text
A_episode -> A_turn -> A_token
```

The combined arm uses `sign(A_turn)` for the detached teacher delta, preserves
zero-credit turns, applies token credit only inside action spans, and performs
no hidden renormalization.

## Verified locally and on the server

- Formula/sign/provenance unit tests: 14 passed in the server Python 3.12.14 venv.
- Analyzer preflight: PASS; no evaluation artifacts existed.
- Real Qwen3-8B multi-turn rollout: 4 rows, 4 turns per row.
- Mixed reward group: `[1, 1, 0, 0]`; bounded nonzero episode advantages.
- Sequential lifecycle: student rollout → critic scoring → student release;
  no simultaneous critic/student residency was required.
- Critic validity: `4/4`.
- Teacher target IDs equal student response IDs: PASS for all rows.
- Action ownership, observation zero-credit, finite tensors, zero-turn
  preservation and nontrivial turn/token variation: PASS.
- `changed_action_token_fraction`: approximately `0.488–0.594` across rows.
- Complete turn provenance: every turn records critic score, normalized z,
  transformed `A_turn`, fallback flag, token delta, raw/clipped weights,
  effective multiplier and token advantage.
- Semantic `update_0_final` helper: metadata generated with update count 0;
  loadability status intentionally remains `NOT_RUN` for this helper-only view.
- GPU state after completion: all cards at `0 MiB`; no Task15 process remained.

Detailed compact evidence is in
`docs/evidence/task15/zero_update_smoke_summary.json`. The raw smoke artifact
remains under `/mnt/data/ywj/turn_credit_pilot_v1` and is not committed.

## Data and safety boundary

The exclusion manifest excludes Formal v1, Task 13 and Task 14 task IDs. The
smoke task `task_000000_0033979a` is permanently ineligible for any later
primary evaluation; the second predeclared engineering candidate was not used.
No base-model reward screening was used to define a primary evaluation set.
All server writes were under `/mnt/data/ywj`; no sudo, system configuration,
other-user file, or other-user process was modified.

## Not yet verified / next gate

- No Task-15 training seed, update budget, or blind primary evaluation task set
  has been frozen in an approved amendment.
- No optimizer update has been run; `optimizer_updates` is verified as `0`.
- The existing SkyRL/vLLM teardown emits a caught `_model_update_group`
  attribute warning when no policy weight-update group was initialized. It did
  not invalidate the smoke, but a future training pilot must verify clean
  lifecycle teardown before outcome-producing execution.
- The analyzer and preregistration skeleton are committed before any Task-15
  evaluation artifact, as required.

This report is not an efficacy claim and does not authorize the bounded pilot.
