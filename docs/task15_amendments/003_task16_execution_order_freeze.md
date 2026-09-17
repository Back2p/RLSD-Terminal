# Task 16 execution-order freeze amendment 003

Status: FROZEN BEFORE ANY TASK-16 OPTIMIZER UPDATE

This append-only amendment freezes the six-run execution order only. It does not change any task, seed, model, estimator, schedule, optimizer, rollout, endpoint, teacher guideline, analyzer, blind-evaluation identity, or resolved configuration already frozen by amendment 002.

## Frozen run order

Run the six outcome-producing training jobs sequentially in exactly this order:

1. seed 17 — `baseline`
2. seed 17 — `hindsight`
3. seed 17 — `hierarchical`
4. seed 41 — `hierarchical`
5. seed 41 — `hindsight`
6. seed 41 — `baseline`

The second seed reverses the condition order of the first seed so that condition order is not perfectly confounded with wall-clock order. Every run starts from the same frozen original Qwen3-8B initialization and uses the already-frozen seed-specific schedule/configuration.

## Launch and cleanup boundary

Before each run:

- read-only check GPU/project-process state;
- recheck `/mnt/data` free capacity;
- require free space to remain above the frozen launch reservation needed for all still-unmaterialized semantic final exports plus scratch/headroom;
- do not alter scientific settings in response to prior run outcomes.

After a run completes five optimizer updates:

- create exactly one semantic `update_5_final/` export;
- generate its frozen metadata/hashes;
- independently validate it through the real evaluation loader/forward/minimal-generation gate;
- preserve compact training/provenance/log evidence;
- only after the semantic final export and loadability evidence pass may superseded run-local optimizer/checkpoint scratch be removed, if storage recovery is necessary.

Blind evaluation remains forbidden until all six `update_5_final` exports exist and pass the independent loadability gate.

This amendment authorizes no analysis or evaluation before those conditions are met.
