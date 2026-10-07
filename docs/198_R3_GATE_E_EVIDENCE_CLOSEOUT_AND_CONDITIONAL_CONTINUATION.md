# Protocol198 — R3 Gate E evidence closeout and conditional continuation

## Authority and research purpose

The user requested review and authorization/protocol generation (「审查并生成授权、协议」)
after the Protocol197 closeout stopped. This is explicit authority for this
bounded recovery. The review authorization is a planning/engineering authority,
NOT an executable model-call token or a statement that pending gates passed.
The authorized working branch remains `research/r3-protocol197-recovery`.
Do not switch to the older main branch or merge without a separate task.

R3 tests whether frozen selected19 text-reconstructed, action-only supervision
produces a useful Qwen3-8B checkpoint on the same frozen N20 interface. This
serves the two-week signal/supervision/exploration/interface investigation.
The deliverable remains U15 plus paired40 versus BASE 22/40: single-seed,
in-pool, preliminary; no held-out, causal, or significance claim.

## Reviewed state and preservation anchors

Review baseline: `9a938d6837a8285fa3501c7a0fe595eee4165553` on the research branch.
GitHub main observed during review: `ff0b7d9c29677f00e2ee6d634c2b17c5460ed285`.
The successfully loaded source was `cf30c1c949f959db32495682b7a57c5a9b4f6727`.
The 2026-10-07 review verified all eight lifecycle hashes and all eight rank
attestation hashes against the sealed final attestation on lh4090-node031.
Child exit code was zero; the minimum device-free-after-wrap value was
12,440,043,520 bytes, above the 6,442,450,944-byte Gate E threshold.

Immutable SHA256 anchors:

| Artifact | SHA256 |
|---|---|
| P197 source qualification v3 | `10683c86069995fcb56f2019127f07e04d1a23a341f00e8abdaf243fee13b8d4` |
| P197 Gate E claim | `8bd20df45704b35fe7892c0b0b20ea1cb8664fd3d50f7999aae18b88b0142418` |
| P197 READY | `4dbc4e2e74f2cb60b21e2c65b09123aece021262bddfbef2caf74c2348e132c6` |
| P197 Gate E final attestation | `c9cac7b5b707e8bfe24507c656ef685e65f5087e6d99b7dede9adc73a7eec0a3` |
| Qualified P197 executor | `ddea20abcf87f0b5c7d45c74bc1997f75a47c4e411d5547832e8ba7302fc8eaf` |

Gate E remains a successful load/wrap observation under its ORIGINAL source.
It does not certify forward/backward or training memory fit. Preserve READY,
claim, submission, log, eight ranks, exit, old source qualification, old receipts,
and every earlier retired attempt byte-for-byte. Never rerun Gate E or rewrite
its source bindings to make it appear to have run under repaired code.

The reviewed chain has eight historical weight loads; zero target-model
forwards, generation requests, optimizer updates, critic/teacher calls and
endpoint trajectories. Training and endpoint roots/claims are absent.

## Defect and recovery classification

`GITHUB_REVERSE_FILE_SETS["gate-e"]` includes the runtime READY path below
`/mnt/data/ywj/experiments/.../status_protocol197_20261007/`, outside `REPO_ROOT`.
The reverse verifier assumes every entry is repository-relative and calls
`path.relative_to(REPO_ROOT)`. Local execution first rejected the missing server
path; even where that path exists, it cannot be made repository-relative.
Copying READY into the repository alone does not repair this reference.

This protocol explicitly permits an evidence-closeout recovery following a
SUCCESSFUL Gate E, and supersedes Protocol197's blanket stop only for this
defect. It grants no retry of a failed model action. The pending training and
endpoint one-shot slots are not replenished or renamed.

## Allowed repair and source binding

1. Separate the immutable server READY source from a Git-tracked READY mirror:
   `docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_ready_to_load_attestation.json`.
   Verify raw-byte equality and the sealed READY hash before accepting the mirror.
   Git verification must operate only on regular files within the repository.
   Reject symlinks, outside-root paths, missing blobs, altered bytes, wrong ref,
   uncommitted receipts and mismatched remote/local evidence.
2. Preserve the original P197 qualification/receipts. Create NEW qualification,
   source-delta, carry-forward and reverse-verification artifacts beneath
   `docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/`.
   Do not overwrite `source_qualification_v3.json` or retroactively change PASS.
3. The executor is in `execution_source_hashes()`. Therefore explicitly bind
   old loaded sources AND new qualified sources. A carry-forward certificate
   must bind the original Gate E/READY/claim/source-qualification hashes, new
   qualified commit and source map, exact diff audit, runtime identity and all
   frozen scientific inputs. Never satisfy validation by ignoring executor hashes.
4. Allowed edits: executor evidence paths, source qualification/receipt plumbing,
   carry-forward validation and authorization sealing/validation; trainer
   qualification pointers, exact authorization/binding schemas and
   `load_protocol197_execution_binding()` metadata validation; source inventories;
   a model-free evidence helper; necessary tests and protocol/evidence files.
   Bind every new helper and this protocol in the new source inventory.
5. Preserve exact equality validation of the new machine authorization and
   binding. If schema additions are needed, require a `recovery198` binding in
   BOTH producer and consumer, containing review-authorization, Protocol198,
   carry-forward and new-qualification hashes. Include full positive/negative
   producer-to-trainer-validation tests. No permissive fallback to old schemas.
6. Numerical trainer functions (including `train()` and `load_data()`), model
   loader, FSDP wrapping/checkpointing, loss/masks, batch normalization, optimizer,
   endpoint implementation, job supervisor, environment and claim ordering remain
   unchanged. Audit whole-file equality for unchanged files and function/AST plus
   reviewed textual diffs for mixed metadata/numerical files. Gate E's actual
   loader/wrap/child execution bodies must remain identical. Tests may add fixture
   coverage; weakening existing acceptance criteria is forbidden.

Engineering changes outside that list or any change to executed loader/wrap,
scientific computation, runtime versions or claim semantics stop carry-forward.
They do not authorize another load attempt. A fresh server resource audit alone
cannot substitute for source parity.

## Required gates before machine authorization

**A — immutable evidence and source delta.** Re-read original lifecycle/rank
files, compare every sealed hash, check original return code and zero counters,
and prove original READY equals the committed mirror. Audit the exact old/new
source maps and allowed function-level diff; preserve original source snapshots.
Require all training/endpoint claim, marker and output paths absent. Any found
claim must be reconciled before further action; never overwrite it.

**B — executable model-free qualification.** Run the complete pinned-Python
suite for repaired final source with zero skipped tests. Include existing CPU
batch, meta-only wrap and harmless torchrun/tmux paths in isolated test roots.
Add executable tests using a temporary real Git repository/remote for the
outside-runtime-path to repository-mirror transfer, blob verification, receipt
commit and validation round trip. Test missing mirror, byte tamper, symlink,
wrong commit/ref, receipt tamper, changed scientific source and duplicate claim
rejection. Fixture remotes must not be accepted by the production verifier.
Exercise the new sealer-to-validator schema and preflight through the last
pre-launch instruction using harmless fixtures; no production claim or target
weights. CPU/meta test imports are allowed; target-model loads/forwards,
generation, target optimizer updates, teacher/critic/evaluation remain zero.

**C — closeout and GitHub verification.** Commit the original READY mirror and
Gate E evidence, new source qualification, source-delta audit and explicit
carry-forward certificate. Reverse-fetch the actual GitHub research branch;
compare each listed raw Git blob, then commit and reverse-verify the receipt
itself. A local fixture or a bundle read is not a GitHub fetch. GitHub verification
may occur on the Mac with working credentials; transfer the exact verified
bundle/receipt to the server and verify its hashes there. Record both locations.

**D — fresh host and executable preflight.** On lh4090-node031, use
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`; audit all eight RTX4090s,
matching processes, frozen inputs/runtime and prior evidence, and absence of
training/endpoint roots and claims. Require current available bytes minus
50,000,000,000 >= 1,100,000,000,000. Do not clean assets. Execute the repaired
real pre-model preparation/validation path with launch suppressed and no claim.
Record import origins, argv, environment, output/log preparation and readiness.

All new evidence is written to fresh filenames. Model-free engineering checks
may iterate before the training claim, with affected checks repeated and all
new hashes resealed. Gate E is never repeated. Historical receipts are retained.

## Conditional execution authority and one-shot accounting

When A–D PASS and are GitHub/server byte-verified, the executor is authorized to
seal exactly one scoped machine authorization and execution binding. Bind the
Protocol198 review authority, carry-forward certificate and exact repaired
source/inputs/runtime. Commit and reverse-verify these bytes and their receipt;
install exact bytes, repeat the live resource/binding checks, fsync READY, then
dispatch training once. No additional human approval is required when these
conditions hold. A pending check or this document alone never permits dispatch.

Keep the existing unused P197 operational identities so no fresh namespace can
hide an already consumed slot:

- training job: `r3_sft_protocol197_training_seed17`
- endpoint job: `r3_sft_protocol197_endpoint_seed17`
- training root: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_protocol197_selected19_seed17_3epoch`
- endpoint root: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_protocol197_u15_seed17_eval40`
- status root: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_protocol197_20261007`

Legacy P197 runtime status names may remain for compatibility, but all new
authority must additionally bind Protocol198. Gate E claim remains consumed and
successful, with zero remaining Gate E dispatches. Training and endpoint each
have at most one unused dispatch, conditional on fresh absence checks.
Acknowledgement loss is resolved from durable state; it is not permission to
dispatch again. Any post-claim training/endpoint failure stops the chain, with
no retry, resume, new root or automatically generated successor authorization.
Pure offline evidence/aggregation bugs may be repaired on unchanged raw artifacts
without another model call; record the repair and repeat affected verification.

## Frozen science and completion

Exact Qwen3-8B, selected19 JSONL/manifest, action-only text-reconstructed SFT,
seed17, 3 epochs, effective batch4, 15 updates, 57 presentations and 48,087
action-token presentations. Preserve AdamW LR1e-6, precision, FULL_SHARD CPU
offload, checkpointing, 36 attention + 36 MLP wraps, padding and loss denominator.
Do not change model, tokenizer, data, seeds, sampling, budget or select checkpoints
after observing outcomes. Final-only U15; validate full export/tensor inventory
and model-free loadability/compatibility before the one frozen 40-key endpoint.
During endpoint, optimizer/critic/teacher counts remain zero. Keep raw outcomes;
infrastructure failures are not reward zero. No extra keys or replay.

Seal training diagnostics, U15/export hashes, canonical endpoint and same-key
BASE pairing, task-level counts, parser/runtime/timeout and cost/resource data;
reverse-verify GitHub/server bytes. Finish at
`R3_SELECTED19_U15_AND_PAIRED40_SEALED`, then STOP. Endpoint NOT AVAILABLE is not
0/40. No R4, extra seed, credit experiment, blind, Terminal-Bench or cleanup.

The present request generates and publishes this protocol/review authorization.
It does not claim A–D PASS or create the executable machine authorization.

## Protocol198 pre-claim requalification iteration 2

The first complete pinned-Python suite exposed a suite-order-sensitive import
assertion, and the first Gate D attempt exposed a role-keyed-versus-path-keyed
source hash verifier mismatch before any Gate D attestation or production claim
was written. Both are pre-model evidence-plumbing defects. Preserve the prior
iteration's committed records as historical evidence; do not overwrite them.

The authorized pre-claim repair adds a checked role-to-path hash conversion and
makes the runtime-import regression compare the module set before and after the
specific helper call. Repeat the full model-free suite and reseal source/delta/
carry-forward/closeout records. All records for this requalification live under
`docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/qualification/requalification_v2/`.
No science/runtime field, model action, claim scope, dispatch count or one-shot
boundary changes. Continue to require exact GitHub reverse verification and a
fresh live Gate D before creating the single machine authorization.
