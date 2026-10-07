# Protocol198 Gate D shared zero-activity validator repair and iteration 4

This addendum records a second pre-claim, model-free Gate D wiring defect. It
does not replace or alter Protocol198, Protocol199, or Protocol200; all earlier
iterations remain immutable historical evidence.

## Observed failure and preserved boundary

On the fresh `lh4090-node031` checkout at
`984c7cf84f6dbec7d33cd6baddee38775b0ba773`, Gate D passed the live host/input
checks and reached the shared pre-model helper, then raised
`NameError: require_zero_activity` while validating the assembled record. It
stopped before writing either Gate D file. No authorization, execution
binding, claim, training root, or endpoint root was created; no target-model
load/forward, generation, optimizer update, critic/teacher call, or endpoint
evaluation occurred. Keep this checkout and the earlier iteration evidence
unchanged.

## Narrow repair

Move the fail-closed zero-activity validator into the stdlib-only Protocol198
binding helper beside its single counter map. The Gate A-C module and shared
Protocol198 executor must import and call that exact validator. Add executable
positive, missing-field, and nonzero-field regression coverage, and place all
new A-D evidence under:

`docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/qualification/requalification_v4/`

No model/science input, runtime, Gate E behavior, dispatch order, or one-shot
claim semantics may change.

## Required iteration-4 checks and boundary

Repeat the immutable Gate A inventory, full pinned-Python suite with zero
skips, source qualification, P197 source-delta audit, carry-forward, and
GitHub closeout reverse verification. Transfer a complete final Git bundle to
a new isolated `lh4090-node031` checkout and verify the exact commit/bundle.
Then run the same live shared Gate-D pre-model helper once. Gate D may create
only its fresh v4 attestation and output record. Require all host/resource/
input checks and all zero-activity counters to pass; commit and reverse-fetch
the resulting evidence before any machine authorization is sealed.

This addendum authorizes only the stated model-free engineering repair and
gates. It does not itself create machine authorization, and permits no Gate E
rerun, target-model load/forward, generation, optimizer construction/update,
critic, teacher, endpoint evaluation, cleanup, or retry/resume. If A-D pass and
their exact bytes are verified on GitHub and the server, subsequent continuation
is governed by Protocol198's existing conditional one-shot boundary.
