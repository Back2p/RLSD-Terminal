# R3 structure guard: model-free recovery candidate

## Result

Pinned-server Qwen3 meta construction confirms **145** RMSNorm instances:
36 layers × (input norm + post-attention norm + Q norm + K norm) + final norm.
The old 73 expectation omits 72 Q/K norms. The old predicate was executed
against the meta structure and rejected it. This confirms an engineering
structural-contract error, not a learning failure. Historical failed workers
did not log their count; the 145 measurement belongs to this later meta probe.

Candidate `scripts/r3_qwen3_structure_candidate.py` checks exact module names,
types and weight dimensions instead of accepting a count alone. It is **not
wired into any consumed launcher**, and contains no training authorization.
Protocol191 production sources and claims remain unchanged.

## Evidence and checks

- Config SHA: `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`.
- Pinned Qwen3 source SHA: `c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff`.
- Candidate SHA: `a3bc23eae5f29b0b1762965b312ae0dc2859c09e5984e120de5bc3d7884d1e33`.
- Probe SHA: `56c1c68e05f2d40d96178e005fcafe1a9ed8405dbf62766478721cde4207baf2`.
- Evidence: `evidence/r3_text_reconstructed_20261002/status/structure_candidate_20261006/probe.json`.
- Unit tests: 6/6 local and 6/6 pinned server PASS.
- Real meta negatives: missing Q norm and wrong final norm dimension rejected.
- Same-count/wrong-name, old73 structure, wrong layer count/model type also rejected.
- Every parameter is meta; no weight loading, tokenizer loading, CUDA init,
  forward, optimizer update or endpoint trajectory occurred.

## Limits and next execution gate

This validates structure only, not numerical execution, FSDP memory capacity,
attention compute or optimizer behavior. A future independent recovery path
must combine this helper with unchanged rank/RUN_STARTED provenance checks;
persist failed-condition values before raising; qualify exact candidate sources
and unchanged science. Never silently rewrite Protocol191 or reuse its claim.
The next scientific result is still selected19 SFT versus frozen BASE endpoint;
no new credit arm, extra seed or R4 is justified by this engineering finding.

## Reusable incident lesson

Failure layer: structural evidence contract. A pre-loader rehearsal cannot
certify post-loader model structure. Use meta construction for that boundary
and verify semantic names/shapes, not a guessed architecture-wide count.
Short interview summary: reproduced a four-worker initialization guard failure
without weights, isolated omitted attention normalization modules, and added
positive and mutation tests while preserving one-shot evidence. This did not
prove successful training or model improvement.
