# Task85-G0-MROFix closeout

## Result

The MRO bypass is repaired in the independent Task85 composed runtime. With both the existing B0/U1/B1 guard and explicit Task85 fixed-sampler flag enabled, the real Task83 class builder creates this runtime MRO:

```text
TurnCreditTrainer
  -> Task85DiagnosticTrainerMixin
  -> TurnCreditTrainerMixin
  -> RayPPOTrainer
```

The Task85 Mixin is inserted at the existing Task83 Mixin position. In diagnostic mode its `build_dataloader()` delegates past the Task83 Mixin to the already-reviewed SamplerFix in `RayPPOTrainer`; outside diagnostic mode it delegates normally to the original Task83 Mixin, retaining its sequential `StatefulDataLoader`, `num_workers=0`, and `shuffle=False` behavior. The Task83 runner file itself is unchanged.

The CPU suite also invoked the actual Task85 entrypoint through its import/dispatch setup while replacing only the frozen Task83 `main()` with a test stub. This verifies path resolution and shim installation without entering the training main. The actual `TurnCreditTrainer` was separately constructed through the real Task83 `build_experiment_classes()` and its MRO and loader were inspected.

The real frozen Task83 parquet was opened by the actual Task85-composed `PromptDataset`, using the exact Qwen3 tokenizer assets in tokenizer-only mode. Its recorded SHA256 matches the frozen manifest. The actual Task83 class builder constructed the trainer, and the trainer's `StatefulDataLoader` returned exactly two batches, each with the frozen four-task order. Canonical hashes over `(prompt, env_class, env_extras)` matched between B0 and B1 for every task. Exact values are in `TASK85_G0_MROFIX_REAL_DATASET_EVIDENCE.json`.

## Fresh runtime rollout identity

Manifest `rollout_uid` values are planned slot labels, not generation UUIDs. The Task85 sampler now binds each frozen slot to `turn_metadata[].rollout_id` emitted by the unchanged Task83 `uuid4().hex` path, using the verified `(task_id, task order, sample_index, seed)` mapping and the generator's input-order-preserving `asyncio.gather`. It validates canonical UUID form, uniqueness within/across B0 and B1, 16 rows per batch, and exact frozen slot order, then returns a one-to-one mapping suitable for the existing fsync evidence writer. B0/B1 get separate runtime artifact roots, preventing Task83's existing-runtime-root collision checks from mistaking fresh B1 work for reused B0 work. This changes output locations only, not seeds, prompt/task input, schedule update, sampling parameters, or UUID creation.

No real generation occurred in this task. The implementation and collision/identity checks were exercised with CPU-generated UUID fixtures; the 32 future real UUIDs are correctly **not yet available**.

## Final export / checkpoint boundary

Task83's actual `TurnCreditTrainerMixin.train()` calls `save_models()` after `super().train()` returns if `trainer.turn_credit.save_final_export` is true. The Task85-only runtime Mixin explicitly forces this field to `false` under the two required diagnostic guards, before calling the base trainer constructor/model-building path. The source Task83 config remains unchanged.

The frozen Task85 diagnostic config delta is therefore:

```text
trainer.turn_credit.save_final_export: true (Task83 baseline) -> false (Task85 diagnostic only)
```

Existing `ckpt_interval=0` and `hf_save_interval=-1` remain unchanged. The base trainer's existing B1-complete return occurs before its final checkpoint/HF-save branch and before B1 reward postprocess, logprob scoring, optimizer, or eval. The actual CPU control-flow harness traversed B0, one stubbed U1, and B1 using the production `RayPPOTrainer.train()` body plus the real Task83 Mixin hook; it observed one B0 scoring/update path, then immediate B1 exit, with no B1 postprocess, second update, checkpoint, evaluation, or HF export. This is CPU control-flow evidence only; actual Ray/FSDP behavior remains untested.

## Scope and evidence boundary

- Task83 runner, resolved config, parquet, model tree, and archived run assets were not modified.
- Science fields (model, initialization, task IDs/order, seed 17, H8, sampling, GRPO loss, optimizer, learning rate, KL, and one-update budget) are unchanged.
- Operational differences are limited to: dispatching Task85 through the fixed sampler despite the real MRO; isolating B0/B1 runtime artifact roots; and disabling only the unnecessary final semantic HF export for this diagnostic.
- No Task85 claim/run root was created or consumed.
- No model weights, GPU, CUDA, generation, rollout, optimizer, checkpoint, endpoint, or evaluation was invoked.
- Final rerun: Task85 30/30 and accepted Task84-R2a 64/64 CPU tests pass.
- G0 status: `BLOCKED_PENDING_SUPERVISOR_REVIEW`; this closeout grants no GPU authorization.
