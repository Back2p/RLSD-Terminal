# Formal v2 Materialization Amendment

Status: `BLOCKED_BY_DATA_GATE`

This append-only amendment records the outcome-free materialization attempt for
Formal v2. It does not authorize training or evaluation.

## Frozen inputs and boundary

- Parent design commit: `6b8a4c1f2f32afb3f402d10c8dff1d996719150f`
- Frozen preregistration commit: `9be792471075425e4ca64618e8b661465c08754b`
- Dataset revision: `obiwan96/endless-terminals@26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Generation salt: `formal-v2-hierarchical-v1`
- Candidate recipe SHA256: `bfd8ee6aa89899d9da5900d47e7b09d97572e60aae5325baa21dc3a36db441f8`
- Candidate count: `36` exactly; first attempt produced 30 and a same-recipe continuation produced the remaining 6 before any reward screening.
- Historical exclusion manifest SHA256: `6ad9f9298d3038f2d52604913c046071e116c91975e89f7072852d1c9ab56c7d`
- Historical exclusion boundary: 86 task identities and 649 artifact hashes; candidate ID/hash collision check: PASS.

## Structural gate

All 36 candidate definitions were materialized and processed with no model
reward, teacher, critic, or optimizer. The structural build result was:

- 26/36 `BUILD_PASS`
- 10/36 `BUILD_FAILED` due to malformed definition sections, shell/runtime
  incompatibilities, or an unresolved external `docker:` bootstrap reference
- 4/36 passed both candidate initial and final pytest checks in the built SIF
- 22 built candidates did not pass the final verifier because their generated
  bundle has no reference/student action yet; this is not converted into a
  reward or a model-screening result.

The structural result artifact is
`docs/evidence/formal_v2/formal_v2_structural_verifier_results.json` with SHA256
`20e04e60006f25311c6fdef0ff1c1bd49b415261071f1a51fa2e0c85fa818e75`.

The candidate-definition manifest is
`docs/evidence/formal_v2/formal_v2_candidate_definition_manifest.json` with
SHA256 `2a41bb133d0551581f246248b2f45b4e8ccec47c6a0ae6d8a9f613ca4488c505`.

## Stop condition

The preregistered Phase-3 data gate requires at least 14 verifier-valid tasks
before reserving blind identities. Only 4 passed the actual initial+final
verifier contract in this run, so the gate is `DATA_GATE_FAILED`. No blind
identity freeze was created, no blind task received reward or a guideline, and
no candidate reward-screening rollout was started.

A separate single-candidate attempt to construct a verifier-capable Ubuntu
22.04 layer timed out in project-owned Apptainer `apt-get` I/O and was normally
terminated. It produced no usable image and no system-level change. The
existing 26 build-pass SIFs are retained as server evidence; no checkpoint or
scientific asset was deleted.

## Explicit non-actions

- Formal-v2 optimizer updates: `0`
- Formal-v2 training: `NOT_STARTED`
- Blind reward/evaluation trajectories: `0`
- Blind guideline generation: `0`
- Candidate reward screening: `NOT_STARTED`
- Final evaluation: `NOT_STARTED`
- Existing Formal v1/Task 11/13/14/15/16 assets: unchanged
- Files deleted: `NONE`
- Other-user processes or system configuration: untouched

The materialization is therefore not `READY_FOR_FORMAL_V2_EXECUTION`. A future
continuation must be an explicitly append-only engineering amendment addressing
the verifier-valid candidate gate; it must not reuse this blocked attempt as a
blind or outcome-producing result.
