# Formal v2.3 Batch-1 Pre-Qwen Freeze Result

Date: 2026-09-24
Status: `BATCH1_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

## Scope and provenance

This seal copies and validates the already-produced, model-free Batch-1 freeze
evidence. It does not regenerate qualification, alter task identity, run Qwen,
or modify the frozen manifests.

- Repository base: `ae827fad7840e42326a0b0d36c7f65844f7841d3`
- Server: `lh4090-node031`
- Evidence source:
  `/mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924_r2/evidence`
- Repository copy:
  `docs/evidence/formal_v23/screening/batch_001_expansion/batch_001_pre_qwen/evidence/`
- Copy method: server-side evidence files copied byte-for-byte; SHA256 and byte
  counts were compared before and after transfer for every file.

## Transfer integrity ledger

| Evidence file (relative to `evidence/`) | Bytes | SHA256 |
|---|---:|---|
| `batch1_pre_qwen_freeze_summary.json` | 1,505 | `62bae48d7235fae6052769492f5a24e2bc89b4aac082402731da6b5bc3427b2b` |
| `build_attempts.jsonl` | 38,146 | `10ded80e9c217dce82ffbf44bcdae87038c82d7cb09d406b08e7c7d43ffcd486` |
| `candidate_dispositions.jsonl` | 312 | `bd6e660f610497c7fb625318f8a391bc7f423d95f63e647769c42b229ad4f999` |
| `events.jsonl` | 13,541 | `99798fe4c16a37009b9927cd84c7bd72ce8881273ab7172f3662c73e9235b72e` |
| `implementation_identity.json` | 2,304 | `f1750046186da59c2e7f3c04c20a6e4fc022952458fa3f7e2c09bd94af039a45` |
| `manifests/formal_v23_h8_batch1_candidate_type_manifest.json` | 26,909 | `a9847d83d24d080fcf9a38acd417db08d90fa28328fb2efc7f662acd7aa335df` |
| `manifests/formal_v23_h8_batch1_qualification_manifest.json` | 24,127 | `09d00b66c4ffd1faac41044a438b58e6adaf877d8f3e142ceaeb2e3ee44a2e3b` |
| `manifests/formal_v23_h8_batch1_screen_execution_manifest.json` | 188,511 | `27be029b8f9b1739498d0f307fc3e39e03145c6353fe972d0a01dd9d80bbf968` |
| `manifests/formal_v23_h8_batch1_source_resolution_manifest.json` | 63,949 | `9430bcf250e3e65f0b1e8e697dd553c92413873893c291a70865c3d2290b3b48` |
| `qualification_attempts.jsonl` | 285,298 | `8de99d378cbece4c41ceddf85095b4abd6ab279addd4be4d2a8808dfb1aba9e9` |
| `r2_offline_bundle_manifest.json` | 3,667 | `d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08` |
| `r2_runtime_identity.json` | 296 | `8fc564a679b87b9a9cd94eb814998f8e920bdf80a5fbe0f61f3205d1af8d48e2` |
| `state.json` | 1,505 | `62bae48d7235fae6052769492f5a24e2bc89b4aac082402731da6b5bc3427b2b` |

All 13 before/after file comparisons: **PASS**.

## Independent semantic checks

- The four frozen manifests contain the same 32 selected task identities in
  deterministic qualification order. Selected ordered indices are 257–290
  after excluding only 264 and 272; global screen ranks are exactly 97–128.
- All 34 encountered candidates have `BUILD_PASS`; 32 are
  `RUNTIME_QUALIFIED`; 264 and 272 each have one failed qualification attempt,
  no retry, and remain excluded.
- The screening execution manifest contains exactly 256 unique `(rank, slot)`
  keys, eight per task. Seeds are unique and exactly 70768–71023 under the
  frozen global-rank formula.
- Candidate-stream canonical SHA256 is
  `e278433d3b2e96d328f919b99e26ff37ee5fffd0ae5b413122f54ebdaaf495f3` and
  matches all four Batch-1 manifests. Its raw file SHA256 is
  `4fe8bc8d01a3d1ceea1f8a47b5070e58dc9d4d37b5a2d6d3588421323a798dc6`.
- Manifest cross-links, task-tree/source metadata identities, SIF hashes and
  byte sizes, runtime/relay/bundle identities, and frozen family/type records
  agree. A live server-side audit recomputed all 32 canonical task-tree hashes,
  all selected SIF hashes/sizes, and the source-to-staging file mapping; the
  task and verifier bytes were unchanged.
- No selected Batch-1 task overlaps Batch-0, blind-primary, or blind-alternate
  identities.
- Before any Batch-1 target-model call, all relevant counters are zero:
  model calls, target-model reward rollouts, optimizer updates, critic calls,
  teacher forwards, blind-evaluation trajectories, and formal-evaluation
  trajectories.
- Cumulative pre-Batch-1 counters carry forward Batch-0 as specified by the
  frozen protocol: 768 canonical outcomes, 769 target-model attempts, and one
  infrastructure failure plus one authorized retry.

## Screening launch boundary

The frozen Batch-1 task/key manifests are sealed and must not be edited. During
runner compatibility preflight, an incompatibility was found: the existing
screening runner accepts only the Batch-0 status/hash, 96 tasks, and ranks
1–96, whereas this frozen Batch-1 manifest is 32 tasks at ranks 97–128. This
does not invalidate the data freeze. It does block launching Qwen until a
manifest-interface compatibility change is separately tested and committed.
No Qwen request has been made for Batch-1 as of this report.

## Runtime and resource snapshot

At the read-only launch preflight, the exact Qwen3-8B model files matched the
previously frozen model identity; the dedicated runtime08 environment reports
vLLM 0.9.2. The eight GPUs had no Formal v2.3 allocation. Available disk space
was 1,506,652,545,024 bytes, above the protocol's 1.1 TB guard. The historical
Apptainer starter was classified as non-conflicting and left untouched.

## Result

`BATCH1_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED` is the freeze-artifact state.
It authorizes no Qwen call by itself until the separately identified runner
compatibility preflight passes. Screening remains 0/256 at this freeze.
