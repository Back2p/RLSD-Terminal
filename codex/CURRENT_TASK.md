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

1. Before qualification, inspect the server for competing Formal-v2.3 model
   work and record available bytes on `/mnt/data/ywj`. Do not proceed if the
   existing Protocol-118 storage or integrity gate fails.
2. Traverse the already-frozen clean ordered universe strictly in ascending
   `ordered_index`, starting with indices `>256`. Exclude all previously
   contaminated, blind, DEV, or target-model-exposed identities as specified
   by Protocol 118. Never use family or outcome information to reorder or
   admit candidates.
3. Perform only model-free r2 runtime qualification until exactly 32 new
   `RUNTIME_QUALIFIED` candidates have been collected. Preserve append-only
   raw qualification, build, retry, and exclusion evidence. Apply Protocol
   118's bounded infrastructure recovery; any unresolved integrity/hash
   mismatch is a hard stop.
4. Before any Qwen call, freeze those 32 task identities, global ranks 97–128,
   ordered indices, family labels from the unchanged instruction-only
   classifier, source/task-tree/metadata hashes, SIF path/bytes/hash, runtime
   and relay identities, and the exact 256 rollout keys/seeds. Run the
   source/hash cross-check and commit/push the complete qualification and
   pre-screen manifest.
5. Only after that commit is on `main` and every pre-Qwen gate passes, run the
   already-authorized Batch-1 H8 screening: 32 tasks × 8 slots, ranks 97–128,
   seeds 70768–71023, same Qwen3-8B and frozen H8 scaffold/config as Batch-0.
   Do not resample valid outcomes. Keep attempt and canonical-outcome counts
   distinct.
6. Seal Batch-1 and recompute cumulative quantity, native-family diversity,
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
