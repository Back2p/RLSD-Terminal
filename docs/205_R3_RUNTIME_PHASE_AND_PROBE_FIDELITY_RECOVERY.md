# Protocol205 — R3 runtime-phase repair and faithful pre-loader qualification

Date: 2026-10-08. Status: **MODEL-FREE ENGINEERING AUTHORIZED; MODEL EXECUTION NOT AUTHORIZED.**

## Research purpose and review decision

The two-week research question remains whether weak Terminal-RLSD gains arise
from the available supervision/training signal, exploration/model capacity, or
the task interface. Finish the bounded R3 same-interface selected19 SFT
diagnostic before proposing R4 or new credit experiments. This protocol is a
reliability prerequisite, not a new scientific experiment or a positive result.

Reviewed baseline: `a35f062fe428e0ab3872884de0ee3645567b01cd` on
`research/r3-protocol197-recovery`. Protocol204's training claim is consumed.
Its endpoint is NOT AVAILABLE, not 0/40. Never resume, retry, overwrite or
reuse its claim, authorization, outputs or evidence. Historical authority
paragraphs in CURRENT_TASK are superseded by this protocol for the next task.

## Verified failure and test blind spot

In the reviewed executor, `training_child()` first validates the claimed child,
imports Torch/Transformers and installs RMSNorm, then calls
`load_runtime_modules()` again. That function calls
`require_model_free_imports()`, which correctly rejects those runtime imports.
The production failure is therefore an invalid phase transition in the child,
not evidence of a model, data, training-loss or GPU-capacity defect.

The Gate-D probe replaces BOTH `require_claimed_child` and
`load_runtime_modules` with lambdas (probe lines 387–388 at the baseline).
It also supplies fake Transformers/RMSNorm modules. In particular, replacing
the module loader suppresses the very guard that failed in production.
The 227 passing tests and eight-rank sentinel result consequently did not
establish production bootstrap equivalence. Do not call them end-to-end PASS.

Preserve the complete terminal record under
`docs/evidence/r3_text_reconstructed_20261002/status/protocol204_20261008/terminal_training_claim_failure_20261008/`.
Claim SHA256: `aabb57634306078daf85b0b6bcd9ecc05ab9e93b478856f6b3034673d06e6dba`.
Log SHA256: `24bfca98351b22b45a6886d3ca6bf59fa49210cd8fe09e5ca7afac79024e9168`.
Observed outcome: process exit 1 before the target-model loader, no training
root/export/endpoint. Zero model operations are supported by control-flow and
absence evidence, not by an instrumented production counter; retain that distinction.

## Authorized engineering scope

Create a P205 source overlay in the existing versioned executor/probe files
(`scripts/r3_protocol204_executor.py`,
`tests/probes/r3_protocol204_training_child_probe.py`, and
`tests/test_r3_protocol204_executor.py`). Preserve the prior P204 source bytes
at commit `a35f062fe428e0ab3872884de0ee3645567b01cd` and all sealed evidence.
The P205 inventory must bind the updated bytes, this protocol, CURRENT_TASK,
and this authorization. Resolve and verify module handles once
in the pre-runtime phase and carry the exact verified handles into the runtime
child; remove the need to re-enter the model-free module loader after imports.
Keep the model-free import guard strict. Do not globally cache away checks,
catch-and-ignore the guard, or allow Torch in authorization/model-free control code.

Audit training AND endpoint call sites for the same phase mistake. Source
refactoring may change only runtime-handle plumbing and the qualification
harness, plus versioned operational identities and bindings. Record an explicit
allowlist and a semantic diff against P204. Any science/runtime-profile change
falls outside this authorization and must stop qualification.

No production authorization, production claim, RUN_STARTED, model weights,
forward/backward, generation, optimizer, training or evaluation is permitted.
The isolated pre-loader probe may import actual pinned Torch/Transformers and
use CPU/Gloo eight-rank workers; this is NOT an import-free gate. Report runtime
imports separately from model operations. Never call it zero runtime activity.

## Gates and executable acceptance

### A — Reproduce, repair, mutation-test

First reproduce the exact P204 error in an isolated CPU subprocess without
weights or production claims. Keep real phase guards and module resolution.
Then test the repaired path. The eight-rank probe must retain the actual
`load_runtime_modules()` implementation. A dedicated `old_bug_mutation` case
imports pinned Torch/Transformers then executes the exact old loader call; it
MUST fail with the original guard error on all eight ranks. The repaired child
MUST reuse the handle from `require_claimed_child()` and reach the pre-loader
sentinel without a second loader call. This red/green pair is mandatory, not a
grep assertion.
Test stale hashes, wrong environment, wrong checkout and invalid fixture claims
as negative cases. Record executed tests, failures, skips and exact source SHAs.
All test assertions about claim/output absence must bind to paths redirected
into the test's temporary fixture. A consumed production claim is immutable
historical evidence and must not make a hermetic Gate-D test fail or pass by
accident. The first pinned-host suite exposed one assertion still pointing at
the real P204 claim path; correct that fixture binding and rerun the complete
suite, while leaving the real claim byte-identical. Attempt 2 showed the
assertion also ran after the mock patch scope ended; final test code must assert
the temporary path directly, independent of patch lifetime.

### B — Frozen science and evidence integrity

Compare all frozen scientific inputs/configuration to P204 and Protocol190's
scientific package, retaining subsequent approved eight-rank runtime profile.
Unchanged: exact Qwen3-8B; selected19 bytes; seed17; 3 epochs; batch4; U15;
57 example presentations; 48,087 action-label presentations; optimizer/LR;
masks; dtype; FULL_SHARD/CPU-offload; checkpointing/FA2/RMSNorm; final-only U15;
frozen paired40 endpoint. Do not infer a four-rank profile from older P190 text.
Verify immutable earlier claim/evidence hashes and all source/SIF/model bindings.
Reseal a new inventory; do not modify an old sealed inventory in place.

### C — Fresh host qualification

On lh4090-node031 verify pinned interpreter/packages, all eight RTX4090,
no relevant production trainer/evaluator, and fresh disk projection:
free minus the unchanged 50,000,000,000-byte reservation must be at least
1,100,000,000,000 bytes. No cleanup. Future output roots must be absent.
Record actual free/reserved/projected/guard and process/GPU evidence.

### D — Faithful pre-loader qualification

Run the exact new child path under the pinned server interpreter, eight
CPU/Gloo ranks and bound environment. Use actual pinned Torch/Transformers and
the actual RMSNorm installer through the point immediately before target weight
loading. Intercept only the weight-loading boundary and forbidden expensive
operations. Use isolated, explicitly synthetic lifecycle records to exercise
the REAL claim validator (accept the exact claim and reject a retry-enabled
mutation); no production claim/authorization is created or consumed.
No patching/replacement of the phase guard, module loader, claim validator or
training_child is allowed. Do not substitute fake runtime packages in this gate.
Publish a complete interception manifest (symbol, original SHA, purpose).

Positive: every rank reaches the real loader boundary with bound handles/env.
Negative: corrupted environment/binding is rejected before runtime imports;
the old-bug mutation is rejected by the real phase guard after imports.
All cases must have zero target weight reads/loads, forward, backward,
generation, optimizer construction/steps, critic, teacher and endpoint rows.
Use tripwires, not just missing-file assertions. Evidence paths are isolated
from all production roots. If real RMSNorm/bootstrap cannot reach that boundary
without forbidden GPU/model work, record the limitation and stop; do not fake PASS.

### E — Independent closeout and next authorization decision

Commit repair, tests, raw gate evidence, exact inventory and a concise review;
reverse-fetch from GitHub and compare SHA256 with deployed bytes. Any repair
after qualification invalidates affected gates and their source binding.
An independent review must check interception coverage and the old-bug
mutation, not merely the test count. Completion means A–D evidence is sealed
and reverse-verified; STOP here and report. No new model-call authorization
is created by this protocol or by its review-authorization JSON.

The next review may issue a separately hash-bound one-training/one-conditional-
endpoint authorization only after these gates genuinely pass. That review is
delegated to the executor, but is a separate recorded decision; it must never
retroactively revive P204. Do not request human approval for in-scope tests or
handle-plumbing repairs; escalate scientific changes, integrity failures or
inability to provide faithful coverage.

## Next research milestone and reporting

After a future separately authorized U15 and paired40, report descriptive
BASE22/40 versus R3 x/40, paired wins/losses/ties and failure categories. Label
single-seed, in-pool, preliminary; no generalization, significance or causal
claim. Until then the research result remains unavailable. No R4, TASK04,
extra seed, blind, Terminal-Bench, credit arm, resampling or cleanup.

Closeout must include repair commit; full test counts; mutation red/green;
loader/guard/validator identities and interception list; rank results; frozen
science diff; disk/GPU/process snapshot; preserved claim hashes; measured
versus inferred counters; GitHub reverse-verification receipt; next decision.
