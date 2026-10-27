# Task39 replacement pool progress

Date: 2026-10-27 (Asia/Shanghai)

Status: `REPLACEMENT_POOL_CODE_READY / IDENTITY_CROSSCHECK_BLOCKED / EVAL_CLAIM_NOT_CREATED`

## Supervisor protocol

Issue #39 comment `6428370184` quarantines the answer-exposed original primary16. The replacement must be drawn from the frozen 96-row `TRAINING_SCREEN` universe only after ID, source-tree SHA256, and prior-SIF SHA256 cross-checks against the frozen Task86 TRAIN10, old Step3 DEV40, and quarantined primary16 identities. Any recorded outcome exposure excludes a candidate. The prescribed hash ranking must select the first 16 only after the clean universe is confirmed at 90. No task solution, hidden test, verifier, rollout, or model output may be read during construction.

## Local metadata-only work completed

- Added `scripts/task39_freeze_replacement_pool.py`. It uses a positive allowlist for candidate identities, requires normalized identity-only exclusion indexes, checks the candidate-to-ledger join by task ID and source-tree SHA, excludes any positive exposure flag or recorded V22 outcome audit, rejects duplicate ID/tree/SIF identities, and applies the frozen SHA256 ranking only after the expected clean count is met.
- The helper that reads verifier timeout opens only `task.toml` and reads `[verifier].timeout_sec`; it never opens `task.json`, solution files, tests, or task descriptions. Output/error paths do not serialize unknown candidate fields.
- Added `tests/test_task39_replacement_pool.py`; 6/6 standard-library CPU tests pass. Tests include answer/solution sentinel fields, prove only `task.toml` is opened, and cover exclusion and deterministic ranking behavior.
- Local metadata-only candidate check: 96 records; 96 unique IDs, source-tree hashes, and prior-SIF hashes; 96/96 task-ID joins to the formal_v22 provenance ledger with matching source-tree hash; all six aggregate outcome counters are zero; all recorded exposure flags are false; no `v22_actual_outcome_audit` reference is present for these rows.
- Prior Task36 provenance reports four Task86 TRAIN10 overlaps and two old Step3 DEV40 overlaps among the 96 candidates. The exact identity rows required to exclude those six are not present in this local checkout. Consequently, no 90-row clean universe is certified and no replacement selection has been made.

## Execution boundary and blocker

The current execution host is the local macOS checkout. `/mnt/data` is absent, no application terminal is attached, the SSH config has no server host alias (only GitHub), and Apptainer/Singularity is unavailable locally. The exact frozen Task86 TRAIN10 and old Step3 DEV40 identity manifests, A/C model exports, and server runtime assets therefore cannot be read here. This host cannot perform the required SIF builds, model-file closeout, live GPU/resource preflight, or evaluation.

No held-out task files were opened by this work. No replacement pool was frozen, no SIF was built, no model was loaded, no evaluation Claim was created, and no GPU/evaluation was started. The mentor `verl` container was not accessed or modified.

## Minimum requirement to resume

Attach this task to the authenticated server workspace/session that contains the Task39 assets and production venv, or provide a working authorized remote execution route. The server-side run must expose the frozen Task86 TRAIN10 and old Step3 DEV40 identity manifests in an identity-only format (task ID, source-tree SHA256, SIF SHA256), the quarantined-primary identity manifest, the A/C exports and training receipts, and the locked Task39 builder assets. Then continue the existing Issue #39 authorization: complete the 90-candidate audit, freeze the deterministic first 16, build/verify the replacement SIFs under a new root, close out A/C model identities, and only then consider fresh evaluation Claims under live resource gates.
