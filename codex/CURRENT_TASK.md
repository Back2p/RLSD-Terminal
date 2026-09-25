# CURRENT TASK — Seal Batch-1, Then Execute Deterministic Batch-2 Expansion

> Supervisor transition protocol:
> `docs/130_FORMAL_V23_BATCH1_SEAL_AND_BATCH2_EXPANSION.md`
>
> Protocol commit:
> `8955b0093492ab23644500c7c2ddecd2f3d78001`
>
> Master experiment protocol:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`

## Current state

Batch-1 H8 screening has completed:

- 256 / 256 canonical outcomes
- reward=1: 78
- reward=0: 178
- target-model attempts: 257
- infrastructure failures/retries: 1 / 1
- optimizer/critic/teacher/blind/formal evaluation: 0

Expected Batch-1 difficulty distribution:

- FLOOR = 13
- HARD_RESERVE = 5
- CORE_MIXED = 10
- NEAR_CEILING = 4

Expected cumulative Batch-0 + Batch-1:

- CORE_MIXED = 30
- canonical outcomes = 1024
- target-model attempts = 1026
- infrastructure failures/retries = 2 / 2

Cumulative CORE_MIXED family counts expected from the frozen manifests:

- DATA_PROCESSING = 8
- TEXT_PROCESSING = 2
- SCRIPTING_AUTOMATION = 5
- ARCHIVE_COMPRESSION = 7
- DATABASE_OPERATIONS = 2
- FILE_OPERATIONS = 0
- LOG_MANAGEMENT = 0
- SYSTEM_TOOLING_OTHER = 6

IMPORTANT:

`SYSTEM_TOOLING_OTHER` does NOT count toward the six-native-family Protocol-109
diversity gate.

Therefore only 3 native families currently have >=3 CORE_MIXED tasks:

- DATA_PROCESSING
- SCRIPTING_AUTOMATION
- ARCHIVE_COMPRESSION

Quantity 30<32 and diversity 3<6 both fail.

## Execute now

1. Seal Batch-1 from the authoritative canonical rollout + lifecycle/retry
   event ledgers.
2. Verify every expected result/counter in Protocol 130.
3. Commit/push the completed Batch-1 result and cumulative pool/counter
   evidence.
4. Record:
   `FORMAL_H8_BATCH1_SEALED_EXPANSION_REQUIRED`
5. Immediately begin Batch-2 deterministic expansion:
   - start strictly after ordered_index 290
   - traverse the frozen clean universe in ascending ordered_index
   - model-free qualify until exactly 32 new RUNTIME_QUALIFIED tasks
   - do NOT target underrepresented families
6. Freeze Batch-2 pre-Qwen identities before Qwen:
   - global ranks 129..160
   - seeds 71024..71279
   - 256 unique rollout keys
   - unchanged instruction-only family classifier
   - source/SIF/runtime hashes
7. Commit/push the Batch-2 pre-Qwen freeze to main.
8. Run Batch-2 H8 screening 32x8.
9. Seal Batch-2 and recompute cumulative Protocol-109 gates.
10. If still unmet and total screened <256, continue another deterministic +32
    batch automatically.
11. Only when Protocol-109 quantity + native-family diversity + balanced-subset
    gates pass may Protocol-123 advance to DEV benchmark.

## Hard rules

Do not:

- rerun any Batch-1 canonical outcome
- count SYSTEM_TOOLING_OTHER toward the six-native-family gate
- select Batch-2 candidates by family/difficulty/outcome
- touch blind/DEV tasks
- start DEV benchmark or training early
- resample valid reward=0 outcomes
- silently retry a new failed screening key

Existing storage guard remains 1.1 TB.

Healthy deterministic expansion does not require another Supervisor round-trip.
