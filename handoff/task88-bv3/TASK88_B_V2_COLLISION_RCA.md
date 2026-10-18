# Task88 Arm B-v2 Runtime-Key Collision RCA

Status: **B-v2 sealed; failure classified as engineering/runtime identity collision, not a GRPO result.**

## Frozen evidence

- Host: `lh4090-node031`; audit time: `2026-10-18T10:27:31Z`.
- B-v2 claim: `c3e4bc87f564d87236d02e797ab693359d884c3fab1516f04728b5eccd007c99` (consumed; never reuse).
- Terminal record: 2/20 optimizer updates; 32/320 completed reward rollouts; 217 generation-request attempts; no final export or DEV evaluation.
- Exception: `FileExistsError` from the frozen Task83 runtime's exclusive creation of `metrics/runtime/update_04/task_000000_4ad2b6d1/sample_01`.
- B-v2 plan canonical SHA256: `d54a9fd124510d093b897514057dc249d6d3d09d990b83eb4e6f5f41bfddfd22`.
- B-v2 schedule SHA256: `953cecbf8ff563a50ec202815934c66d1f0b857a6a0d03154007bc6f83336780`.
- B-v2 80-row Parquet SHA256: `f5d0885c420fc5023d6e57d17ffb6a0abd4c36a723d054799b1375452bae2b46`.
- Frozen Task83 trainer SHA256: `001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`.
- Pinned SkyRL trainer SHA256: `504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf`.
- B2 schedule builder SHA256: `46c9dc6b6f523961e81114064efd34aa3c2c738f1c78592896f96b746dd03de0`.

## Root cause

The B2 schedule builder recorded `shuffle=true, num_workers=8`, reflecting the pinned `RayPPOTrainer` base loader. The actual production class is `TurnCreditTrainer(TurnCreditTrainerMixin, RayPPOTrainer)`. Python MRO resolves `TurnCreditTrainerMixin.build_dataloader()` first; the frozen Task83 method constructs `StatefulDataLoader(batch_size=4, shuffle=False, num_workers=0, drop_last=True)` and preserves Parquet order. Consequently, the B2 builder's shuffled-batch inversion did not describe the rows actually consumed by the trainer.

The exact pinned production loader, Task83 MRO, PromptDataset, local Qwen tokenizer and B2 Parquet were replayed CPU-only. The first actual batches were:

| Loader batch | Task IDs in actual row order |
|---|---|
| 1 | `15ad2bda, cc48ff40, 1ae11682, cc48ff40` |
| 2 | `4ad2b6d1, 4ad2b6d1, d4f2a584, ed4f1aa3` |
| 3 | `f4786414, 4ad2b6d1, d4f2a584, 7a8866ec` |
| 4 | `86043975, d4f2a584, d4f2a584, 99eebca3` |
| 5 | `f4786414, d4f2a584, 4ad2b6d1, d4f2a584` |

These are not four-distinct-task batches. The source rows also retained old `extra_info.schedule_update` values from the five-update Task86 schedule. Task83's `generate()` resets `sample_index` counts per call and constructs output identity from `(schedule_update, task_id, sample_index)`. Since the same stale step and task recur, later invocations target an already-created directory. Exact replay of the 320 B2 slots yielded **212 duplicate runtime keys**. The first duplicate was `(4, task_000000_4ad2b6d1, sample_index=0)`, first seen in loader batch 2 and repeated in batch 3, matching the observed `update_04/.../sample_01` refusal.

The directory mtime preceding completion of update 1 is consistent with actual sequential batch order and stale per-row identity; it contradicts the assumed shuffled schedule but is not by itself proof of the collision. The key-level replay supplies that proof. No B2 files or collision directories were altered.

## Scientific interpretation

This failure does not show that pure GRPO reduced task performance. Only two updates and 32 reward-complete rollouts were recorded before the filesystem identity guard stopped execution; there is no final model and no comparable endpoint. B-v2 remains permanently sealed, and its partial weights are not an initialization for B-v3.

## Corrected candidate

B-v3 records actual sequential Task83 Mixin loader batches and assigns `extra_info.schedule_update` to the corresponding global logical update 1..20. Task86 prompt/environment rows, task order, SIF/verifier identities, seed base (17), and scientific GRPO settings remain bound. The per-update rekey intentionally changes derived rollout seeds, creating fresh rollout identities; it is not described as preserving B2 randomness.

The corrected schedule candidate records 320/320 unique `(update, task_id, sample_index)` keys, 320/320 unique runtime paths, 2,560/2,560 unique per-turn seeds for H8, and reproduces the B2 212-key collision as a negative control. This is CPU evidence only; it does not establish GPU execution or training success.
