# Evidence index

| Artifact | Contents |
| --- | --- |
| [`R2_PREFLIGHT_RCA.md`](R2_PREFLIGHT_RCA.md) | R2 failure boundary, reconstructed full diff, caveat, and immutable historical status. |
| [`PRECLAIM_SERIALIZATION_GATE.json`](PRECLAIM_SERIALIZATION_GATE.json) | Machine-readable CPU gate, server run, fixed Core prefix, serialization digests, and unverified boundaries. |
| [`PREMODEL_GUARD_COVERAGE.md`](PREMODEL_GUARD_COVERAGE.md) | Fixed Core checks actually exercised before inference startup, plus explicit exclusions. |
| [`CPU_SERVER_TEST_RESULT.txt`](CPU_SERVER_TEST_RESULT.txt) | Python 3.12.14 server regression command and all 24 passing test names. |
| [`evidence/R2_PREFLIGHT.json`](evidence/R2_PREFLIGHT.json) | Read-only copy of the persisted R2 preflight; SHA256 matches the server file. |
| [`SHA256SUMS.txt`](SHA256SUMS.txt) | SHA256 inventory for source, configuration, test, and handoff evidence. |
| [`../../scripts/step3_dev40_runner.py`](../../scripts/step3_dev40_runner.py) | String-key GPU inventory, strict JSON readback, and actual Core pure-prefix gate before future Claim creation. |
| [`../../tests/test_step3_dev40_runner.py`](../../tests/test_step3_dev40_runner.py) | 24 targeted positive/negative regression tests. |

## Frozen identity and status

- Branch: `codex/step3-r2-preflight-rca-20261026`
- Execution commit: `69dbd314801f2bab5b37c6a39870a11a87062881`
- R2 config SHA256: `0aefafe9474cca729894f940396e4c1a186075a3e10b69a34d63042c63b3b4e3`
- Fixed Core SHA256: `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`
- Result: `CPU_PREMODEL_GATE_PASS`; no R3 or other new run is authorized by this branch.
