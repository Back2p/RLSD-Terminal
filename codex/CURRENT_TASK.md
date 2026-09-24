# CURRENT TASK — Formal v2.3 Batch-1 Deterministic Expansion

> Completed prerequisite: Batch-0 corrected result seal, commit `39b417775001fe357273d39b74f1548b3c6d022f`.
>
> Governing documents:
> - `docs/118_FORMAL_V23_H8_EXPANSION_PROTOCOL.md`
> - `docs/119_FORMAL_V23_BATCH0_FAMILY_COUNT_CORRECTION.md`
> - `docs/120_FORMAL_V23_H8_BATCH0_CORRECTED_SEAL.md`

## Current state

Batch-0 is sealed as `FORMAL_H8_BATCH0_SEALED_CORRECTED_COUNTS` from the
existing canonical ledger. No Batch-0 rollout was rerun. Its corrected
`CORE_MIXED` family counts are in Protocol 119 and the Batch-0 result seal;
they supersede the stale family-count table in Protocol 118.

Batch-0 does not meet the training-pool quantity/diversity gate. Continue the
deterministic expansion under Protocol 118 as amended by Protocol 119.

## Execute Batch-1

1. The deterministic candidate stream is frozen in the commits on `main`:
   - candidate stream:
     `docs/evidence/formal_v23/screening/batch_001_expansion/formal_v23_h8_batch1_candidate_stream.json`
   - canonical candidate-stream hash:
     `e278433d3b2e96d328f919b99e26ff37ee5fffd0ae5b413122f54ebdaaf495f3`
   - eligible identities: 2,162, ordered ascending after index 256; the first
     five are indices 257–261. The frozen stream records 2,178 entries,
     including contamination exclusions.
   The runner implementation was found to have a staging-layout defect on its
   first server attempt. Follow
   `docs/121_FORMAL_V23_BATCH1_STAGING_RUNNER_INCIDENT.md`. Do not resume or
   use as task evidence the invalidated root
   `/mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924`.
   Its 432 build failures / 144 provisional dispositions are runner artifacts,
   not candidate failures. Preserve that root unchanged.
2. Before qualification, inspect the server for competing Formal-v2.3 model
   work and record available bytes on `/mnt/data/ywj`. Do not proceed if the
   existing Protocol-118 storage or integrity gate fails. Use only this fresh
   output root:
   `/mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924_r2`.
   Never write into the invalidated root, Batch-0, Phase-A, or canonical source
   trees. Verify the pinned base SIF before any build:
   `/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/images/ubuntu_22.04.sif`,
   SHA256 `05ee501ee7f4e17e3d9403ceb0a5ee48a571fc65a70030317f2d49d828d427b1`.
3. The corrected runner must stage raw Endless files using the existing
   `scripts/stage_endless_task_pool.py` byte-preserving projection. Verify the
   raw task-tree hash, every source→staged mapped-file SHA, staging provenance,
   verifier bytes, and base-SIF identity. Never compare the flattened staging
   tree hash to the raw task-tree hash. Unknown build failures stop for review;
   only clearly classified external failures receive bounded retries, and
   only confirmed candidate-specific failures may be excluded.
4. Traverse only the committed candidate stream in ascending `ordered_index`.
   Perform model-free r2 qualification until exactly 32 new
   `RUNTIME_QUALIFIED` candidates have been collected. Preserve append-only
   raw qualification, build, retry, and exclusion evidence. Apply Protocol
   118's bounded infrastructure recovery; any unresolved integrity/hash or
   offline-network violation is a hard stop. If index 401
   (`task_000000_7d66dd84`) is reached, its exact source must first resolve
   against the frozen task-tree hash. Missing source is a hard blocker, not a
   candidate failure or permission to skip/reorder.
5. Before any Qwen call, freeze those 32 task identities, global ranks 97–128,
   ordered indices, family labels from the unchanged instruction-only
   classifier, source/task-tree/metadata hashes, SIF path/bytes/hash, runtime
   and relay identities, and the exact 256 rollout keys/seeds. Run the
   source/hash cross-check and commit/push the complete qualification and
   pre-screen manifest. This commit must be on `main` before screening starts.
6. Only after that commit is on `main` and every pre-Qwen gate passes, run the
   already-authorized Batch-1 H8 screening: 32 tasks × 8 slots, ranks 97–128,
   seeds 70768–71023, same Qwen3-8B and frozen H8 scaffold/config as Batch-0.
   Do not resample valid outcomes. Keep attempt and canonical-outcome counts
   distinct.
7. Seal Batch-1 and recompute cumulative quantity, native-family diversity,
   balanced-subset feasibility, storage, and zero forbidden-activity gates.
   If gates remain unmet and Protocol 118 permits another +32 batch, continue
   deterministically with the same qualification → freeze/commit → screening
   sequence. Stop at a protocol-defined integrity, storage, infrastructure,
   completion, or 256-candidate cap.

## Non-negotiable boundaries

- Do not rerun or alter Batch-0 canonical outcomes.
- Do not screen a task before model-free qualification and source/family/hash
  freeze are committed.
- Do not alter task-family rules, select by family, or relabel after rewards.
- Do not start GRPO/formal training, optimizer updates, DEV training benchmark,
  critic, teacher, blind model calls, H16, formal evaluation, or Terminal-Bench.
