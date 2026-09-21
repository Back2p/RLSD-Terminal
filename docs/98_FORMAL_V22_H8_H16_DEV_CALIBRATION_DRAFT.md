# Formal v2.2 H8-vs-H16 DEV calibration — design draft only

Status: `DRAFT_NOT_AUTHORIZED`

This document is a design deliverable for the clean-pool rebuild. It does not
authorize model inference. It supersedes neither the current task nor any
future preregistration.

## Purpose

Measure whether the interaction envelope, rather than credit assignment,
creates artificial truncation or hides a useful mixed-reward regime. The only
factor intended to differ is the episode horizon:

- Arm H8: `max_turns = 8`
- Arm H16: `max_turns = 16`

The upstream Endless reference configuration records 16 as its configured
interaction envelope. That is a candidate envelope, not permission to copy
the upstream optimizer, advantage estimator, model path, or training setup.

## DEV identities

Use only the already-consumed DEV-only manifest:

`docs/evidence/formal_v22/meeting_108_109_clean_pool/formal_v22_dev_manifest_proposal.json`

The manifest contains 10 runtime-qualified DEV identities. The excluded
candidate-specific verifier failure is not used. These identities are
permanently excluded from any future clean formal train/eval split.

## Paired design

For each DEV task and paired rollout slot, H8 and H16 must share:

- the same Qwen3-8B initialization and model hash;
- the same prompt/action contract and chat-template hash;
- the same effective seed;
- the same sampling parameters;
- the same repaired relay-backed verifier path;
- the same SIF/task/verifier hashes;
- the same parser, stop semantics, action mask, and timeout policy.

Only `max_turns` differs. Paired seeds, rollout count, and generation budget
are deliberately left `TO_BE_FROZEN` by the Supervisor before any call.

## Required per-trajectory records

Record both raw and derived fields without replacing invalid trajectories:

- task ID, slot, effective seed, task/SIF/verifier hashes;
- horizon and actual turn count;
- success/reward and verifier return evidence;
- whether the episode hit the horizon;
- whether `done` occurred before the horizon;
- unfinished-at-limit and final action type;
- success turn index;
- parser-valid and parser-invalid turn counts;
- command timeout and lifecycle failure counts;
- generated-token counts and context/input truncation indicators;
- wall-clock time and GPU/runtime resource summary.

## Predeclared analysis

Report H8 and H16 separately and in paired form:

1. rollout success rate and task-level successes;
2. horizon-hit fraction;
3. done-before-horizon fraction;
4. unfinished-at-limit/final-action distribution;
5. success-turn distribution;
6. parser validity and parser-invalid turn rate;
7. timeout/lifecycle failure rate;
8. generated tokens, truncation, and wall-clock cost.

The calibration is useful only if the positive-control path remains valid and
neither arm has a catastrophic parser/runtime failure. A later decision rule
must be frozen before results are observed. This draft does not choose H8 or
H16 for formal training.

## Forbidden before amendment

- no H8/H16 model calls;
- no reward-based task selection;
- no blind-task calls;
- no critic, teacher, optimizer, or training;
- no change to the repaired relay, verifier, task, or sampling semantics.
