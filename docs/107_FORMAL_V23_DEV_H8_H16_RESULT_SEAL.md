# Formal v2.3 — DEV H8/H16 Result Seal Only

Date: 2026-09-22

## Reported completed state

Execution reports:

- 160/160 canonical DEV trajectories complete
- H8 success = 27/80
- H16 success = 29/80
- current diagnostic status = `DEV_HORIZON_INCONCLUSIVE`
- DEV positive control = 10/10 PASS
- one H16 conversation-context-limit record
- optimizer/critic/teacher/formal evaluation = 0
- formal 120-task pool untouched
- formal training-screen untouched
- GPU released
- runner stopped
- progress monitor removed/stopped

The completed result artifacts are not yet visible on GitHub main.

## Supervisor decision

Do NOT rerun any rollout.

Do NOT restart H8/H16.

The only authorized action is to seal and push the already-completed evidence.

## Required deliverables

Using existing server artifacts only, create/commit/push:

1. `docs/106_FORMAL_V23_DEV_H8_H16_RESULT.md`
2. `docs/evidence/formal_v23/dev_h8_h16/positive_control.json`
3. `docs/evidence/formal_v23/dev_h8_h16/rollouts.jsonl`
4. `docs/evidence/formal_v23/dev_h8_h16/summary.json`
5. model identity evidence
6. resolved generation config
7. process/runtime preflight evidence
8. any existing analysis output used to derive the diagnostic status
9. preserved startup-failure evidence for the two pre-model-call failed launches

## Required consistency checks

Without recomputation or model rerun, verify:

- exactly 160 canonical rollout rows;
- exactly 80 H8 and 80 H16;
- paired task/slot/seed coverage is complete;
- seeds are exactly 62000..62079 once per horizon;
- H8 success count = 27;
- H16 success count = 29;
- positive control = 10/10 PASS;
- formal-pool model calls = 0;
- training-screen model calls = 0;
- optimizer/critic/teacher/formal-eval counters = 0;
- the two failed startup attempts produced zero canonical model trajectories;
- the single context-limit record is identified by task/slot/seed/horizon and preserved unchanged;
- no reward-based retries or adaptive resampling occurred.

## Context-limit record

For the single H16 conversation-context-limit event, record:

- task_id
- slot
- seed
- turn count
- generated-token total
- input/context token length if available
- whether the event was before or at max_turns
- whether the rollout row remained a valid sealed target-model outcome
- reward
- parser/runtime status
- whether it is counted as truncation/context-pressure in the summary

Do not rerun or replace this trajectory.

## Allowed seal status

If consistency checks pass:

`DEV_H8_H16_RESULT_SEALED`

Otherwise:

`DEV_H8_H16_RESULT_SEAL_INCONSISTENT`

Then STOP.

This task does not authorize formal difficulty screening, horizon freeze, training, or evaluation.
