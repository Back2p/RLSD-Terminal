# Task38 evidence index

- [SIF relocation forensics](SIF_RELOCATION_FORENSICS.md)
- [Storage health and D-state evidence](STORAGE_HEALTH_AND_DSTATE.md)
- [Expected/discovered inventory](EXPECTED_AND_DISCOVERED_SIF_INVENTORY.json)
- [Task37 resumption decision](TASK37_RESUME_DECISION.md)
- [Checksum helper and CPU tests](scripts/sif_identity.py), [`tests/test_task38_sif_identity.py`](../../tests/test_task38_sif_identity.py)

## Frozen/source references

- Task38 authorization: [Issue #38 comment 6410909058](https://github.com/Back2p/RLSD-Terminal/issues/38#issuecomment-6410909058)
- Task37 conditional authorization: [Issue #37 comment 6409267749](https://github.com/Back2p/RLSD-Terminal/issues/37#issuecomment-6409267749)
- Task37 prior preclaim report: [`codex/task37-matched-ac-20261026`, handoff](https://github.com/Back2p/RLSD-Terminal/tree/codex/task37-matched-ac-20261026/handoff/task37_20261026)
- Frozen primary manifest: `docs/evidence/formal_v23/phase_a/blind_primary_16.json`, SHA256 `46055d031490ecc727f39bdef630c549f8cc5f70141ab8bae85a9d610df5987b`.
- Historical clean-pool build index: `/mnt/data/ywj/formal_v23_clean_pool_qualification_20260921/evidence/builds.jsonl` (read-only, 86 rows; 16/16 primary identity tuples match).

No `VERIFIED_SIF_BINDINGS.json` is present because no current byte source passed identity verification. No binaries, task payloads, model weights, or verifier outputs were copied into this handoff.
