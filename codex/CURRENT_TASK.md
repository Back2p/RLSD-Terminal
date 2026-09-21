# CURRENT TASK — DEV-Only Horizon 4 vs 8 Scaffold Calibration

> Supervisor protocol:
> `docs/95_FORMAL_V22_HORIZON_4_VS_8_DEV_CALIBRATION.md`
>
> Freeze commit:
> `0b66a84d4126fa317001f01698b941f5baf997b9`
>
> Parent repair result:
> `e0d67d24a43fc3ea01de5da78ba77996a1038c68`
>
> Positive-control status:
> `POSITIVE_CONTROL_RUNTIME_REPAIRED_8_OF_8_PASS`

## Current state

The verifier/runtime path is repaired.

The previous 144 Formal-v2.2 screening outcomes remain permanently labeled:

`INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`

Do NOT resume the remaining 624 old screening keys.

The next unresolved question is whether the Formal-v2.2 interaction scaffold is
too short at horizon=4.

## Execute

Read and execute exactly:

`docs/95_FORMAL_V22_HORIZON_4_VS_8_DEV_CALIBRATION.md`

Use only these six already-exposed historical Task-10 DEV tasks:

- `task_000000_4b6539fe`
- `task_000000_283f8836`
- `task_000000_06845958`
- `task_000000_56187cec`
- `task_000000_02c27199`
- `task_000000_511e8746`

No Formal-v2.2 blind or training-screen identities may be used.

## Pre-model gate

Run model-free repaired-runtime reference positive controls on all six DEV
tasks.

Require:

- pristine reward=0;
- official reference solution final reward=1;
- reset/teardown PASS;
- 6/6 overall.

If <6/6, STOP with:

`DEV_HORIZON_DIAGNOSTIC_POSITIVE_CONTROL_FAILED`

and make zero Qwen calls.

## Paired diagnostic

If the positive-control gate passes:

- H4: max_turns=4
- H8: max_turns=8
- 6 tasks × 8 slots × 2 conditions = exactly 96 model trajectories
- paired seeds 61000..61047
- Qwen3-8B
- Thinking ON
- G=4096
- max input=36608
- context=40960
- temperature=.7
- top_p=.95
- min_p=0
- top_k=-1
- stops `</command>`, `</action>`
- same repaired dependency relay/verifier/runtime
- no adaptive resampling

Only horizon may differ.

## Required analyses

Report:

1. task-level H4 vs H8 successes/8;
2. total successes /48;
3. number of 1..6/8 mixed tasks;
4. paired 0->1 / 1->0 success transitions;
5. horizon-hit and done-before-horizon rates;
6. final action type at horizon;
7. full-rollout parser validity;
8. parser-invalid turn rate;
9. near-cap and timeout rates;
10. input/context truncation where measurable;
11. paired first-four-turn prefix diagnostic.

## Forbidden

- Formal-v2.2 screening resume;
- any blind-task model call;
- optimizer/training;
- critic;
- teacher;
- privileged guideline;
- formal evaluation;
- changing model/parser/prompt/generation settings other than horizon;
- changing DEV task membership after seeing outcomes.

## Deliverables

Create/commit/push:

- `docs/95_FORMAL_V22_HORIZON_4_VS_8_DEV_RESULT.md`
- `docs/evidence/formal_v22/endless_v22_horizon_4_vs_8_dev.json`

Allowed final statuses are defined in the protocol.

Then STOP.

Even if H8 is clearly supported, do NOT restart formal screening automatically.
Wait for Supervisor review.
