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

The latest pushed implementation was `e8b2381ed9b45dcade84d0b774b32fbde885dbd6`.
Its exact pinned-server suites passed 65/65 and its package hashes verified.
A genuine, model-free production preclaim then reached the wrapped `ray.init`
boundary and failed closed before calling Ray because the CPU probe plan lacked
`PATH`, `HOME`, `TMPDIR`, `TEMP`, and `TMP`. No claim, Task98 run/attempt root,
model load, generation, optimizer, merge, or evaluation was created.

The current local follow-up adds those five exact runtime environment values to
the isolated CPU probe (`PATH` via the frozen stable-host policy; private,
short-lived HOME and scratch directories for the remaining paths), and adds a
regression that exercises the production `_preclaim_ray_probe()` plan builder.
The local Task98-PROD suite is 25/25 PASS; this is still not pinned-server
qualification and does not make the experiment ready to claim. The actual
preclaim defect was in the CPU probe envelope, not in the controlled SFT/GRPO
worker environment or scientific configuration.

Current local changes are not yet committed or deployed. The next required
steps are: finish the self-contained handoff and SHA256 manifest; run local
hash/tests/diff checks; commit and push a direct child of e8; reverse-verify
the commit and files from GitHub; deploy that exact commit to a new immutable
server source root; run all pinned server CPU suites; refresh live resources;
and execute a fresh model-free preclaim. Until that preclaim passes, status is
`BLOCKED / NO CLAIM` and no production model may load.

## Current implementation state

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
- Local model-free suite: 18/18 PASS under the Mac Python 3.14.6, plus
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

1. Finish this latest Ray probe environment fix's documentation and package
   checksums; run local tests, `py_compile`, and `git diff --check`.
2. Commit and push the exact follow-up as a direct child of e8; reverse-verify
   parent, branch, changed paths, commit, and file hashes from GitHub. Do not
   amend or force-push.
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
