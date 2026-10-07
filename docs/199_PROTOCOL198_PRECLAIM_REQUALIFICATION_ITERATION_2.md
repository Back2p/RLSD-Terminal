# Protocol198 pre-claim requalification iteration 2

This addendum records two model-free engineering defects found while executing
the already-authorized Protocol198 gates. It does not replace or alter
`docs/198_R3_GATE_E_EVIDENCE_CLOSEOUT_AND_CONDITIONAL_CONTINUATION.md`, whose
SHA256 remains bound by the original review authorization.

## Preserved iteration history

The first pinned-Python suite passed 186 of 187 tests. The sole failure was a
test-order issue: the new dispatch-spec test asserted that no model/runtime
modules existed in the process even though earlier tests had legitimately
imported `torch` and `transformers`. The test now compares the module set before
and after the helper call, proving that this call introduces no new imports.

The next complete suite passed 187/187 with zero skips, and Gate A, source
qualification and source-delta audit passed. Gate D then stopped before writing
its attestation because the recovery verifier supplied a role-keyed hash map to
a Git verifier keyed by repository path. The one correction explicitly maps
role to path and digest and has positive/negative regression coverage. No Gate D
attestation, authorization, claim, run root or model action was produced by
that attempt.

The attempted in-place note in Protocol198 changed a byte bound by the review
authorization and was rejected by Gate A before inventory creation. The
original Protocol198 document has been restored byte-for-byte. Iteration-2
evidence is therefore isolated under:

`docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/qualification/requalification_v2/`

Prior committed iteration evidence is preserved unchanged as historical
evidence; no old record is overwritten or treated as a passing current gate.

## Requalification contract

Repeat Gate A and the full pinned-Python model-free suite after the final source
commit. Recreate the source qualification, exact source-delta audit,
carry-forward certificate, and GitHub closeout reverse receipt using only the
fresh iteration-2 paths. Transfer the verified source bundle and receipt to a
new isolated server checkout, verify bytes, then execute the exact shared
Gate-D/live-dispatch pre-model helper on `lh4090-node031`.

This addendum authorizes only pre-claim engineering iteration and the stated
model-free gates. It does not create the machine authorization. Scientific
inputs, Qwen3-8B, seed17, selected19 data, 15 updates, final-only U15, one-shot
dispatch semantics and frozen endpoint are unchanged. Until the new iteration
passes Gates A–D and receives GitHub/server reverse verification, all target
model loads/forwards, generation, optimizer updates, critic/teacher activity
and evaluation remain zero. The single conditional Protocol198 continuation
remains subject to the original no-retry/no-resume boundary.
