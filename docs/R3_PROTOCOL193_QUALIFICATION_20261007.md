# Protocol193 exact-source qualification

Source candidate at qualification: commit `acb37d9` (branch
`research/r3-text-reconstructed-prep`). Training implementation preserves the
frozen selected19/Qwen3-8B seed17 three-epoch 15-update SFT and identical
40-key endpoint.

## Gates

- Full pinned-server R3 suite: **120/120 PASS**, log in evidence directory.
- Protocol193 candidate tests: **8/8 PASS**, including actual executor
  checked-loader callback on real Qwen3 meta architecture.
- Real model-free meta probe: 145 named norm modules, config and source hashes
  matched; six structural unit checks previously passed; no weights/forward/CUDA.
- Integrated exact-source rehearsal03: **4/4 ranks PASS** through the pre-tokenizer
  boundary, CPU/Gloo, real producer/consumer claim path; tmux replaced with
  synchronous workers and clearly recorded.
- Exact 12-file source map equals the attestation. Frozen scientific fields
  (`training_config`, data/model/runtime/endpoint hashes, one-shot bounds) equal
  Protocol190's source payload field-for-field.
- Qualification model loads/forwards, tokenizer loads, generation, optimizer,
  endpoint, critic and teacher counts: **0**.

## Superseded binding artifact

An initial seal used the wrong date namespace because two path constants had
not yet been corrected. It was never deployed and no dispatch claim was made.
Those auth/binding bytes are preserved under the old-date evidence path with
`SUPERSEDED.md`; do not install them. The corrected source was re-qualified in
a fresh qualification03 scratch and only its source map is bound by the current
authorization pair.

## Current authorized next gates

Current corrected auth SHA256 `ca606632600bfadf5669deaf6f223a9e7f18eef46e3f1c96ee6944009615ab4d`;
binding SHA256 `68676d0d0895e30a7ef58e1258d5fb6053f5e4fedb3c1458bcfc81b0c85e46a3`.
These bytes have not yet been committed/reverse-fetched, installed, or used.
After exact GitHub verification: install the binding in the data sidecar path,
run production model-free preflight, then one fresh dispatch. If any claim is
created, failure is terminal. No retry/resume/alternate root. Endpoint only
after a validated U15 export; endpoint remains unavailable until then.

Research boundary: R3 still asks whether text-reconstructed selected19 demos
provide usable supervision. Any one-seed N20 endpoint is preliminary and
in-pool. Do not infer capability ceiling from engineering stops.
