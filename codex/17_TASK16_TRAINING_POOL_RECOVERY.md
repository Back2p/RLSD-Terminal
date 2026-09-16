# Codex Task 17 — Task16 Training-Pool Recovery Before Any Optimizer Update

## Goal

Recover the failed Task-16 pre-training data-sufficiency gate without touching the six blind primary-evaluation tasks and without starting outcome-producing training.

This task is **training-pool recovery only**. Optimizer updates must remain `0`. Primary evaluation must remain `0/144`.

Read first:

1. `docs/37_SUPERVISOR_TASK16_PRETRAINING_GATE_REVIEW.md`
2. `docs/36_TASK16_SCREENING_GATE_REVIEW.md`
3. `docs/evidence/task16/identity_manifest.json`
4. `codex/16_TASK15_HIERARCHICAL_GATING_PILOT.md`
5. shared-server safety and execution-environment policy.

## Hard invariants

- Preserve the six already-reserved blind evaluation task IDs exactly.
- Do not reward-screen, smoke-test, inspect model success, tune prompts on, or otherwise use those six tasks before final evaluation.
- Do not start any optimizer update.
- Keep `beb73e6a` excluded.
- Do not reduce the requirement from 4 training tasks/update.
- Do not replace the blind set because the first training pool was floor-heavy.
- Do not hand-craft a post-screen task to fill the missing slot.

## Phase A — Repair candidate provenance ledger

Before new task generation, reconstruct the complete ledger for every task already reward-screened in Task 16.

For each task, record:

- task_id;
- source/generation recipe;
- definition SHA256;
- container SHA256;
- verifier validity/evidence;
- screening rollout count and successes;
- screening evidence SHA256.

The currently screened IDs that must be reconciled include at least:

- `4f4cab71`
- `8f0f80f8`
- `c29fe900`
- `09214935`
- `5bc210dd`
- `08e0db8d`
- `4ab479be`
- `594653ec`

If provenance for a task cannot be reconstructed from retained artifacts, mark it `INELIGIBLE_PROVENANCE_GAP`; do not guess.

Commit the repaired ledger before proceeding to new generation.

## Phase B — Freeze one fixed training-only extension before generation

Create an append-only amendment before generating any new candidate. Freeze:

- extension salt: `task16-training-extension-v1`;
- exact source revision;
- exact generator model identity;
- exact prompt/template hash;
- exact decoding settings;
- exact extension size: **24 candidate definitions**;
- deterministic candidate order;
- one single generation recipe for the entire extension;
- no manual post-screen supplements.

The extension is training-only. It does not alter the six blind evaluation tasks.

## Phase C — Build and verifier gate

For all 24 extension candidates:

- build using the existing user-space Apptainer workflow only;
- run the same deterministic initial/reference/final verifier validity gate;
- retain exact identity/hash/provenance evidence;
- verifier-invalid candidates are excluded without model reward screening.

Do not modify a failed task definition after seeing verifier or model outcomes. A broken generated candidate is simply invalid.

## Phase D — Fixed screening and confirmation

For **every verifier-valid extension candidate**, run exactly 4 base-Qwen3-8B screening rollouts under the frozen screening settings.

Do not stop screening early after finding one mixed candidate; process the entire fixed extension to avoid an outcome-dependent stopping rule.

Discovery-mixed definition: successes in `1/4`, `2/4`, or `3/4`.

Confirmation:

- each discovery-mixed candidate receives exactly 4 additional rollouts;
- this includes the three existing discovery-mixed candidates if their provenance is eligible;
- total confirmed sample = 8 rollouts/task;
- confirmed-mixed eligibility range = **2/8 through 6/8** successes.

No candidate-specific retry beyond this fixed confirmation batch.

## Phase E — Deterministic training-task selection

After all confirmation evidence is complete, form the eligible confirmed-mixed set from:

- provenance-valid existing Task-16 discovery candidates after confirmation; and
- the fixed 24-candidate extension after confirmation.

Select the **first four** confirmed-mixed tasks in the precommitted deterministic candidate order.

If fewer than four exist, stop again with `TRAINING_POOL_RECOVERY_FAILED_NO_TRAINING`. Do not generate a second adaptive extension.

## Phase F — Pre-training freeze preparation

If four tasks are recovered, do not start training yet. Prepare and commit:

- final four-task training manifest and hashes;
- confirmation evidence;
- teacher-only guideline manifest and source/reference digests;
- analyzer updated to seeds `[17, 41]` and the frozen evaluation shape;
- exact 5-update schedules;
- resolved config hashes for all 3 arms × 2 seeds;
- deterministic execution order;
- semantic `update_5_final` export rules;
- independent final-export loadability-gate procedure;
- disk-capacity calculation covering six final exports + worst-case run scratch + evaluation scratch + safety margin.

Do not modify the initial preregistration. Use a new append-only Task-15/Task-16 amendment.

## Required output

Report either:

```text
Task16 training-pool recovery complete.
Status: READY_FOR_PRETRAINING_FREEZE / TRAINING_POOL_RECOVERY_FAILED_NO_TRAINING
Blind tasks touched: NO
Existing discovery tasks confirmed: <...>
Extension candidates: 24
Verifier-valid extension candidates: <n>
Confirmed mixed total: <n>
Selected training tasks: <4 IDs or none>
Optimizer updates: 0
Evaluation: 0/144
```

Do not start Task-16 optimizer update 1 in this task.
