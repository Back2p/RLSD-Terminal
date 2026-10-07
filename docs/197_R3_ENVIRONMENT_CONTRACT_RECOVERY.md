# Protocol197 — R3 environment-contract recovery

## Review decision and authority

The user explicitly delegated review and authorization (「你审查后授权吧」).
The reviewed decision authorizes this independent, conditional recovery without
another routine Supervisor approval. Protocol196 remains permanently retired;
its consumed claim and all evidence must remain byte-identical. This document
is NOT an executable model-call token and does not establish gate PASS.
The authorized operational source branch is
`research/r3-protocol197-recovery`; frozen scientific input identity remains
bound to the separate base commit recorded below and in the manifests.

## Verified cause, not a scientific result

Protocol196 failed before model loading because torchrun supplied OMP_NUM_THREADS=1
which was absent from the parent's bound environment. Its prior direct-Python
test bypassed this layer. Additionally, reconstructing the expected environment
overwrites the allocator value and can hide a different actual child environment.
The first Protocol197 exact-source Gate D also stopped before model activity:
the pinned torchrun added `GROUP_WORLD_SIZE` and `TORCH_NCCL_ASYNC_ERROR_HANDLING=1`
to each worker, but the validator had not allowed/bound those values. This was
an incomplete environment contract, not a scientific execution.

Evidence: `docs/evidence/r3_text_reconstructed_20261002/status/protocol197_review_20261007/r3-p197-env-audit-20261007-review/audit.json`.
The real pinned torchrun launched eight CPU-only workers per case: missing OMP
was rejected, explicit OMP=1 reached the pre-model sentinel, altered OMP was
rejected, and altered allocator was incorrectly accepted by the retired guard.
The initial fixture-based probes are diagnosis, NOT production qualification.
The Gate D failure and all these probes had zero model-load/forward/generation/
update/critic/teacher/endpoint counts.

## Authorized engineering scope

1. Create independent Protocol197 operational files/roots; preserve P193/P194/P196.
2. Explicitly bind OMP_NUM_THREADS=1 before READY/claim and before torchrun.
3. Validate actual child os.environ against the sealed environment, not just a
   reconstructed expected map. Preserve all existing hash/path/identity checks.
   Validate torchrun rank/world metadata separately; do not ignore environment drift.
4. Bootstrap the exact bound project import paths before model-free CLI imports;
   verify module origins rather than relying on an incidental shell PYTHONPATH.
5. Complete fallible command/environment/path checks before READY and claim.
6. Add executable positive/negative regressions and reseal source/bundle/evidence.
7. The Gate E parent must bind the exact Python child file path in `argv`; the
   child must revalidate that argv and every READY mirror field (actual sealed
   environment, source/model inventories, fresh host/storage records, output
   roots absent, writable-evidence probe and all pre-load zero counters) before
   its first torch import.
8. Explicitly bind `TORCH_NCCL_ASYNC_ERROR_HANDLING=1`, which the pinned
   torchrun agent otherwise injects into workers, and validate the complete
   single-node group/role world-size and rank metadata, including zero elastic
restarts. `GROUP_WORLD_SIZE=1` denotes one elastic agent group/node, while
`ROLE_WORLD_SIZE=8` and `WORLD_SIZE=8` denote eight workers. Tests include a
real torchrun positive/negative probe and rank-metadata tampering cases.
The next exact-source Gate D reached the stricter production READY validator;
its isolated probe fixture was stale and omitted newly required claim/READY
mirror fields. All eight workers were rejected before model imports. Update the
fixture to construct the complete production-shaped attestation; do not weaken
the validator.

No numerical helper, model, data, optimizer, loss, precision, batching, seed,
sampling, checkpoint policy, runtime package version or endpoint changes.

## Mandatory requalification before any production claim

Re-run the inherited Gates A–D on the exact final source. Require full tests,
scientific configuration parity, pinned meta-only wrapping audit, eight-rank
CPU batch-normalization rehearsal, immutable prior-evidence verification,
fresh host/process/GPU/disk audit and GitHub reverse-fetch/hash verification.

Add the actual tmux → pinned torchrun (8 workers) → production child validator
path with a test-only sentinel BEFORE model imports. Use isolated fixture roots,
hidden GPUs and no production claim. Test explicit OMP success, OMP/allocator/
PYTHONPATH/TORCH_NCCL tampering rejection, missing shell PYTHONPATH bootstrap, wrong binding,
duplicate submission and acknowledgement loss. The sentinel must not be enabled
through production authorization. All target-model counters must remain zero.
The source hashes covered by tests, bundle, READY and authorization must match.

Only after all checks pass may the executor seal the narrowly scoped Protocol197
machine authorization and reverse-verify it. No further human approval is needed
for this conditional progression. An audit receipt alone never permits launch.

## Frozen execution and one-shot boundary

Inherit Protocol196's scientific contract unchanged: fresh exact Qwen3-8B,
selected19 action-only data, seed17, 3 epochs, 15 optimizer updates, effective
batch4, 57 example presentations and 48,087 action-token presentations; final
U15 only, then the unchanged 40-key endpoint and paired BASE 22/40 analysis.
Use the same qualified numerical loader/wrap/trainer behavior. Namespace and
environment-validation changes must not change scientific computation.

After qualification: one independent model-load-only Gate E; on PASS, one fresh
SFT run; after validated export, one frozen endpoint; result seal and STOP.
Every stage requires scoped binding, READY, fresh resource checks and an
exclusive fsynced claim. Preserve the 50,000,000,000-byte reservation and
1,100,000,000,000-byte projected-free guard. No cleanup.

No resume or retry of any consumed production claim, no automatic successor
protocol after a new post-claim failure, no extra seed/R4/credit/blind/TB run.
Pre-claim model-free engineering repairs may iterate with full resealing.
Any scientific mismatch stops execution. Endpoint NOT AVAILABLE is not 0/40.

## Preservation anchors and reporting

Protocol196 hard-stop commit: fc3290a5ddea31a1b9bc559d82223073ce8d2374.
Claim SHA256: c4ab9d2bef5c746e173773a1b8f4b33ed9d4416a0ac3dae4d8add29a65a4fab6.
Log SHA256: 190fbbe02c5c014fbf4ac2d30035afb763598cbac7c98d8c5ea10c9b6115d296.
Verify all nine prior evidence hashes listed in the audit before each launch.
Report exact repair/evidence commits, tests, source hashes, live resource values,
claims and model counts. Completion remains single-seed N20 in-pool preliminary,
not generalization, causal attribution or statistical significance.
