# Task36 evidence index

All Task36 analysis was metadata-only except the explicitly authorized R0 file preservation. No hidden task descriptions, solution files, verifier assertions, model calls, training, evaluation, or Claim were used.

## Delivered

- [R0 live preservation result](R0_LIVE_PRESERVATION_RESULT.md)
- [R0 byte identity manifest](R0_BYTE_IDENTITY_MANIFEST.json)
- [R0 historical identity verdict](R0_HISTORICAL_IDENTITY_VERDICT.md)
- [Held-out pool readiness](HELDOUT_POOL_READINESS.md)
- [Evaluation split provenance](EVALUATION_SPLIT_PROVENANCE.json)
- [Next experiment GO/NO-GO](NEXT_EXPERIMENT_GO_NO_GO.md)
- Read-only implementation: [`scripts/preserve_task36_r0.py`](../../scripts/preserve_task36_r0.py), [`scripts/audit_task36_heldout_pool.py`](../../scripts/audit_task36_heldout_pool.py)
- Tests: [`tests/test_task36_preserve_r0.py`](../../tests/test_task36_preserve_r0.py), [`tests/test_task36_heldout_pool.py`](../../tests/test_task36_heldout_pool.py)
- [CPU validation log](CPU_VALIDATION.log)

Implementation SHA256: `preserve_task36_r0.py` `85dbbf10dc6d7d5b3463b920102d45dde08fdac9f2d5a270ccccb008edcc9b6c`; `audit_task36_heldout_pool.py` `b6137977b500601fa1c84d7134f3de8372220d636b11ae3d4c04ec030e1f8c22`.

## Source evidence

| Evidence | Path | SHA256 / identity |
|---|---|---|
| Task117 merge receipt | `handoff/task35_20261026/evidence/raw/TASK117_MERGE_RECEIPT.json` | `09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9`; merge tree `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` |
| v12 resolved config | `handoff/task35_20261026/evidence/raw/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json` | `06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b` |
| Current R0 snapshot manifest | `handoff/task36_20261026/R0_BYTE_IDENTITY_MANIFEST.json` | `d724c0daa2a843e4a17e5ef3a41c55a04fc218b9448c47e9ab45463522b86ecd` |
| Phase-A blind-primary manifest | `docs/evidence/formal_v23/phase_a/blind_primary_16.json` | `46055d031490ecc727f39bdef630c549f8cc5f70141ab8bae85a9d610df5987b` |
| Phase-A blind-alternate manifest | `docs/evidence/formal_v23/phase_a/blind_alternate_8.json` | `2d063ac4a6e70503d383777e92e5480d11ab7dbdc219b90b511561f4ad48447e` |
| Phase-A training-screen manifest | `docs/evidence/formal_v23/phase_a/training_screen_96.json` | `549919ed5666810c6f763b0e5de122e739d6952b7cd88741b1cbda4c02b823c3` |
| v22 contamination ledger | `docs/evidence/formal_v22/meeting_108_109_clean_pool/formal_v22_clean_pool_provenance_contamination_ledger.json` | `754dd9d039b4e49c8dea57eff91ecef8c9942c9369b4c7ae40a7a3d8d912ac28` |
| v22 prior blind proposal | `docs/evidence/formal_v22/meeting_108_109_clean_pool/formal_v22_blind_manifest_proposal.json` | `648ad93ead27bd846792441ca7c784faacb22e3a853d7aa1ac65df320a469c2a` |
| v22 prior training proposal | `docs/evidence/formal_v22/meeting_108_109_clean_pool/formal_v22_training_manifest_proposal.json` | `24962d2f6a036d3acb88a37b7a9fa3cc867e8ff72ab8af0ec4c801f9dfe6932d` |
| v22 prior DEV proposal | `docs/evidence/formal_v22/meeting_108_109_clean_pool/formal_v22_dev_manifest_proposal.json` | `4b5a2af0bf5a5802b549624b985d38a1568944d364b868ae983d5dfdda051933` |
| Step3 R4 DEV40 manifest | Server R4 `status/STEP3_DEV40_MANIFEST.json` | `2f51bf2ff5cc17ba27eac5a9834395e9e3c700fa8a04ff835ce9201acb073f5c`; verified against sealed report |

## Execution boundary

The only remote write was the new authorized snapshot at `/mnt/data/ywj/task36_r0_preservation_20261026/`. The source `/dev/shm/rlsd_task117_rebuild`, historical runs, model checkpoints, evaluation manifests, and prior Claims were not modified. The copied model weights remain on the server and are not in this repository.
