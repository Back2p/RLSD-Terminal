# Protocol198 authorization source-map contract repair — iteration 6

## Preserved pre-authorization stop

The v5 Gate D preflight passed and its source-binding map was reverse-verified.
Authorization sealing then stopped before writing any authorization bytes at
the P197 sealer's frozen-input/source/config check. The mismatch was a
cross-protocol comparison: Protocol198's `source_qualification.json` correctly
contains the complete 31-role P198 `execution_source_sha256` map, but the
sealer compared that value to the legacy P197 `execution_source_hashes()` map.
The two maps intentionally have different scopes.

The P197 authorization payload's `source_bindings` remains the P197 map, as
required by the frozen P197 consumer contract. The P198 qualification check
must compare against `protocol198_source_hashes()`; do not widen or rewrite the
P197 authorization schema. No machine authorization, claim, run root,
endpoint root, model activity, generation, optimizer construction/update,
critic/teacher call, or evaluation was created. Preserve v5 and the failed
pre-authorization checkout unchanged.

## Narrow repair

Add one shared fail-closed helper that checks a P198 qualification record
against the complete P198 role/path/hash inventory, invoke it in the
authorization sealer, and add executable positive/negative tests distinguishing
the complete P198 map from the legacy P197 map. Move all new artifacts to the
fresh `requalification_v6` root and bind this iteration document in the P198
source inventory.

No P197 numerical/training/endpoint function, model/data/seed/config/runtime,
dispatch spec, claim ordering, or one-shot behavior changes. Gate E must not be
rerun. Machine authorization creation remains conditional on fresh A–D passes
and exact GitHub/server byte verification.

## Required model-free requalification

Repeat Gate A immutable inventory, the complete pinned-runtime model-free
suite with zero skips, source qualification, P197 source-delta audit,
carry-forward, and GitHub closeout reverse verification. Transfer the complete
verified bundle to a fresh isolated server checkout and run Gate D there once.
Commit and reverse-verify every v6 artifact, including Gate D, before sealing
the one conditional machine authorization. Preserve all earlier iterations.
