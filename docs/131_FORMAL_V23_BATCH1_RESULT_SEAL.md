# Formal v2.3 H8 Batch-1 Result Seal

Date: 2026-09-25

Status: **FORMAL_H8_BATCH1_SEALED_EXPANSION_REQUIRED**

This seal is derived from the completed Batch-1 canonical server rollout ledger and lifecycle/retry event ledger. It does not rerun or alter any outcome.

## Batch-1 result

- 32 frozen tasks, ordered indices 257–290, screen ranks 97–128.
- 256/256 unique valid canonical outcomes; reward=1: **78**, reward=0: **178**.
- Difficulty: FLOOR 13; HARD_RESERVE 5; CORE_MIXED 10; NEAR_CEILING 4.
- Target-model call attempts: 257; one infrastructure/lifecycle failure and one pre-authorized exact retry. The rank 99 / slot 1 / seed 70784 retry yielded the single canonical result for that key.
- Optimizer updates, critic calls, teacher forwards, blind-evaluation trajectories, and formal-evaluation trajectories: all **0**.

The per-rank table is in [the CSV](evidence/formal_v23/screening/batch_001_expansion/batch_001_result_seal/batch1_rank_difficulty.csv); the 256 canonical keys and binary rewards are recorded in the compact key ledger. The unmodified server ledger, event ledger, summary, and resolved configuration are pinned by SHA-256 in the artifact-hash record.

## CORE_MIXED and cumulative gate

Batch-1 contributes 10 CORE_MIXED tasks: DATA_PROCESSING 5; ARCHIVE_COMPRESSION 2; TEXT_PROCESSING 1; DATABASE_OPERATIONS 1; SCRIPTING_AUTOMATION 1; FILE_OPERATIONS 0; LOG_MANAGEMENT 0; SYSTEM_TOOLING_OTHER 0.

Across Batch-0 and Batch-1 there are 30 CORE_MIXED tasks. Frozen-family counts are DATA_PROCESSING 8, TEXT_PROCESSING 2, SCRIPTING_AUTOMATION 5, ARCHIVE_COMPRESSION 7, DATABASE_OPERATIONS 2, FILE_OPERATIONS 0, LOG_MANAGEMENT 0, SYSTEM_TOOLING_OTHER 6. SYSTEM_TOOLING_OTHER does not count toward the six-native-family gate; only Data Processing, Scripting Automation, and Archive Compression currently meet the ≥3 threshold. Protocol-109 therefore remains unmet on both quantity (30/32) and diversity (3/6); balanced-subset completion is not authorized to advance.

## Cumulative counters

Batch-0 + Batch-1: 1,024 canonical outcomes; 1,026 target-model call attempts; 2 infrastructure failures and 2 exact retries. Optimizer updates, critic calls, teacher forwards, blind/formal evaluation trajectories remain zero.

## Storage and next step

At 2026-09-25T01:51:18Z, /mnt/data had 1505313263616 available bytes (1.505 TB decimal), above the 1.1 TB guard. No Formal v2.3 screening/vLLM/training process was running. An unrelated legacy AgentWorld tmux session was visible and left untouched.

Proceed with the already-authorized deterministic Batch-2 expansion only: qualify 32 new tasks in ascending frozen-universe order strictly after ordered_index 290, freeze ranks 129–160 and seeds 71024–71279, commit/verify that pre-Qwen freeze, and only then begin Batch-2 H8 screening. Do not start DEV benchmark or training until Protocol-109 gates pass.

## Evidence files

- [Batch-1 summary](evidence/formal_v23/screening/batch_001_expansion/batch_001_result_seal/batch1_summary.json)
- [Batch-1 CORE_MIXED manifest](evidence/formal_v23/screening/batch_001_expansion/batch_001_result_seal/batch1_core_mixed_manifest.json)
- [Cumulative CORE_MIXED manifest](evidence/formal_v23/screening/batch_001_expansion/batch_001_result_seal/cumulative_core_mixed_manifest.json)
- [Cumulative family counts](evidence/formal_v23/screening/batch_001_expansion/batch_001_result_seal/cumulative_family_counts.json)
- [Raw artifact hash record](evidence/formal_v23/screening/batch_001_expansion/batch_001_result_seal/batch1_artifact_hashes.json)
- [Storage snapshot](evidence/formal_v23/screening/batch_001_expansion/batch_001_result_seal/storage_snapshot.json)
