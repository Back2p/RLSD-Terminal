# Protocol198 Gate D source-binding attestation repair — iteration 5

## Preserved pre-claim stop

On the fresh server checkout at `991be39fee2a123e48a801debcadd7141dba0183`,
`seal-training-authorization` stopped inside the shared Protocol198 pre-model
helper before writing any authorization or binding. The Gate D attestation's
helper SHA, Protocol198 source-qualification SHA, output-log SHA, and all
already-attested source bytes matched the current checkout. The only mismatch
was the `source_bindings` field: Gate D had recorded the legacy P197
`execution_source_hashes()` map, while the fail-closed Gate D consumer required
the complete Protocol198 `protocol198_source_hashes()` map.

No machine authorization, execution binding, claim, training root, endpoint
root, model/runtime activity, generation, optimizer construction/update,
critic/teacher call, or evaluation was created. The attempt did not consume
either pending one-shot dispatch. Preserve the v4 Gate A–D evidence and this
preclaim failure unchanged.

## Narrow repair

1. Use one shared helper to obtain and validate the complete Protocol198
   role/path/hash map. Both the Gate D writer and its consumer use that helper.
2. Add executable positive and negative regression tests proving that a legacy
   P197-only map is rejected and a complete P198 map is accepted.
3. Move all newly generated qualification/Gate D evidence to the fresh
   `requalification_v5` directory. Never overwrite v1–v4 records.
4. Bind this iteration document in the Protocol198 role/path inventory.

The patch is evidence-plumbing only. It does not change P197 training or
endpoint functions, the model, data, seed, training configuration, runtime,
dispatch command/environment, Gate E, claim ordering, one-shot semantics, or
any scientific input. Gate E must not be rerun.

## Required model-free requalification

Repeat the immutable Gate A inventory; the complete pinned-runtime model-free
suite with zero skips; source qualification; exact P197 source-delta audit;
carry-forward; and GitHub closeout reverse verification. Transfer a complete
Git bundle for the verified commit to a fresh isolated `lh4090-node031`
checkout, verify its bundle and HEAD, and execute Gate D there using the pinned
runtime. Gate D may write only fresh v5 attestation/log files. Then commit and
GitHub-reverse-verify all v5 evidence before sealing any machine authorization.

No authorization, claim, training/evaluation dispatch, or target-model activity
is allowed unless all these gates and exact-byte checks pass. If they pass, the
conditional one-shot continuation already defined by Protocol198 remains in
force; this iteration does not create a second or replacement authorization.

## Acceptance conditions

- Gate D records `source_bindings == trainer.protocol198_source_hashes()`.
- The verifier checks that same exact map and rejects the legacy map.
- The pre-model helper and source qualification hashes match the v5 checkout.
- All frozen science/runtime hashes and Protocol197 protected function bodies
  remain unchanged.
- All model-related counters remain zero through A–D and GitHub reverse
  verification.
- No claim or run root exists before the one conditional authorization seal.
