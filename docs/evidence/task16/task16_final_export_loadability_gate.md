# Task 16 final export loadability gate

This is a pre-training, append-only procedure. It is not evidence that an
export exists yet. It must be run separately for every arm/seed after the
semantic `update_5_final/` export is produced and before any blind evaluation.

## Required metadata

Reject the export unless `update_final_metadata.json` proves:

- `completed_optimizer_updates == 5`;
- `policy_update_steps == 5`;
- condition and seed match the frozen schedule;
- resolved-config, initialization, model-config, tokenizer, safetensors-index,
  and every shard hash are present;
- the semantic directory name is exactly `update_5_final`.

## Independent read-only smoke

Run the committed CPU loader/forward/generation smoke against the export:

```bash
python scripts/formal_export_load_smoke.py \
  --path /mnt/data/ywj/task16_hierarchical_gate_v1/runs/<arm>/seed_<seed>/exports/update_5_final \
  --output /mnt/data/ywj/task16_hierarchical_gate_v1/evidence/task16/loadability/<arm>_seed<seed>.json
```

The smoke must load tokenizer and all safetensors locally, run a synthetic
forward, check finite logits and greedy one-token generation, and write the
evidence independently of any caller-supplied PASS field. The evaluator's
actual local loader must then load the same path with a fixed synthetic
non-held-out prompt. No blind task, reward, critic, oracle guideline, or
optimizer is allowed in this gate.

Any missing shard, hash mismatch, missing/unexpected tensor, tokenizer/config
failure, non-finite output, or evaluator-loader failure blocks evaluation.
