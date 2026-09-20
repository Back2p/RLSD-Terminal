# Formal v2.2 Endless Environment Readiness Audit

## Background

Recent task-source audit showed that Endless-style environments produced the historical positive Hierarchical Credit pilot signal, but the available historical pool cannot be reused for formal v2.2 training.

Current question:

> Does the public Endless Terminals release provide a reproducible fresh environment pool suitable for Formal v2.2 Hindsight vs Hierarchical Credit experiments?

This task is an environment readiness audit only. No training is allowed.

## Motivation

Historical Endless pilot:

- demonstrated RL-friendly difficulty distribution;
- provided positive mechanism validation signal;
- used a small subset of tasks.

However, formal experiments require:

- fresh tasks;
- reproducible environments;
- verifier availability;
- isolation from historical pilot data.

Public sources appear to contain a larger Endless Terminals release, but the local experiment environment must be audited before adoption.

## Audit Scope

### 1. Dataset Availability

Verify:

- official/public dataset source;
- number of available tasks;
- task metadata completeness;
- whether tasks contain environment assets.

Expected task assets:

- task specification;
- container definition/image;
- initial state;
- final verifier/test.

### 2. Environment Reproducibility

Verify whether a fresh task can be materialized locally/server-side:

- Docker/Apptainer compatibility;
- required dependencies;
- deterministic reset;
- verifier execution.

### 3. RL Suitability

Do not assume all tasks are training-ready.

After environment readiness is confirmed, design a separate difficulty calibration stage:

Stage A:

- 4 rollouts/task;
- classify obvious hard/easy/candidate tasks.

Stage B:

- candidate tasks receive additional rollouts;
- construct RL-friendly pool.

Target:

- non-zero reward variance;
- sufficient successful and failed trajectories.

## Forbidden Actions

This audit must not start:

- RL training;
- optimizer update;
- critic training;
- teacher scoring;
- formal evaluation.

Do not modify frozen historical evidence.

## Deliverables

Create:

- environment readiness report;
- evidence manifest;
- reproducibility status;
- recommendation:
  - continue Endless;
  - reject Endless;
  - compare with alternative environment.

Stop after audit completion and wait for supervisor review.
