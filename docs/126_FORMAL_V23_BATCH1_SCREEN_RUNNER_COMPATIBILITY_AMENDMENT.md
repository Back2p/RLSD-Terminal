# Formal v2.3 Batch-1 Screening Runner Compatibility Amendment

Date: 2026-09-24
Status: `PATCH_TESTS_PASS_MODEL_FREE_SERVER_PREFLIGHT_PENDING`

## Why this amendment exists

The committed Batch-1 freeze is valid, but the pre-existing H8 screening
runner only accepted the Batch-0 execution-manifest status/hash, 96 tasks, and
global ranks 1–96. Batch-1 is frozen as 32 tasks at global ranks 97–128 with
256 canonical keys. Running the old code against Batch-1 would fail before a
rollout. The frozen manifests are not edited to accommodate the old runner.

## Frozen inputs

- Freeze commit: `793ab56c412b81ee61deaf5df6455846c7c39d95`
- Batch-1 screening manifest raw SHA256:
  `27be029b8f9b1739498d0f307fc3e39e03145c6353fe972d0a01dd9d80bbf968`
- Batch-1 screening manifest canonical SHA256:
  `725eb2446aa48e5fd03f37e21ad28811f14b31f1c7a52b5c8be0e9e7d0509fd4`
- Type-manifest raw SHA256:
  `a9847d83d24d080fcf9a38acd417db08d90fa28328fb2efc7f662acd7aa335df`
- Qualification-manifest raw SHA256:
  `09d00b66c4ffd1faac41044a438b58e6adaf877d8f3e142ceaeb2e3ee44a2e3b`
- Source-resolution-manifest raw SHA256:
  `9430bcf250e3e65f0b1e8e697dd553c92413873893c291a70865c3d2290b3b48`

## Compatibility-only code change

The original runner SHA256 was
`7b9569258c8d591354b5416ccafec7743ae91fc5644c337cf6bf886319174156`.
The amended runner SHA256 is
`14805b87590054617fbc4295463eccd9c5d7330a2707636e304b1ddf124b4d23`.

The amended runner:

- accepts only the exact pinned Batch-0 or Batch-1 profile (status, canonical
  hash, task count, global-rank range, and 8-key-per-task lattice);
- keeps the frozen global seed formula unchanged and permits ranks only within
  the existing 1–256 screening universe;
- validates Batch-1 source/type/qualification/execution-manifest hash links,
  per-rank task/family/qualification/SIF identities, live source tree and
  metadata bytes, and live SIF bytes before importing Ray or requesting a model
  response;
- requires the frozen Batch-1 type and qualification manifests for Batch-1;
- provides `--validate-only`, which performs model-free identity/dependency
  preflight without creating the run output directory, initializing Ray/vLLM,
  or calling Qwen, and enforces the frozen 1.1 TB free-space guard;
- rejects any resumed ledger key or row identity outside the supplied frozen
  manifest.

The Batch-0 profile retains its original frozen hash, 96-task/rank 1–96 key
lattice, source-resolution contract, and seed outputs. The Batch-1 execution,
type, qualification, and source-resolution manifests remain byte-for-byte
unchanged. No task selection, family label, prompt, action/parser contract,
reward semantics, horizon, generation/context budget, sampling parameter,
stop string, seed, or rollout count changes in this amendment.

## Verification

- Focused runner compatibility, Batch-1 qualification, source-resolution,
  shared-runtime, TermiGen environment, and stdio lifecycle tests: **43 passed**.
- Both committed Batch-0 and Batch-1 execution manifests normalize in memory
  with their exact original ranks/counts/hashes; source files remain unchanged.
- The altered-status/key and missing-cross-manifest cases fail closed.
- Local `py_compile` and `git diff --check`: **PASS**.
- Frozen Batch-1 manifest hashes were rechecked after the patch and are
  unchanged.
- Qwen target-model calls, canonical Batch-1 outcomes, optimizer updates,
  critic calls, teacher forwards, and evaluation trajectories remain **0**.

## Required server gate before screening

Deploy the committed runner code to an isolated Batch-1 code directory, leaving
the stale checkout and its files untouched. Run the runner's `--validate-only`
mode against the committed Batch-1 manifests, the existing server source/SIF
assets, Qwen3-8B, runtime08/vLLM 0.9.2, and the frozen r2 relay/bundle. It must
report `MODEL_FREE_PREFLIGHT_PASS`, 32 tasks, ranks 97–128, 256 keys, seeds
70768–71023, and zero model/training/critic/teacher/evaluation calls. Only
then may the already-authorized 256-key Batch-1 H8 screening start.

If any source/SIF/runtime/model/manifest hash differs, stop without starting
Qwen. Do not modify any frozen manifest to make preflight pass.
