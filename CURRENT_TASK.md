# CURRENT_TASK

## Formal v2.2 Terminal RL Dataset Difficulty Calibration Audit

Status: IN_PROGRESS

## Objective

Before formal Hindsight vs Hierarchical Credit training, verify whether available Terminal Agent task distributions provide sufficient RL learning signal.

Current evidence:
- Formal v2.1 TermiGen screening produced only 1 qualifier among 48 candidates.
- This does not distinguish algorithm limitation from task difficulty mismatch.
- No training should start before task pool suitability is verified.

## Scope

### Track A: Recover and audit previous Endless-style environment

Investigate whether the environment used for Task14/Task16 mechanism validation can be expanded.

Check:
- dataset source
- total available tasks
- local/server cache availability
- HuggingFace download feasibility
- environment completeness
- verifier availability
- reproducibility

### Track B: Task difficulty calibration pipeline

Design a reusable calibration pipeline for Terminal RL datasets.

## Calibration Protocol

### Stage A: Coarse screening

For all candidate tasks:
- run 4 rollouts/task
- record success count, reward, failure reason, trajectory length, turn count

Classify:
- Easy: 4/4 success
- Candidate: 1-3/4 success
- Hard: 0/4 success

### Stage B: Candidate qualification

For Candidate tasks only:
- run 4 additional rollouts
- total 8 rollouts/task

Estimate:
- success rate
- training suitability

Preferred RL training region:
- approximately 1/8 to 6/8 successful trajectories

## Deliverables

Create:
- docs/80_FORMAL_V22_DATASET_DIFFICULTY_CALIBRATION.md
- docs/evidence/formal_v22/dataset_calibration_manifest.json

Report:
- dataset comparison
- task difficulty distribution
- recommendation: continue Endless / calibrate TermiGen / evaluate other dataset

## Restrictions

Do not start:
- training
- optimizer step
- critic
- teacher optimization
- evaluation

Do not modify frozen experiment results.
