# CURRENT TASK — Pause Formal v2.2 Screening and Run Zero-Reward Health Audit

> Supervisor diagnostic authorization:
> `docs/93_FORMAL_V22_ZERO_REWARD_HEALTH_AUDIT.md`
>
> Freeze commit:
> `5e0b250fcb17db49869d7489e4d51e63522e87eb`
>
> Reason:
> at least 128 finalized Formal v2.2 Endless screening trajectories have
> produced zero positive reward. This is abnormal enough to justify an
> integrity/scaffold health audit before spending the remaining screening
> budget.
>
> This task TEMPORARILY SUPERSEDES the continue-to-768 instruction.
>
> Do NOT resume screening automatically after the audit, even if the pipeline
> appears healthy.

## Immediate action

PAUSE the current Qwen screen at the next safe canonical-key boundary.

- If a canonical key is already in progress, finish/finalize that exact key
  under the existing sealed-output integrity rules.
- Do not start another Qwen request after the pause point.
- Preserve all existing ledgers/raw outputs/rewards byte-for-byte.
- Do not resample any zero-reward trajectory.
- Shut down screening vLLM cleanly after the safe pause if appropriate.

Record the exact pause position N and use **all N finalized canonical outcomes**
for the audit.

## Execute

Read and execute exactly:

`docs/93_FORMAL_V22_ZERO_REWARD_HEALTH_AUDIT.md`

Required audit sections:

1. canonical-key / identity integrity;
2. Stage0A.1 action-format mechanical gates;
3. horizon-pressure statistics;
4. environment-state + reward-path validation;
5. 4-task model-free positive control using official reference solutions through
   the SAME screening verifier path;
6. historical Task10/14/16 vs current scaffold differences;
7. qualitative sanity review of slot-1 trajectories from screen ranks 1..16.

## Critical boundaries

No new scientific/model work is authorized beyond finishing the currently
in-flight canonical key at the safe pause.

During audit:

- Qwen/model calls = 0
- optimizer updates = 0
- RL training trajectories = 0
- critic calls = 0
- teacher forwards = 0
- privileged-guideline uses = 0
- blind-primary model calls = 0
- blind-alternate model calls = 0
- formal evaluation trajectories = 0

The model-free reference-solution positive control is authorized only in fresh
diagnostic episodes and must not alter the canonical screening ledger.

## Deliverables

Create and commit/push:

- `docs/93_FORMAL_V22_ZERO_REWARD_HEALTH_AUDIT_RESULT.md`
- `docs/evidence/formal_v22/endless_v22_interim_health_audit.json`
- deterministic helper analyzer under `scripts/` only if needed.

Emit exactly one final status:

- `SCREENING_PIPELINE_HEALTHY_REWARD_STARVED`
- `SCREENING_SCAFFOLD_MISMATCH_REVIEW_REQUIRED`
- `SCREENING_HEALTH_FAIL_INTEGRITY_RESTART_REQUIRED`
- `SCREENING_HEALTH_FAIL_ACTION_FORMAT_RESTART_REQUIRED`
- `SCREENING_HEALTH_FAIL_REWARD_PATH_RESTART_REQUIRED`
- `SCREENING_HEALTH_FAIL_POSITIVE_CONTROL_RESTART_REQUIRED`

Then STOP and wait for Supervisor review.

Do NOT resume the remaining 768-key screening automatically.
