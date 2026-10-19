# Task98-PROD preclaim gate

Status at this revision: `IMPLEMENTATION_CANDIDATE / SERVER GATES NOT YET RUN`.
This is not `GO`, not a training authorization receipt, and not evidence that
the real Qwen3-8B chain completed.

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

One discovered integration defect was fixed before any claim: the GRPO stage
validator originally did not expect the SFT-config SHA that the master claim
already bound. The validator now requires the same `sft_config_sha256`, with a
negative regression for missing or altered SFT-config identity.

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
temporarily bound it. No claim, Task98 run root, model load, generation,
optimizer, merge, or endpoint was created. A narrow fail-closed fix and two
regressions are now in the candidate follow-up; they must be committed,
deployed to a fresh immutable source directory, and revalidated on the pinned
server. Current state remains `BLOCKED / NO CLAIM`; do not treat the earlier
GPU/RAM/disk snapshot as a current gate.
