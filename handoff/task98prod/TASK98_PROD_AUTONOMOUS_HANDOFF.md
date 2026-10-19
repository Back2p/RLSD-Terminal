# Task98-PROD autonomous handoff

## Final authoritative status (2026-10-20)

Task98-PROD is closed for the currently authorized work. Attempts 01, 02,
and 03 have consumed the complete three-claim budget. The requested full
M0 -> expanded SFT -> M2-prime -> GRPO5U/80 -> DEV40 chain did not complete.
Do not resume attempt-03, manually continue its merge, use its adapter as a
new run, create a fourth claim, or start evaluation. There is no Task98 DEV40
score; the result is `NOT EVALUATED`, not 0/40.

Attempt-03 did complete its SFT stage: 34/34 Trainer updates, 34 underlying
AdamW post-step applies on each rank 0-7, 265 positive Action examples, 7
zero-gradient padding rows, 26,654 real Action tokens, all eight rank digests
changed, and a valid adapter receipt/tree. It failed before merge staging
because the controller retained the exact eight-UUID `CUDA_VISIBLE_DEVICES`
required by the following GRPO stage while the in-process CPU merge executor
requires that variable to be empty. Failure receipt SHA256:
`f70b66b65e7ac4268eaeffb5e636ad92ca4f5efd72f40690df5e051694b95a4d`.
SFT receipt SHA256:
`311ca846daec7b78793c29f3d471c464c77cb1d2122807f0af53be5f93f07fc8`.

Post-exit snapshot at 2026-10-19T23:19:08Z: no Task98/Ray/torchrun worker;
all eight GPUs 0 MiB; `/mnt/data/ywj` free 730,210,590,720 bytes; RAM
available 526,296,768,512 bytes. No other user's processes or containers were
touched, and no cleanup was performed.

The confirmed causal analysis, raw evidence paths, and a non-authorizing
future repair direction are recorded in
`evidence/TASK98_PROD_ATTEMPT03_MERGE_ENV_FAILURE_RCA.md`; concise final
status and scientific interpretation are in `TASK98_PROD_FINAL_CLOSEOUT.md`.
Any future production run requires a separate Supervisor decision that
changes the exhausted claim budget. Preserve all three attempts unchanged.

## Prior attempt-03 prelaunch handoff (historical; superseded below)

Attempt-01 and attempt-02 are consumed and permanently sealed. Attempt-01
failed during SFT Trainer startup before a training batch. Attempt-02 completed
fresh SFT (34 optimizer updates) and M2-prime merge, then failed in GRPO
preflight because the controller process inherited an empty
`CUDA_VISIBLE_DEVICES`; the SFT child had configured GPU UUIDs only in its
own environment. Its failure receipt SHA256 is
`149ef4237fcc6e5a04ee21a9de417c01acdfec2cd17b96e4cf542662b2540859`.
There was no GRPO stage claim, GRPO generation/rollout/update, evaluation
claim, or evaluation trajectory. Do not resume attempt-02 or reuse its output
as a new attempt's model.

Attempt-03 is the final permitted independent full-chain claim. The current
narrow candidate validates, before any claim-budget/path side effect, that
the controller `CUDA_VISIBLE_DEVICES` exactly equals the frozen ordered eight
GPU UUIDs and binds the result into the preclaim report. The execute-time
fresh preclaim repeats the check. The controller must be launched with this
same UUID list; no scientific setting changes. Candidate local model-free
tests report 30 pass and one expected local skip (missing torch/accelerate),
with syntax and diff checks passing. This is not pinned-server qualification.

Next: commit and push a direct child of `af2640b`; verify commit and files from
GitHub; deploy it to a new immutable server source root; run the complete
pinned Python 3.12.14 suites; inspect resources and attempt-03 path; run a new
live model-free preclaim with the exact UUID environment; only after every gate
passes, publish/reverse-verify/install a new attempt-03 authorization and
dispatch once. Any failure after the attempt-03 claim is terminal; no fourth
claim, retry, or resume is allowed. If a preclaim gate fails before a claim,
repair only a proven in-scope engineering defect and requalify without creating
any claim.

## Goal and hard boundaries

Deliver one evidence-backed Task98 chain: frozen M0 -> expanded SFT -> a new
M2-prime merge -> five-update/fresh-80-rollout plain GRPO -> one frozen DEV40.
The current best fully evaluated historical model remains Task86 M3 at 24/40
(60%); Task96 Hindsight is 8/40 (20%). Task98 DEV40 is repeatedly observed
in-pool exploratory evidence, not blind generalization or statistical
significance. No score is promised.

Do not change scientific fields, use DEV in training, reuse/overwrite old
Task83/86/88/89/90/95/96/97/98/98R artifacts, touch other users' containers or
processes, delete historical data to satisfy a resource gate, or edit `main`.
An individual consumed claim is never retried/resumed. Issue #17 permits at
most three independent full-chain training claims (initial plus two
evidence-backed engineering replacements) and at most two full evaluation
claims (one technical replacement only after a sealed evaluation failure).

## Historical attempt-01 failure and attempt-02 recovery (superseded by final status above)

The genuine preclaim and canonical authorization for commit
`daff16fe22ecba6daea47ec225c06219375e535e` passed, were reverse-verified, and
the one-shot `attempt-01` full-chain claim was consumed. The training process
is terminally sealed as `TASK98_TRAIN_CHAIN_FAILED_CLAIM_CONSUMED`; do not
resume or retry attempt-01. Its claim SHA256 is
`f566db0fa8a7ce7b5185bb2e506217fa25344ce159523bdad165d2f05223bbc2`.

Failure occurred during SFT Trainer startup, after all eight ranks loaded M0,
but in `Trainer.on_train_begin` before the first training batch. All eight
ranks hit `AttributeError: 'AcceleratedOptimizer' object has no attribute
'_optimizer_step_post_hooks'` while the audit callback registered a PyTorch
post-step hook on Accelerate's wrapper. No SFT receipt/events, forward,
backward, applied optimizer update, merge, GRPO, or DEV40 was produced. The
failure receipt SHA256 is `ddc1422ef35773f1fb72411db0da57e0517959a2e5e145ac9696bc074729742d`;
the immutable SFT torchrun log SHA256 is
`eaf04e237b5a334def30ecd99c069c67e00d17b143a7b96407bbe4979a83c77d`.
All Task98/rank processes exited and GPUs were released.

The pinned Python 3.12.14 runtime (PyTorch 2.7.0+cu128, Accelerate 1.8.1)
was independently inspected and exercised in CPU-only mode. The Accelerate
wrapper exposes a hook method but has no PyTorch hook registry; its
`step()` delegates to its underlying `torch.optim.Optimizer`. Registering on
that underlying optimizer produced exactly one post-step callback and the
expected toy parameter update with CUDA uninitialized. The current narrow
source repair registers on the underlying optimizer (or the optimizer itself
when unwrapped), records both wrapper and hook-target types, and adds a test
through the real AcceleratedOptimizer wrapper. Local Python 3.14.6 suite:
28 tests run, one skipped because this Mac lacks torch/accelerate; the pinned
server must run the regression and complete suite before attempt-02.

Attempt-02 is the only next safe candidate: a new commit and immutable server
source directory, exact scientific-config/data/model identity, all relevant
pinned CPU suites, fresh live preclaim, a new attempt-02 authorization
published and reverse-verified from GitHub, then a fresh M0-to-SFT chain. The
remaining budget is at most two independent full-chain claims total
(attempt-02 and attempt-03), each one-shot; no score-driven replacement.

## Earlier implementation state (historical; superseded above)

- Repository: `Back2p/RLSD-Terminal`.
- Isolated worktree: `/private/tmp/task98r-production-integration-20261019`.
- Branch: `codex/task98-prod-20261020`.
- Starting commit: `54c682575b6aedf1a250a83b90a2055b9c35c96f`.
- Task98-PROD implementation and evidence files are isolated under `handoff/task98prod/`; `SHA256SUMS.txt` covers all package files except itself and ignored Python bytecode caches.
- A GRPO master-authorization/worker-validator mismatch was found and fixed:
  `sft_config_sha256` is now checked at the GRPO stage as it is in the master
  authorization; the negative regression rejects both omission and tampering.
- The first actual pinned-server preclaim on `97505e5f` stopped before
  resources/Ray because the SFT validator requires a config-digest environment
  binding that the model-free preclaim did not set. This was fixed narrowly by
  binding the exact Task98 SFT-config SHA for the validation call, restoring
  the environment afterwards, and rejecting conflicting values. Two new local
  CPU regressions cover this path; the follow-up source still needs a new
  immutable commit/deployment and a complete pinned-server rerun.
- Earlier local model-free suite: 18/18 PASS under Mac Python 3.14.6, plus
  `py_compile` and `git diff --check`. This is not the pinned production
  runtime or a real model run.
- No Task98 claim, attempt/run root, model call, generation, optimizer,
  checkpoint/export, merge, or evaluation has been created or run.

## Earlier preclaim diagnoses (2026-10-20; superseded by latest state above)

The immutable `92a22fd8c624d0a9a0bbabcf248734ac408436e9` server source passed
the pinned Python 3.12.14 CPU regressions (20 Task98-PROD + 31 Task98R
integration + 6 Task98R runner/control + 4 Task98 base = 61/61) with the exact
frozen dataset, manifest, and eight `PYTHONPATH` roots. Its true model-free
preclaim advanced through SFT, GRPO, and runtime checks, then stopped at a
false-negative evaluator split assertion. The loader returns 20 task rows
(TRAIN10+DEV10); the frozen manifest is 40 unique slots across exactly DEV10,
four slots per task. Dataset, split, and manifest identities match their
frozen hashes, and TRAIN/DEV are disjoint. The bug was the assertion that all
loaded rows must equal DEV10, not an input identity mismatch.

An isolated candidate fix requires exact TRAIN10+DEV10 loaded rows, disjoint
TRAIN/DEV identities, and the frozen 40 unique DEV slots (four per held-out
task). It was committed and reverse-verified as
`ae5cdb4230e500c3c41c244492ca531e5207cdc2`; pinned regressions passed 63/63,
then preclaim found that the Task86 harness, not the Task98 M3 reference
adapter, exports the actual `N20_EVAL_CORE` path. The current candidate uses
the loaded harness path and verifies it against the frozen SHA; it passes
24/24 local tests and awaits a fresh immutable commit/deployment, full pinned
tests, and a new preclaim. No preclaim status artifact, training claim, run
root, model activity, or generation was created by the failed preclaim. No
claim is allowed until all current server gates pass.

## Historical read-only server snapshot (stale; refresh before any gate)

At `2026-10-19T21:30:43Z` (2026-10-20 05:30:43 Asia/Shanghai), host
`lh4090-node031` reported the exact eight frozen GPU UUIDs, 0 MiB on all cards,
no compute-app rows, no Task98/torchrun process matches, about 526.5 GB
available RAM, and 747,531,743,232 bytes free on `/mnt/data/ywj`. The Task98
experiment root and candidate source roots were absent at this check. This is
a time-stamped snapshot only; refresh before each actual gate and launch.
No container was inspected or modified.

## Historical actions from the SFT-hook repair (completed; superseded)

1. Run local tests, syntax checks, and diff checks for the SFT hook repair;
   update package SHA256 inventory and the attempt-01 incident note.
2. Commit/push as a direct child of `daff16f`; reverse-verify the commit,
   parent, changed paths, and exact file contents from GitHub. Do not amend or
   force-push.
3. Deploy the exact commit into a new immutable server source directory and
   run the complete relevant pinned Python 3.12.14 suites, including the real
   CPU AcceleratedOptimizer hook regression. Refresh GPU, RAM, disk, process,
   and attempt-root state; then run a fresh model-free attempt-02 preclaim.
4. Only if every gate passes, create the attempt-02 auth bytes from that fresh
   persisted report, publish and reverse-hash-verify them from Issue #17,
   install exact bytes, then launch exactly once. Fresh execute repeats live
   gates before consuming claim.
5. Follow SFT -> merge -> GRPO -> frozen DEV40. At any consumed-claim error,
   prove all task processes exited, preserve evidence, and only use an unused
   independent replacement if the cause is proven and fixed. No resume or
   retry of any individual claim.
6. Seal terminal closeout and hashes; keep this handoff updated for any
   session interruption.

## Exact activity boundary

Before a successful `execute` claim: no model load/forward, generation,
optimizer update, merge, endpoint trajectory, or training run root. The
model-free Ray child is CPU-only (`num_gpus=0`) and must restore the parent
environment. SFT is the first production model load, after master claim
consumption. A fully valid training receipt is required before the separate
DEV40 claim. No endpoint is triggered by training reward or interim score.
