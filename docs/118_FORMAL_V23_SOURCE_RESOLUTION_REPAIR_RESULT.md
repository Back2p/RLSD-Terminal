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
| Source-resolution manifest canonical hash | `832d6400a366bbace614ba7a12928bb8730afeba6232e491da48339bd3c5e93e` |
| Source-resolution manifest file hash | `f4b80d35681b004c42795e3836ce4cdfb7c417c23439d029c56c1c4fdb28a98d` |
| Source-resolution ledger | `58201c1f57cf4fca6b16ab1febb847c743b67f69cd1e75a072f622fff50388e7` |
| Preflight summary | `92eadecebbf78f749cfc0f211cbcf911adf7416b2a3447e551b59a22b185c559` |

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
- source-resolution repair: `b48e910`, multi-root fix `b97ce38`, and runner-schema alias fix `02793ff`

The first post-preflight runner launch stopped during source-manifest loading
because the preflight output exposed only the protocol-facing
`frozen_task_tree_sha256` name while the runner compatibility layer also
required the equivalent `task_tree_sha256` alias. This occurred before Ray/
vLLM import and before any target-model call; the 272-row ledger and all
counters were unchanged. The alias was added in `02793ff`, the preflight was
regenerated, and the PASS hashes above are the regenerated final artifacts.

The preflight counters are all zero for model calls, target-model reward
rollouts, optimizer updates, critic calls, teacher forwards, and formal
evaluation trajectories. No training, critic, teacher, or evaluation was
started.

The next permitted action is the first model call for rank 35 / slot 1 / seed
70272 using the newly sealed per-task source-resolution manifest. No completed
key may be rerun.
