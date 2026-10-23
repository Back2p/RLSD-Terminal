# Task153 Server Execution Report

Status: `ENGINEERING_CANARY_FAILED`

## Identity and gates

- Execution code: `c4854ab7ce5167f08510d0bc94c97671fff9443e`
- Delivery reference: `735533c9efadb38e0dad9051b32fb50dd004a5d0`
- Execution host: authorized Linux server confirmed; server Python `3.12.14`.
- Checkout: exact execution commit, clean before preflight and run.
- Fixed-server regression: `43 passed` using pytest `8.4.1`.
- Read-only Task153 preflight: `PRECLAIM_PASS`.
- Frozen source tree SHA256: `354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245`.
- Frozen dependency tree SHA256: `ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443`.
- Docker: `29.7.1`; frozen image `sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334` (`linux/amd64`).
- Docker-root free space: 51,010,662,400 bytes at initial check; 51,010,637,824 bytes immediately before the Canary; 51,010,629,632 bytes after. The 44-GiB warning threshold remained satisfied.
- Task152-labelled residual containers before run: 0.

## Canary result

The unique `task153-canary-001` run was started. The consumed marker and `RUN_STARTED` are present. No Claim was created; no model, GPU, Reference, or Task151 slot was used.

The production Stage0A loop, synthetic inference client, action parser, TermiGen, and real Docker action/observation path ran. Capture evidence contains 2 generation requests, 2 responses, 1 tool action, and 1 observation.

The real container ran Python `3.12.15` and pytest `8.4.1`. JUnit recorded 4 tests, 4 assertion failures, 0 errors, and 0 skips; pytest returned 1. The frozen Task132 adapter classified this as `VALID_NEGATIVE`, wrote its reward, and returned the JSON reward value as the string `"0"`.

The Task153 host contract requires `reward` to have a numeric JSON type. It rejected the adapter result with `VerifierContractError: Task152 frozen Verifier returned an invalid classification`. Thus Task153 did not accept an effective reward, and no final Task153 receipt was produced. The adapter-level negative classification is evidence from this Canary only; it does not make the Task153 end-to-end run complete.

Task150 capture artifacts are partial: the event/artifact records exist, but `capture_manifest.json` is absent and capture validation/closeout did not complete.

## Cleanup and disposition

- Task153-owned container cleanup: `OWNED_CONTAINER_ABSENT`.
- Post-run Task153-labelled container count: 0.
- Status: `ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED`.
- No retry, resume, or second run was performed. The failure is not a task score and is not a Claim result.
- Raw verifier output, traceback, and private run files remain on the authorized server. This commit contains only sanitized facts and SHA256 evidence references.

## Evidence hashes

See `TASK153_SERVER_SHA256SUMS.txt`. Hashes identify the server-side records; raw sensitive outputs are not included in this repository commit.
