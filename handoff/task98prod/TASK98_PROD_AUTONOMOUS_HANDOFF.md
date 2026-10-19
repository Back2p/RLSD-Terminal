# Task98-PROD autonomous handoff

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

## Latest continuation state (2026-10-20)

Commit `928064090e2e79be79a118f6f40faf9987a9c4db` was pushed as a direct child
of `e8b2381ed9b45dcade84d0b774b32fbde885dbd6`, reverse-verified from GitHub,
and materialized in a new immutable server source root. Its pinned Python
3.12.14 suites passed 66/66 after correcting one test-command `PYTHONPATH`
omission; all 22 package hashes matched and the detached source checkout was
clean.

The next genuine CPU-only preclaim reached a real local Ray child but failed
while the driver attempted to deserialize a child exception:
`ModuleNotFoundError: No module named 'task98_raychild_probe_preflight'` inside
Ray's serialized-exception recovery. Therefore the underlying child exception
and its cause are `UNKNOWN`; the output does not prove the source check itself
failed. The preclaim invocation also had two mistakenly typed parent
`PYTHONPATH` roots (`20260927` instead of the frozen `20260926`); this run is
not accepted as qualification. A read-only post-run check found no Task98
attempt/run root or claim, no remaining Task98/Ray worker process under this
user, and all GPUs still at 0 MiB. No model load, generation, optimizer,
merge, or evaluation occurred.

The current uncommitted follow-up keeps the CPU-only probe fail-closed while
catching child exceptions inside the Ray task and returning only primitive
diagnostics (type/module/message/traceback and zero-activity counters). The
driver then rejects the failure status and surfaces that diagnostic rather
than allowing a dynamically loaded exception class to cross Ray's pickle
boundary. A new CPU regression reproduces a dynamically named
`PreflightError`; the local Task98-PROD suite is 26/26 PASS. This is an
observability/fail-safe correction, not proof of the underlying child gate.

Current local changes are not committed or deployed. Next: update evidence and
hashes; run local checks; commit/push as a direct child of `9280640`; reverse
verify on GitHub; deploy into a new immutable server root; run all pinned
Python 3.12.14 suites; refresh resources; invoke the genuine preclaim with the
exact frozen eight-root `PYTHONPATH`. No training claim or model activity is
permitted until that preclaim completes with all gates PASS.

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

## Next actions from the current local follow-up

1. Finish the structured Ray-child failure diagnostic documentation and
   package checksums; run local tests, `py_compile`, and `git diff --check`.
2. Commit and push the exact follow-up as a direct child of `9280640`; reverse
   verify parent, branch, changed paths, commit, and file hashes from GitHub.
   Do not amend or force-push.
3. Materialize that exact source commit into a new immutable server source
   directory; verify `git rev-parse`, clean status, and every source hash.
4. Under pinned Python 3.12.14 and the frozen dependency/PYTHONPATH setup, run
   all applicable Task98-PROD/Task98/Task98R CPU suites. Refresh GPU, RAM,
   target-volume, process, and output-root state, then execute `--mode preclaim`
   only. It must prove source/input/trainer/evaluator/live-resource/CPU-Ray and
   zero-activity gates without a model or claim.
5. If and only if the server preclaim returns all-gates PASS, create the
   canonical authorization bytes, publish them to Issue #17, fetch them back,
   verify exact bytes/SHA, install those bytes, and immediately repeat the
   complete live preclaim within `execute` before its exclusive master claim.
6. Follow SFT -> merge -> GRPO -> evaluator in order; write Issue #17 progress
   at completed stages. On any consumed-claim error, first establish the
   process tree is stopped, preserve evidence, classify root cause and only
   consider a permitted fresh independent replacement if the cause is proven
   and fixed. Never resume an individual claim.
7. Seal terminal closeout and hashes; leave a complete handoff if the
   conversation or process is interrupted.

## Exact activity boundary

Before a successful `execute` claim: no model load/forward, generation,
optimizer update, merge, endpoint trajectory, or training run root. The
model-free Ray child is CPU-only (`num_gpus=0`) and must restore the parent
environment. SFT is the first production model load, after master claim
consumption. A fully valid training receipt is required before the separate
DEV40 claim. No endpoint is triggered by training reward or interim score.
