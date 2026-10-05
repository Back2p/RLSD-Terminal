# Protocol189 — R3 N20 SFT True-Path Pre-Model Rehearsal

Status: **MODEL-FREE ENGINEERING ONLY.** This protocol creates no model-call
authorization and does not resume or retry Protocol187 attempt05. Its sole
purpose is to execute the exact frozen `r3_train_sft.train()` source on the
pinned server through its distributed shared-run-root claim, then stop at the
source line immediately before the first tokenizer/model loader call.

## Research-line check

The two-week research line remains the bounded feasibility question in the
Oct 2–11 plan: are the frozen text-reconstructed N20 demonstrations learnable
under the fixed Qwen3-8B SFT recipe, compared with the same-interface BASE?
Any later run remains a single-seed, in-pool preliminary diagnostic—not a
credit-method comparison, held-out generalization result, or significance
test. Protocol189 is only an engineering readiness check. It must not expand
the data, change the scientific recipe, or divert into TASK04, R4, extra
seeds, blind evaluation, Terminal-Bench, or cleanup.

## Immutable prior attempt and distinct roots

Protocol187 attempt05 is permanently closed after its consumed pre-model
failure. Preserve its run directory and all prior evidence. The fresh
read-only audit found its historical directory contains exactly
`RUN_STARTED.json`, `metrics/`, and `exports/`; both subdirectories are empty,
and the marker has the previously recorded exact SHA256. All three entries
are immutable and it is never a Protocol189 scratch directory.

The first Protocol189 pre-model invocation stopped before status-root
creation: the legacy Protocol187 sidecar hash was intact, but its
`execution_source_sha256` lacked the Protocol188 `run_root_claim` key and
still named the pre-repair trainer hash. The trainer rejected that mismatch
before torchrun, worker startup, or any run output. No model/runtime activity
occurred. Protocol189 therefore creates a separate exact operational binding
at `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/protocol189_premodel_20261005/execution_manifest_protocol189.json`.
The Protocol187 sidecar remains byte-identical; a process-local adapter routes
the unchanged trainer verifier to the new sidecar and requires exact
field-for-field equality. It does not weaken or skip the source/input checks.

Protocol189 uses new, disjoint paths:

- intended training root:
  `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_protocol189_selective_logits_seed17_3epoch`
- intended endpoint root:
  `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_protocol189_u15_seed17_eval40`
- model-free evidence root:
  `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_protocol189_premodel_20261005`
- synthetic shared-root test directory, nested only under the evidence root:
  `dryrun_scratch_run_root/`

All Protocol189 paths must be absent before the live rehearsal. If a path is
present or symlinked, stop without modifying it. The scratch directory may
contain only `metrics/`, `exports/`, and the synthetic
`PREMODEL_DRYRUN_ROOT_CLAIMED.json`; a real `RUN_STARTED.json` is forbidden.

## Frozen scientific and runtime identities

The frozen Protocol187 science remains unchanged: Qwen3-8B at the inventory-
bound path, the selected19 manifest and JSONL, seed17, three epochs, global
batch four, the original optimizer/LR/loss/mask, and final-only U15 export.
Protocol189 does not execute any of those model or optimization operations.

The rehearsal must run from a new isolated server checkout detached at base
commit `35cd6df836a0ded088a5f9dc01c8762868f8e60a`, with the byte-identical
Protocol188 trainer, selective-logits helper, and run-root helper overlays.
The existing `execution_manifest_protocol187.json` remains unchanged as
historical evidence; Protocol188's added helper binding makes it unsuitable
for current runtime verification. The new Protocol189 binding must exactly
match current runtime source bytes. Use only
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` (Python 3.12.14) and
the frozen input artifacts already validated by the trainer.

No frozen manifest, JSONL, Qwen file, tokenizer file, model config, BASE
endpoint artifact, trainer source, helper, or Protocol187 marker may be
rewritten. Reading and hashing the model inventory files is allowed; opening
or deserializing model weights is not.

## True-path rehearsal

The Protocol189 worker imports the exact trainer module and calls its actual
`train()` function. Thus it executes the same frozen-input checks, runtime
check, prelaunch-record checks, BASE evidence verification, distributed
initialization call site, and `claim_shared_run_root()` helper used by the
training path.

For this model-free rehearsal only:

1. `CUDA_VISIBLE_DEVICES` is empty.
2. The trainer's request to initialize NCCL is intercepted and routed to
   four-process CPU/Gloo; the call site and requested `nccl` value are
   attested.
3. `torch.cuda.set_device` is intercepted and CUDA must remain uninitialized.
4. `RUN_DIR` is rebound in-process to the unique synthetic scratch directory;
   the intended Protocol189 training root remains absent.
5. The trainer's synthetic `RUN_STARTED.json` write is redirected to
   `PREMODEL_DRYRUN_ROOT_CLAIMED.json` with an explicit non-training status.
6. An AST-derived line trace raises immediately before the first
   `AutoTokenizer.from_pretrained` expression. The guard records zero
   tokenizer/model `from_pretrained` calls. The real Qwen checkpoint is never
   opened and no model is constructed.

All four workers must pass the real root-claim broadcast/barrier and attest
the same pre-model boundary. The parent executor independently verifies the
rank records, source/input hashes, old-attempt preservation, absent real
Protocol189 roots, and fresh read-only GPU/process/disk state before sealing
the attestation. A worker error, missing rank, changed input, unexpected
scratch file, or nonzero counter makes this rehearsal fail closed. Keep any
failure evidence; do not repair in place or reuse its status directory.

This is a launcher-equivalent pre-model rehearsal, not a GPU/NCCL qualification
and not evidence that Qwen can load, SFT can fit in memory, an optimizer step
can complete, or the demonstrations improve capability.

## Forbidden actions

Protocol189 authorizes only the new scripts/tests, deployment to a new
isolated checkout, one fresh model-free four-rank rehearsal, and sealing its
evidence. It does **not** authorize:

- `--run`, a training dispatch, endpoint evaluation, or any model-call auth;
- a `RUN_STARTED` marker in either the old or new real training root;
- resume/retry/attempt06 or reuse of Protocol187 outputs;
- model weights/tokenizer loading, generation, optimizer/critic/teacher work;
- changing any scientific input/config, cleanup, TASK04, R4, more seeds, blind,
  or Terminal-Bench.

After a passing attestation is committed and reverse-verified from GitHub,
stop. A subsequent SFT run, if pursued, requires a distinct protocol and
separate explicit model-call authorization after review; Protocol189 itself
cannot be interpreted as that authorization.

## Required closeout evidence

The evidence record must include the exact code commit and script hashes,
detached base SHA, full frozen input/config bindings, command and environment,
all four rank attestations, dynamic pre-model stop line, old attempt05 marker
hash, new real roots' absent status, scratch tree listing, before/after host
audits, raw torchrun output/hash, and counters. Required counters are all
zero: model loads, model forwards, generation, optimizer updates, critic,
teacher, endpoint trajectories, blind/formal evaluation, and Terminal-Bench.
It must explicitly say: `training_authorization_created=false`,
`dispatch_claim_created=false`, and `endpoint_result=NOT_AVAILABLE`.

## Incident-to-asset note

The Protocol187 incident was a shared-filesystem ownership race: every rank
checked one root before rank-zero ownership was established. The transferable
repair is to retain a single-process prelaunch absence guard, then perform
exactly one exclusive rank-zero claim after process-group initialization and
broadcast its result to every rank. Partial state is evidence, not garbage;
never auto-delete or reinterpret it as resumable. Protocol189 adds a true-path
boundary rehearsal so that ownership and the point-before-load are tested
together without consuming a model-call attempt.
