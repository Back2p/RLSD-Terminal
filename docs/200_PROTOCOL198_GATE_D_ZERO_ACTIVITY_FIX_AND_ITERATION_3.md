# Protocol198 Gate D undefined zero-activity contract repair and iteration 3

This addendum records a pre-claim, model-free engineering defect found during
the Protocol198 Gate D live pre-model preflight. It does not alter or replace
Protocol198 or the historical iteration-2 record in Protocol199.

## Observed failure and preserved boundary

On the fresh `lh4090-node031` checkout at
`ae07c4a0f3c1cfa745dff51b5a456cbb0081bff8`, Gate D entered the shared pre-model
helper, completed its read-only host and input checks, then raised
`NameError: ZERO_ACTIVITY` while assembling the attestation. It stopped before
either Gate D output file was written. No authorization, execution binding,
claim, run root, or endpoint root was created. No target-model load/forward,
generation, optimizer update, critic/teacher call, or endpoint evaluation
occurred. The failed checkout and all earlier iterations are retained.

## Narrow repair

Define the Protocol198 zero-activity counter map once in the stdlib-only
binding helper, import that exact map in the shared pre-model executor helper,
and have the Gate A-C script consume the same map. Add an executable regression
checking the exact counter names/zero values and that all three consumers share
the same contract. Move all newly generated A-D evidence to this exclusive
path:

`docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/qualification/requalification_v3/`

Do not change pre-model helper order, source verification, host/resource checks,
dispatch specification, claim semantics, frozen science, runtime, or Gate E.
Iteration-1 and iteration-2 evidence remain immutable historical records.

## Iteration-3 gates and stop boundary

Repeat the immutable Gate A inventory, the complete pinned-Python model-free
suite with zero skipped tests, source qualification, exact P197 source-delta
audit, carry-forward certificate, and GitHub closeout reverse verification.
Transfer the final source as a complete Git bundle to a new isolated server
checkout, verify the bundle and exact commit, then execute the same live
`protocol198_pre_model_helper(..., phase="gate-d")` on `lh4090-node031` with
the pinned runtime. Gate D may write only its fresh preflight attestation and
log. Require the live 8-GPU/process/disk/input checks and all zero-activity
counters to pass. Commit/reverse-fetch the resulting records and verify their
exact server and GitHub bytes before sealing any machine authorization.

This addendum authorizes only the stated pre-claim engineering repair and
model-free gates. It does not itself create a machine authorization. No Gate E
rerun, model load, forward, generation, optimizer construction/update, critic,
teacher, endpoint evaluation, cleanup, or retry/resume is authorized by this
addendum. Once the repaired A-D gates and byte verification pass, continuation
remains governed only by Protocol198's conditional one-shot authorization and
dispatch contract.
