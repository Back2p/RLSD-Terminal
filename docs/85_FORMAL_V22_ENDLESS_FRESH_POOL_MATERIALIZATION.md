# Formal v2.2 Endless Fresh Pool Materialization Audit

## Objective

Before any Hindsight vs Hierarchical Credit training, verify whether the public Endless environment source can provide a reproducible fresh Terminal RL task pool.

Current state:

- Hierarchical Credit implementation: ready
- SkyRL/Terminal runtime: validated
- Endless historical pilot: positive mechanism evidence
- Formal training: blocked by fresh task pool readiness

This task does **not** start training.

---

## Research Question

Can Endless provide enough fresh, reproducible, RL-friendly Terminal environments for formal credit assignment experiments?

Required chain:

```
Endless task source
        |
        v
Environment materialization
        |
        v
Agent rollout
        |
        v
Verifier reward
        |
        v
Training pool candidate
```

---

## Phase 1: Runtime Contract Stabilization

Before batch materialization, freeze:

- `umask 022`
- dependency acquisition strategy
- environment build procedure
- verifier execution procedure
- reset/isolation procedure

The official `astral.sh/uv` network dependency issue must not be treated as an environment failure. Use a reproducible dependency strategy and record all changes.

---

## Phase 2: Fresh Task Materialization

Select a small fixed batch first (for example 10 tasks).

For each task verify:

- task metadata exists
- environment files exist
- container/SIF build succeeds
- state initialization succeeds
- reset isolation succeeds
- verifier succeeds on known negative/positive cases where available
- teardown leaves no residue

No Qwen inference is required in this phase.

---

## Phase 3: Calibration Preparation

If materialization succeeds, prepare difficulty calibration pipeline.

Do not directly train.

Target process:

```
Fresh task pool
        |
        v
4 rollout coarse screening
        |
        +----------------+
        |                |
      hard             candidate
     0/4             1-3/4
        |                |
      discard       additional rollout
                         |
                         v
                    8 rollout estimate
```

Training candidates should have non-trivial reward variance, not all-success or all-failure behavior.

---

## Forbidden Actions

Until this audit passes:

- no optimizer step
- no GRPO training
- no critic training
- no teacher training
- no formal evaluation

---

## Deliverable

Create an evidence-backed report:

`docs/86_FORMAL_V22_ENDLESS_FRESH_POOL_RESULT.md`

including:

- source version
- task count
- materialization success rate
- verifier availability
- reproducibility status
- recommendation:
  - continue Endless
  - fallback to another environment
  - redesign task generation

Stop after producing evidence. Await review before scaling.