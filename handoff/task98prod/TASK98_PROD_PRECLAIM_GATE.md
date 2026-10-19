# Task98-PROD preclaim gate

## Latest continuation: attempt-02 sealed; attempt-03 is last

Attempt-02 passed the fresh preclaim and consumed its independent full-chain
claim. Its SFT completed 34/34 updates and the M2-prime merge receipt was
created. Before any GRPO stage claim, the GRPO bundle builder rejected the
controller's inherited empty `CUDA_VISIBLE_DEVICES`. The SFT subprocess had
its own explicit frozen UUID list, but that child-only setting did not update
the controller environment later captured by GRPO. The failure receipt is
`TASK98_TRAIN_CHAIN_FAILURE.json`, SHA256
`149ef4237fcc6e5a04ee21a9de417c01acdfec2cd17b96e4cf542662b2540859`.
No GRPO rollout/generation, GRPO update, or evaluation claim/trajectory
occurred. The claim is consumed permanently; do not resume it.

The attempt-03 candidate addresses only this identified environment handoff:
the production controller preclaim now requires `CUDA_VISIBLE_DEVICES` to
exactly match the frozen ordered eight-GPU UUID list, before claim-budget
checks or path setup, and includes the binding in the preclaim identity so
the execute-time fresh preclaim must match. The same UUID list will be set on
the controller invocation. This changes no scientific configuration.
Attempt-03 is the final permitted full-chain attempt. It remains unauthorized
until the candidate is committed, reverse-verified, deployed immutably, all
pinned CPU suites pass, the fresh preclaim passes, and a new independent
attempt-03 authorization is reverse-verified and installed.

Latest status: attempt-01's genuine preclaim and authorization passed for
`daff16fe22ecba6daea47ec225c06219375e535e`, but the one-shot SFT startup then
failed and its claim is permanently consumed. See
`evidence/TASK98_PROD_ATTEMPT01_SFT_HOOK_FAILURE_RCA.md`. A narrowly repaired
candidate now registers the optimizer-step audit hook on the actual underlying
PyTorch optimizer rather than Accelerate 1.8.1's wrapper. Its local suite ran
28 tests (27 pass, one skipped for missing local torch/accelerate); the exact
real-wrapper regression still must pass in a new immutable pinned-server
source. This document's preclaim/resource result below is historical and is
not sufficient for attempt-02. Attempt-02 requires a new source commit,
fresh complete pinned suites, a fresh genuine preclaim and separately
reverse-verified authorization. No replacement claim has been created.

Historical note: commit `928064090e2e79be79a118f6f40faf9987a9c4db` passed its
pinned-server CPU suites (66/66), but its earlier preclaim failed while Ray
attempted to deserialize a child exception. That diagnostic has since been
fixed and superseded; it was before any claim or model activity.

## Frozen experiment contract

| Item | Frozen value |
|---|---|
| SFT source | Task97 certified TRAIN-only set: 48 unique trajectories, 265 Action examples, 26,654 Action tokens, 7 zero-weight padding rows; SHA256 `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`; manifest `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8` |
| SFT initializer | Frozen M0 tree `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`; receipt/config identities are checked from the actual files |
| SFT | 1 epoch, 8 ranks, batch 1/rank, accumulation 1, LR `5e-5`, AdamW, BF16, LoRA r8/alpha16 on q/k/v/o; expected 34 updates from the actual resolved loader; no intermediate checkpoints |
| Merge | Fresh attempt-specific M2-prime from this attempt's verified adapter plus frozen M0; distinct tree, shard/index audit, CPU structural load |
| GRPO | M2-prime initialization, seed17, 5 global updates, 80 fresh TRAIN10 rollouts, LR `1e-6`, KL `0.001`, temperature `0.7`, top-p `0.95`, H8, four rollouts/task, TP4/SP2; plain GRPO, critic/teacher/Hindsight/RLSD off |
| Evaluation | One fixed DEV40, frozen manifest SHA `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`; exactly 40 canonical slots, max 320 generation attempts, zero optimizer/critic/teacher |

## Stage executors and fail-closed behavior

The four production modules are present and callable: SFT worker,
M2-prime merge, GRPO worker/launcher, and DEV40 adapter. The controller binds
them to one immutable attempt root and requires real receipts between stages.
Before training claim, the model-free gate checks source/config/data/M0/SIF and
DEV identities, the actual HF SFT dataset path, resolved GRPO config, the
actual nested Task83 Ray-task serialization boundary, output-root absence,
GPU UUID/compute state, RAM, and the `/mnt/data/ywj` target-volume budget.

After SFT but before the GRPO stage claim, the GRPO launcher repeats a fresh
M2-prime tree/config check, resolved worker config check, actual worker startup
spy, actual local CPU Ray child check, and fresh resource gate. The per-attempt
GRPO plan and master authorization bind the same source/config/data/model
identities. This stage gate is not replaced by a mock test.

The evaluator preflight validates the actual final model tree and export
receipt, pinned Task86 evaluator reference and N20 core, DEV40 order, TRAIN/DEV
disjointness, strict parser/verifier setup, real target filesystem identity,
RAM/GPU state, and a fresh resource snapshot before its separate exclusive
claim. A legal full 40/40 receipt is never rerun because of its score.

Two integration defects have been found before any claim. First, the GRPO
stage validator originally did not expect the SFT-config SHA that the master
claim already bound. The validator now requires the same
`sft_config_sha256`, with a negative regression for missing or altered
SFT-config identity. Second, the real Task86 evaluation helper loads the
combined TRAIN10+DEV10 task-row dictionary while the frozen DEV40 manifest
contains only DEV task slots. The original preclaim incorrectly required the
row dictionary to contain only DEV IDs. A candidate fix now requires the exact
TRAIN10+DEV10 row set, disjoint TRAIN/DEV IDs, and exactly four unique frozen
DEV slots per each of the ten held-out tasks. This split check has local
positive and negative regressions; the candidate still requires immutable
server deployment and a full pinned-runtime rerun.

The `ae5cdb4230e500c3c41c244492ca531e5207cdc2` pinned regressions passed
63/63, and the genuine preclaim advanced beyond split validation but failed
while looking for `N20_EVAL_CORE` on the wrong module. The path is owned by the
byte-pinned Task86 paired-evaluation harness returned by
`reference._load_harness()`; the Task98 M3 adapter does not export that path.
The current candidate verifies the harness-owned path and checks its expected
SHA against the Task98-pinned value before recording the observed digest.
Local tests are 24/24. No claim or Task98 run root exists; the candidate still
requires immutable server deployment and a full pinned rerun.

## Resource contract

The training preflight uses the Task98 reserve, not the canceled historical
1-TB guard: 128 GiB base reserve + three 16,397,432,912-byte model-tree
allowances + 80 GiB evaluation reserve + 64 GiB effective guard. The SFT
preflight also requires at least 128 GiB available RAM. The evaluator checks
the filesystem containing its exact output root and requires 128 GiB base
reserve + two model-tree allowances + 64 GiB effective guard + 1 GiB logs,
plus the frozen RAM/GPU checks. Each stage refreshes live state; an earlier
snapshot is not a substitute.

## Gate result

On commit `97505e5f826f5e49e1dee6ae9879fbb90c83cd0e`, the pinned server Python
3.12.14 CPU suites passed 59/59 and all 22 package SHA entries verified. The
first real `preclaim` stopped before resource/Ray gates at SFT input validation:
the shared validator required `TASK98_SFT_CONFIG_SHA256`, but preclaim had not
temporarily bound it. This was fixed in `92a22fd8c624d0a9a0bbabcf248734ac408436e9`;
the pinned server suites then passed 61/61. With the complete frozen
`PYTHONPATH`, preclaim progressed to evaluator validation and found the
TRAIN10+DEV10 row-set assumption described above. That split fix was committed
as `ae5cdb4230e500c3c41c244492ca531e5207cdc2`; pinned suites passed 63/63 and
package hashes matched. The preclaim then showed the Task98 M3 adapter does
not own the `N20_EVAL_CORE` path; the Task86 harness does. Commit
`11bf6a225b713ea2bd277d701c71ae91f6f34ebd` corrected that ownership and its
pinned suites passed 65/65. Commit `e8b2381ed9b45dcade84d0b774b32fbde885dbd6`
then corrected the expected-harness-digest owner to the Task98 adapter; its
pinned suites also passed 65/65. Its genuine preclaim next rejected the CPU
Ray probe plan before calling `ray.init()` because `PATH`, `HOME`, `TMPDIR`,
`TEMP`, and `TMP` were missing. The current candidate binds the frozen stable
host PATH and private short-lived HOME/scratch paths; local Task98-PROD tests
pass 25/25. This candidate is not yet deployed to the pinned server. No claim,
Task98 run root, model load, generation, optimizer, merge, or endpoint was
created. State remains `BLOCKED / NO CLAIM`; refresh resources before another
preclaim.

## Latest pinned-server attempt

Commit `928064090e2e79be79a118f6f40faf9987a9c4db` was detached in a new
immutable source root on `lh4090-node031`; all 22 package hashes matched, the
checkout was clean, and pinned Python 3.12.14 suites passed: Task98-PROD 25/25,
Task98R integration 31/31, Task98R runner/control 6/6, and Task98 batch 4/4.
One initial test command omitted the Task98 runtime import root and failed at
test-module import; adding the correct frozen root made that suite pass 4/4.

The genuine preclaim then reached the CPU-only local Ray child but failed with
`RaySystemError: Failed to unpickle serialized exception`, whose fallback
traceback reported `ModuleNotFoundError: No module named
'task98_raychild_probe_preflight'`. The child exception's original type/message
is unknown. The invocation also had two incorrect parent `PYTHONPATH` path
roots (`20260927` rather than the frozen `20260926`), so it is not accepted as
qualification. Post-run checks found no attempt root, preclaim report, claim,
or lingering Task98/Ray process; GPUs remained at 0 MiB. No model activity
occurred.

The current local, uncommitted diagnostic change catches exceptions inside the
probe-only Ray wrapper, returns primitive error fields and traceback, and has
the driver reject that status with the details visible. A CPU regression uses
a dynamically named `PreflightError` to verify that no non-importable exception
crosses the Ray boundary. Local Task98-PROD tests pass 26/26. This diagnostic
change still requires commit, reverse verification, fresh immutable server
deployment, pinned suites, and a new genuine preclaim with the exact frozen
eight-root environment before any claim may be considered.
