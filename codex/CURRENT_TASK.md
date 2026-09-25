# CURRENT TASK — Seal Batch-2, Add Batch-3 Compatibility, Then Continue Screening

> Supervisor transition protocol:
> `docs/132_FORMAL_V23_BATCH2_SEAL_AND_BATCH3_EXPANSION.md`
>
> Protocol commit:
> `6e94ea603a28bdf837bae961a3cd787319bab36d`
>
> Master experiment protocol:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`

## Current state

Batch-2 H8 screening is complete on the server.

Expected authoritative Batch-2 result:

- canonical outcomes = 256 / 256
- target-model attempts = 256
- infra failures/retries = 0 / 0
- reward=1 = 65
- reward=0 = 191
- optimizer/critic/teacher/blind/formal evaluation = 0

Expected cumulative Formal-v2.3 after Batch-2:

- canonical outcomes = 1280
- target-model attempts = 1282
- infra failures/retries = 2 / 2
- cumulative CORE_MIXED = 36

Protocol-109 quantity passes, but native-family diversity still fails.

Known native families with >=3 CORE_MIXED:

- DATA_PROCESSING = 10
- ARCHIVE_COMPRESSION = 9
- SCRIPTING_AUTOMATION = 5
- DATABASE_OPERATIONS = 3

SYSTEM_TOOLING_OTHER does not count.

Current qualifying native-family count = 4; required = 6.

Therefore:

`FORMAL_H8_BATCH2_SEALED_BATCH3_REQUIRED`

after seal verification.

## Deterministic Batch-3 boundary

Batch-2 qualification consumed ordered indices 291..333.

Batch-3 must start strictly after:

`ordered_index 333`

Freeze prospectively:

- batch number = 3
- first screen rank = 161
- ranks = 161..192
- seeds = 71280..71535
- 32 qualified tasks
- 256 rollout keys

## Execute now

1. Seal Batch-2 from authoritative canonical/event ledgers.
2. Verify Protocol-132 expected aggregate/counters and full family join.
3. Commit/push Batch-2 result evidence.
4. Before Batch-3 qualification, add compatibility-only runner support:
   - qualification runner must explicitly pin Batch-3 boundary to >333 and
     first rank161;
   - screening runner must explicitly support Batch-3 schemas/statuses,
     ranks161..192, seeds71280..71535, and external committed canonical hash;
   - preserve Batch-0/1/2 behavior.
5. Run focused tests, py_compile, git diff --check.
6. Commit/push compatibility patch and verify main.
7. Record:
   `BATCH3_RUNNER_COMPATIBILITY_COMMITTED_AND_VERIFIED`
8. Run deterministic model-free Batch-3 qualification after ordered_index333
   until exactly 32 new RUNTIME_QUALIFIED tasks are collected.
9. Freeze Batch-3 pre-Qwen manifests:
   - ranks161..192
   - seeds71280..71535
   - unchanged family classifier
   - exact source/SIF/runtime identities
   - 256 keys
10. Commit/push and reverse-verify the freeze.
11. Only then run Batch-3 H8 screening 32x8.
12. Seal Batch-3 and recompute Protocol-109.
13. If still unmet and total screened <256, continue the next deterministic
    +32 batch automatically.
14. If all gates pass, continue Protocol-123 to:
    pool freeze -> DEV five-condition benchmark -> N selection -> formal training.

## Hard rules

Do not:

- rerun any Batch-2 canonical outcome;
- count SYSTEM_TOOLING_OTHER toward the six-native-family gate;
- choose Batch-3 candidates by family/difficulty/outcome;
- start DEV/training/blind/Terminal-Bench early;
- silently retry failed screening keys;
- change H8/model/sampling/parser/verifier/reward/seed formula.

Storage guard remains 1.1 TB.

Healthy deterministic expansion does not require another Supervisor
round-trip.
