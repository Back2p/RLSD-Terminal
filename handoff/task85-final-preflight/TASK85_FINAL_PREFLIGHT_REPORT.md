# Task85 Final Preflight Report

**Result: `BLOCKED` — not ready to request GPU authorization.**

This final pass performed only read-only server inspection, source copying into
the new review directory, static checks, and CPU-only tests. It did not load a
model, start CUDA/Ray/vLLM, generate rollouts, train, update an optimizer, or
run endpoint evaluation. No Task85 claim or run root was created. Task83's
historical run directory and model assets were not modified.

## A. Runtime and source identity

### Python environment and CPU validation

The Task83 V2 execution plan identifies the actual interpreter as Python
3.12.14 at
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`. The recorded package
fingerprint is `881b318570951348ba43f99f1f13cdc9a32ed439d3af6d06f9bf2edc3d942c35`;
the Python executable SHA256 is
`f7c6210eb40fadcd3c2889dddd24a15fc2c9f926aec5a03bf9da66e12d581526`. The
recorded versions include torch 2.7.0+cu128, transformers 4.53.0, tokenizers
0.21.2, Ray 2.44.0, vLLM 0.9.2, pyarrow 20.0.0, and pytest 8.4.1.

The Task84-R2a candidate's full 64-test CPU suite was rerun with this exact
Python 3.12.14 environment in an isolated temporary test staging directory,
with CUDA hidden and offline/model-free settings. Five additional Task85
composition/manifest tests were added; the combined result was **69/69 passed**. The 15
candidate Python files also passed syntax compilation. An import-only check
loaded the actually selected nested FSDP module from the composed source tree
with `CUDA_VISIBLE_DEVICES` empty; its resolved path/hash and the
`broadcast_to_inference_engines` signature matched the versioned sync caller.
No model was instantiated and no distributed runtime was initialized. These
checks do not certify real FSDP/NCCL behavior.

### Baseline and candidate composition

The Task83 V2 source snapshot was copied read-only into this branch's
`source/task83_v2/skyrl-train/skyrl_train/`; the runner, preflight, N20 trainer,
and environment adapter are separately preserved under `source/task83_v2/`.
The Task84-R2a accepted candidate source files were overlaid into a second,
independent tree at `source/task85_composed/skyrl_train/`. No server source
tree was edited.

Task83 provenance identifies SkyRL commit
`fc591709e31e215c0147db748cb03208bb1c9e8b`, execution-plan canonical SHA256
`a963cada0ddd09f28162b8208bb06af3253b85b1943e0105afd089bb448d12de` (plan
file SHA256 `a9ecfba42cab274ed703fb7a6c951d6b96cf0c334cec5d64f688fe343fb4a8af`), and
resolved-config canonical SHA256
`c5dcd6c813073c848108ec7cf501b31bc6611a8daefa01fa2f81382ae3db8b26` (resolved
file SHA256 `8c6077f95c7a582d876fad0b03c0a0d17a4753ba2a5b368e1c71473c6f01a430`).
Excluding generated `__pycache__`/`.pyc` artifacts, the base source tree
contains 49 files / 480,869 bytes and has canonical tree digest
`ce8dbb6a52cc65199e31e61cafe5a55e621cc668c1587b91ebe00d1737acc055`.
The exact Task84-R2a candidate overlay has 15/15 SHA256 entries matching its
accepted checksum file. For the actual Task83 import path, the Task85 composed
tree places the exact accepted flat FSDP worker bytes
(`cf73c2a6…`) at the nested path selected by `main_base.py`. This changes only
the independent composition tree; the source baseline and Task84 handoff are
untouched. The composed source tree has 51 files / 607,989 bytes and canonical
tree digest
`180ccf266eae5d7201c057188c50446b408c877fbd9d079159a572ae81253ec3`.
Definitions and per-file hashes are in `TASK85_SOURCE_IDENTITY.json` and
`source/*SHA256SUMS.txt`.

### Import-path resolution (model-free only)

Task83 `skyrl_train.entrypoints.main_base` imports
`skyrl_train.workers.fsdp.fsdp_worker` (nested path), whose baseline method
does not accept the diagnostic keyword passed by R2a `weights_manager`. The
accepted R2a flat module's worker method does accept it. To form the requested
Task85 candidate composition without modifying either historical tree, the
exact accepted flat file bytes were mechanically placed at the nested path in
`source/task85_composed/`. Three CPU AST/identity tests verify that the
entrypoint selects this path, the selected source has the accepted candidate
hash, and the worker signature and manager keyword agree. A CUDA-hidden import
with the exact Task83 interpreter resolved to the nested file and reported the
expected hash and signature. This resolves the Python-path/API mismatch at the
model-free composition level. It does **not** prove FSDP actor construction,
Ray dispatch, NCCL collectives, or real vLLM synchronization.

The frozen execution plan's `trainer_argv` directly invokes the N20
`runtime/n20_exec/turn_credit_pilot_train.py`; its file hash matches the
recorded `TASK83_TRAINER_SHA256`. The Task83 runtime's import attestations do identify the actual selected
`workers/worker.py` and PPO utility hashes. However, overlay inventory entries
and actual imported module paths are different evidence layers. The exact
per-module paths and hashes are recorded in the source identity file; they
must not be conflated.

### Scientific configuration identity

The proposed diagnostic retains Task83's Qwen3-8B merged-SFT initialization,
seed 17, H8, task-major 4×4 rollout batch, temperature 0.7, top-p 0.95,
max 4096 new tokens/turn, max prompt 36,608, TP4/SP2, LR `1e-6`, KL
coefficient `0.001`, token-mean reduction, Adam betas `(0.9, 0.999)`,
weight decay `0.01`, and max gradient norm `1.0`. No scientific hyperparameter
change is proposed. The Task85 work-volume boundary is different by design:
16 B0 rollouts → one update → 16 fresh B1 rollouts, then stop. A Task85
resolved config and execution bundle have not been created or authorized; the
Task83 resolved config is a reference, not a Task85 authorization.

## B. B0/B1 manifest

`TASK85_B0_B1_MANIFEST.json` freezes the first four tasks in the original
Task83 N20 first-update order, without consulting reward: `86043975`,
`1ae11682`, `7a8866ec`, `d4f2a584`. Each appears once in B0 and once in B1,
with four explicit rollout slots per batch. Therefore B0/B1 have 4/4 task
overlap by design, while all 32 rollout UIDs are unique. Reusing the same
task/environment set provides a paired pre-/post-update behavior check; B1
does not reuse B0 trajectories. B1 requires fresh rollout UIDs and newly
initialized environment sessions against the same frozen SIF bytes.

All four environment identity digests were recomputed from the declared
canonical JSON rule and source fields. This caught and corrected one stale
digest for `task_000000_7a8866ec` before publication; its recomputed SHA256 is
`c4f8b382b9a0f42d20be58da2a4c9ca5e5cb9258b7edcb96129ae2e23a77215f`. The
added CPU tests now recheck every digest and the slot/order/UID invariants.

The manifest binds each task to its exact SIF SHA256, task-tree SHA256,
environment class, source commit, dependency strategy, timeout, token budget,
seed 17, order, and computed environment identity. It is marked
`FROZEN_FOR_REVIEW_NOT_AUTHORIZED`; it is not a launcher input permit.

## C. Resource gate

The live server snapshot at `2026-10-17T09:11:18Z` and proposed numerical
thresholds are in `TASK85_RESOURCE_BUDGET.md`. All eight RTX 4090s reported
zero allocated memory and no NVIDIA compute-app PID was listed; GPU 7 showed
1% utilization, so the snapshot was not wholly idle. The running `/verl`
container has a Docker device request for all GPUs (`Count=-1`); hence
exclusive use is not established. No run was started.

The available disk was 929,280,647,168 bytes. The proposed pre-run gate is
1,100,000,000,000 bytes free, preserving a 1,000,000,000,000-byte post-run
floor plus a 100,000,000,000-byte write/uncertainty reserve. The snapshot is
170,719,352,832 bytes below the pre-run gate and 70,719,352,832 bytes below
the retained floor. No cleanup was performed. This independently blocks any
request to start now.

The frozen Task83 config has `ckpt_interval=0`, `hf_save_interval=-1`,
`update_ref_every_epoch=false`, `resume_mode=none`, and
`turn_credit.save_final_export=true`. The frozen execution plan's
`trainer_argv` directly invokes
`runtime/n20_exec/turn_credit_pilot_train.py` (SHA256
`001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`); this
is the exact N20 trainer file copied into the review bundle. There are no
periodic checkpoints or periodic HF exports. However, the actual N20
`TurnCreditTrainerMixin.train()`
calls `super().train()` and then invokes `save_models()` when
`save_final_export` is true. The R2a B0/U1/B1 path returns from the base
trainer after B1, but the mixin resumes after that return and still writes the
final HF export. Thus a successful run **does produce one full HF export**;
the historical Task83 export was 32,778,912,366 bytes. Additional rollout and
per-token identity/probability JSON evidence is expected; its exact byte size
is not measured or hard-capped. The proposed 100 GB write allowance covers
the known ~32.78 GB export with about 67 GB headroom for diagnostics and
transient output, but is not a proven upper bound.

## D. Runtime gates and evidence boundary

The accepted R2a candidate contains CPU-tested controls for the bounded
B0→U1→B1 sequence. G1 identity/action-region and G2 probability checks are
intended to persist failure evidence before preventing the affected optimizer
step. CPU tests prove the diagnostic helper and mocked call paths, not real
Qwen tokenization, production batch contents, FSDP rank behavior, or NCCL.

The review-only `TASK85_CONFIG_DELTA.json` records the unchanged scientific
fields and the bounded work-volume delta. No executable Task85 resolved
config or runtime bundle was made because the required resource gates fail.

The intended cap is exactly 32 fresh rollouts (16 B0 + 16 B1), exactly one
optimizer update, zero endpoint evaluations, zero critic calls, and zero
teacher forwards. B1 is not scored or used for another update. Any mismatch,
nonfinite/misaligned probability, failure to apply exactly one update, version
or sync mismatch, source/config drift, ownership ambiguity, or storage/memory
gate failure means persist evidence and stop; no retry, resume, or second
claim.

G4 must distinguish (1) payload ACK, (2) manager version, and (3) proof of
weights resident in vLLM. ACK/version alone do not prove resident weights.
No extra forward is proposed to manufacture that proof. If the authorized
path has no independent resident-weight attestation, report G4 as PARTIAL or
UNKNOWN and stop at that evidence boundary.

## E. Final disposition

| Gate | Status |
|---|---|
| Exact Task83 Python 3.12.14 environment identified | VERIFIED |
| R2a + Task85 composition/manifest CPU tests under that interpreter | PASS, 69/69 |
| Task83 base + R2a files composed in independent review tree | PASS, hashes recorded |
| Actual nested-vs-flat FSDP path composed correctly | PASS at source/import interface; GPU behavior UNKNOWN |
| Reward-blind B0/B1 manifest and SHA256 | FROZEN FOR REVIEW |
| Eight GPUs with zero allocated memory / no compute PID | OBSERVED, point-in-time; GPU 7 utilization 2% |
| Exclusive GPU reservation | **BLOCKED / not established** |
| Disk protection line | **BLOCKED / 170.72 GB short** |
| Task85 launcher/config/authorization/claim | NOT CREATED |
| Model calls / rollout / optimizer / eval this preflight | 0 / 0 / 0 / 0 |

**Overall: `BLOCKED`.** The import-path composition is resolved at the
model-free source/import interface; real FSDP/NCCL/vLLM behavior remains
unknown. Establish exclusive GPU availability and meet the storage gate
without deleting or altering unrelated assets. Then obtain separate explicit
GPU/one-shot authorization. This report itself grants none.
