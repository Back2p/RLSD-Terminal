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

## Execution closeout — 2026-10-05 (UTC)

**Status: PASS — model-free true-path rehearsal complete; STOP.** The repair
and closeout are on `research/r3-text-reconstructed-prep`, commit
`93d42a783d7f3c0c5da16ece069dd440802b289e`. GitHub reverse-fetch returned the
same commit and the same SHA256 for all five changed source, test, protocol,
and task files. `main` remains `ff0b7d9c29677f00e2ee6d634c2b17c5460ed285`;
it was not changed or merged.

On `lh4090-node031`, using pinned Python 3.12.14, `py_compile` passed and the
combined pinned suite passed **46/46** (R3 trainer tests, Protocol188
four-process run-root tests, and Protocol189 tests). Logs are preserved as
`pinned_pycompile.log` (SHA256
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`) and
`pinned_unittest.log` (SHA256
`e6d56cecddfea724ceff173fda7fafb33d1510809dcf1a19c879378488ad3db4`).

One fresh four-rank rehearsal ran at `2026-10-05T08:21:47Z` and completed in
27.43 seconds. The Protocol189 executor SHA256 is
`7f8b69c807a784b88dda8361e5956ccecaecae131915710a931d86222e381bce`; the
worker SHA256 is
`64c7a38b6610d19ef9d0897ce033225a03f5cfc9720315b1f8fd1855fdef95a1`; the
unchanged trainer SHA256 is
`85db9206cf151626d317a053b4bc85d7f788e40c89832bc368fca28e0b4aec0f`. It
invoked the actual frozen `r3_train_sft.train()` path from
detached base `35cd6df836a0ded088a5f9dc01c8762868f8e60a`, passed the shared
run-root claim/broadcast on all four ranks, and stopped at trainer line 621,
immediately before `AutoTokenizer.from_pretrained`. The requested `nccl`
initialization was intercepted as CPU/Gloo; CUDA remained uninitialized on
all ranks. Each rank attested the same boundary, zero tokenizer/Qwen loader
calls, no real `RUN_STARTED`, and zero model loads/forwards, generation,
optimizer updates, critic, teacher, or endpoint trajectories.

The Protocol189 execution sidecar SHA256 is
`8ff6a962c87b6c20c8493814175d220806cf8d846731f1ba19114a74a99f6f5d`. The
combined parent attestation SHA256 is
`29dffd0365cf7c3e680b8a8daa029f280da54925a13eb3d3a90ab2c475660b01`; the
raw torchrun output SHA256 is
`557e4f99a03be317c836f9511cfb0d0e93e81268a7ec0a60a4f482d59470a5a1`. Four
rank records are separately retained: rank0 `abf970cd48795c707ea0cca423cc8bce58beec74f55220e37cbf8a8f881c2ec6`,
rank1 `26fee035cf5ae951cb56fbbe77c5225375c6388d2e3b47d179dca5c325facc41`,
rank2 `8871b3dc2944347a00c96346c6b42e4918e89d4abeead15ad2e10d6bc2304afd`,
rank3 `5bc85a7816ea2ed915a3aa321d802d9e63fadd878376a75b714a9614981e1ceb`.
The synthetic-only scratch marker SHA256 is
`c2fb62fde7af6e91a4158e2fb340597ef9996b5dfa7a1c38646741caad907183`. The
Protocol187 sidecar remains byte-identical at SHA256
`bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae`, and its
historical `RUN_STARTED.json` remains at SHA256
`3ff3de56af084ff96d9559b91bca5501415d7eaf72d8126946356ea9ee11f677`.

The preflight audit recorded `/mnt/data` free bytes `1,313,814,700,032`,
reservation `50,000,000,000`, projected free `1,263,814,700,032`, and guard
`1,100,000,000,000`; the post-rehearsal audit recorded free
`1,313,814,654,976` and projected `1,263,814,654,976`. A later read-only
snapshot after tests recorded free `1,313,814,638,592`. All eight RTX4090s
were at 0 MiB; the related-process list was empty; the real Protocol189
training and endpoint roots remained absent. The exact byte-copied evidence is in
[`docs/evidence/r3_text_reconstructed_20261002/status/protocol189_premodel_20261005/`](evidence/r3_text_reconstructed_20261002/status/protocol189_premodel_20261005/).

This establishes the four-rank shared-root claim and pre-model stop boundary
under CPU/Gloo only. It does **not** qualify NCCL/GPU behavior, Qwen loading,
memory fit, optimizer execution, SFT quality, or endpoint capability. The
closeout explicitly records `training_authorization_created=false`,
`execution_authorization_created=false`, `dispatch_claim_created=false`, and
`endpoint_result=NOT_AVAILABLE`. Protocol189 is closed, and any future SFT
run requires a distinct reviewed protocol and separate explicit authorization.

## Incident-to-asset note

The Protocol187 incident was a shared-filesystem ownership race: every rank
checked one root before rank-zero ownership was established. The transferable
repair is to retain a single-process prelaunch absence guard, then perform
exactly one exclusive rank-zero claim after process-group initialization and
broadcast its result to every rank. Partial state is evidence, not garbage;
never auto-delete or reinterpret it as resumable. Protocol189 adds a true-path
boundary rehearsal so that ownership and the point-before-load are tested
together without consuming a model-call attempt.
