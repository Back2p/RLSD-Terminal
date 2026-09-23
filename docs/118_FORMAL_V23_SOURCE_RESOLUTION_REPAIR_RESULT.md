# Formal v2.3 H8 source-resolution repair result

Status: `FORMAL_SCREEN_SOURCE_RESOLUTION_REPAIR_PASS`

This result seals the model-free source preflight required by
`docs/117_FORMAL_V23_SOURCE_RESOLUTION_REPAIR_PROTOCOL.md`. It does not mutate
the frozen screening execution manifest and it does not resume model calls.

## Scope and preservation boundary

- Frozen pool: 96 screening identities; no task, rank, ordered index, seed, SIF,
  parser, prompt, or reward rule was changed.
- Existing canonical screening outcomes were preserved: 272 rows.
- The preflight ran before rank 35 / slot 1 and made zero target-model calls.
- The first 272 rows remain immutable. Rank 35 / slot 1 remains the first
  unresolved key, with seed `70272`.

The preflight baseline is recorded in
`docs/evidence/formal_v23/screening/source_resolution_20260923/pre_resume_baseline.json`.

## Preflight result

All 96 frozen screening tasks resolved and passed exact source-tree, metadata,
tests-subtree, and frozen SIF identity checks.

| Asset | SHA256 |
|---|---|
| Source-resolution manifest canonical hash | `def2178b27dcc6191b4b82c783af2e1991afd650339b1a28d9355ff5573923b4` |
| Source-resolution manifest file hash | `03f28acc421e1c68a269d5f68738f82426888afa63592b823469f8d30f45856f` |
| Source-resolution ledger | `58201c1f57cf4fca6b16ab1febb847c743b67f69cd1e75a072f622fff50388e7` |
| Preflight summary | `e449e088bce5ada7b402e1013752f15523acd9fe0fbf42c7a112c394d5547cf8` |

The exact source-resolution split was 43 tasks from `source_batch_01` and 53
tasks from `source_batch_02`. Resolution was selected by frozen task-tree hash,
not by reward, model output, or task difficulty.

The Phase-A historical path for some replacement tasks points into `staged/`.
Where that materialized path no longer had the frozen tree hash, the resolver
selected the exact matching source directory from `source_batch_02`; it did not
edit or synthesize any task file.

## Explicit replacement audit

The four forward-only replacements were all validated before resuming:

| Ordered index | Rank | Task | Resolved source | Frozen task-tree SHA256 |
|---:|---:|---|---|---|
| 253 | 35 | `task_000000_8d632927` | `source_batch_02` | `2bd8b61e977b5025af431cc53269774f9e38fca14f1a11e9be32928298fc1a0f` |
| 254 | 50 | `task_000000_8b547188` | `source_batch_02` | `a06f08603f0e9c7698c41f9d6b92de8d11bd5fbcf36e1191bcd3930d45d6235f` |
| 255 | 61 | `task_000000_1a0902d6` | `source_batch_02` | `8a8bb57217c5fbbb7360fc62bb4c19c66c00761100b57fe1b69b023766133427` |
| 256 | 85 | `task_000000_5c0cba8f` | `source_batch_02` | `4cb42dd6ee5251458281a8871b6bb91c8407834715fac6f4da88ccb81a4b3c2d` |

For each replacement, `instruction.md`, `environment/task.json`,
`task.toml`, tests, and the frozen SIF size/SHA256 passed. The detailed paths
and hashes are in the source-resolution manifest and ledger.

## Provenance and counters

Implementation commits:

- protocol: `79d001063e0d0577d6344e145d4912e5fddd83f9`
- source-resolution repair: `b48e910` and final multi-root fix `b97ce38`

The preflight counters are all zero for model calls, target-model reward
rollouts, optimizer updates, critic calls, teacher forwards, and formal
evaluation trajectories. No training, critic, teacher, or evaluation was
started.

The next permitted action is the first model call for rank 35 / slot 1 / seed
70272 using the newly sealed per-task source-resolution manifest. No completed
key may be rerun.
