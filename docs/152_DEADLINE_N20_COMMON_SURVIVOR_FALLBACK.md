# Deadline Fallback Amendment — N20 Common-Survivor Controlled Pilot

Date: 2026-09-27

Status: PREAUTHORIZED FALLBACK IF EXACT N36 SIF RECOVERY FAILS

This amendment applies only if Protocol 151 Branch A/B fails to restore all 14
missing SIFs with their exact frozen SHA256 values within the 60-minute active
recovery window.

## 1. Decision

Do NOT use rebuilt-new-hash SIFs only for HINDSIGHT/HINDSIGHT_RLSD while
retaining the pre-incident N36 GRPO/PURE_RLSD endpoints as the primary
controlled comparison.

Instead run a new common-environment N20 four-arm pilot.

## 2. N20 selection

Input set:

- only the 22 TRAIN36 tasks whose ORIGINAL frozen SIF still exists and matches
  its original frozen SHA256;
- no rebuilt SIF;
- no replacement task;
- no model/reward outcome used for selection.

Select exactly 20 tasks using this deterministic rule:

1. maximize coverage of the pre-existing frozen primary-family labels among the
   22 survivors;
2. subject to that, minimize family imbalance;
3. tie-break only by the original frozen Monday pilot_task_order ascending;
4. freeze the exact N20 task IDs/order before any new model call.

Record the two excluded survivor tasks and the deterministic tie-break reason.

## 3. Training schedule

Use:

- exact Qwen3-8B fresh initialization for every arm;
- seed17;
- H8;
- same student sampling/runtime profile;
- 4 tasks/update;
- 4 rollouts/task;
- 5 updates/arm;
- 80 trajectories/arm;
- total 320 train trajectories across four arms.

Fixed arm order:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

All methods use the exact same N20 SIF/source/verifier set.

## 4. Method definitions

Do not change any scientific method definition or coefficient.

Reuse the already-passed method-gate implementation:

- GRPO
- PURE_RLSD
- HINDSIGHT
- HINDSIGHT_RLSD

HINDSIGHT/HINDSIGHT_RLSD critic path retains Protocol 147 generous context and
strict validity requirements.

## 5. Treatment of pre-incident N36 runs

The completed pre-incident:

- GRPO N36 seed17
- PURE_RLSD N36 seed17

remain preserved and may be described as completed pre-incident engineering
runs.

They are NOT to be placed in the same primary endpoint comparison table against
N20 HINDSIGHT/HINDSIGHT_RLSD.

The primary post-incident controlled result is N20 four-arm only.

## 6. Result label

Use:

PRELIMINARY_POST_INCIDENT_N20_COMMON_ENVIRONMENT_PILOT

Required caveats:

- selected after an infrastructure deletion incident, using only SIF survival
  and pre-frozen task metadata;
- single seed;
- smaller training pool than the original N36 plan;
- no blind evaluation;
- no significance claim.

## 7. Automatic execution

If exact N36 recovery fails after the Protocol-151 timebox and the N20 survivor
preflight passes, execute this fallback automatically without another
Supervisor round-trip.

Before model calls verify:

- 20/20 SIF hashes exact-original;
- 20/20 source-tree hashes;
- 20/20 model-free runtime qualification;
- zero overlap/change in task identity after freeze.

Then start the full four-arm N20 run.
