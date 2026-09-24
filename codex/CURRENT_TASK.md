# CURRENT TASK — Seal Batch-0 and Continue Deterministic H8 Expansion

> Supervisor protocol:
> `docs/118_FORMAL_V23_H8_EXPANSION_PROTOCOL.md`
>
> Protocol commit:
> `197cea04f10942f81c9cf87191107ae141506f4a`

## Current Batch-0 result to seal

- 96 tasks
- 768 / 768 canonical H8 outcomes
- reward=1: 153
- reward=0: 615
- CORE_MIXED: 20
- FLOOR: 60
- HARD_RESERVE: 6
- NEAR_CEILING: 10
- target-model attempts: 769
- infrastructure failures/retries: 1 / 1
- optimizer/critic/teacher/formal eval: 0

Expected CORE_MIXED family counts to verify from the canonical ledger:

- DATA_PROCESSING = 3
- TEXT_PROCESSING = 0
- SCRIPTING_AUTOMATION = 4
- ARCHIVE_COMPRESSION = 6
- DATABASE_OPERATIONS = 1
- FILE_OPERATIONS = 0
- LOG_MANAGEMENT = 0
- SYSTEM_TOOLING_OTHER = 6

The frozen quantity/diversity target is NOT met.

## Execute

1. Seal Batch-0 result in GitHub before any new Qwen call.
2. Starting strictly after ordered_index 256, traverse the frozen clean
   universe in ascending ordered_index.
3. Model-free qualify candidates under the same r2 forward-only semantics.
4. Skip only candidate-specific qualification failures; integrity mismatch is a
   hard stop.
5. Continue forward until exactly 32 newly RUNTIME_QUALIFIED tasks are
   collected.
6. Before Qwen:
   - freeze per-task source identity/hash;
   - run source-resolution preflight;
   - assign family with the unchanged frozen classifier;
   - commit/push the batch freeze.
7. Screen the 32 tasks with H8 × 8 using global ranks 97..128 and seeds
   70768..71023.
8. Recompute cumulative quantity + diversity gates.
9. If gates remain unmet and total screened <256, continue another deterministic
   +32 batch automatically under the same rules.
10. Stop immediately when both gates are met or at the 256-candidate cap.

## Storage guard

Stop before starting another batch if free space <1.1 TB.

## Still forbidden

- formal training / optimizer
- DEV 1-update benchmark
- critic / teacher
- blind model calls
- formal evaluation
- Terminal-Bench
- H16 screening
- task-family classifier changes
- difficulty-band changes
- reward-driven candidate admission
- fourway deletion
- AgentWorld changes

When expansion stops, create/commit/push all Protocol-118 deliverables and
STOP. Do not begin training automatically.
