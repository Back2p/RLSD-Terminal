# Formal Multi-Seed Terminal-RLSD PoC v1 Report

Date: 2026-09-16
Protocol: `formal-poc-v1`
Model: Qwen3-8B
Conditions: plain GRPO baseline vs GRPO + Terminal-RLSD

## Executive result

Overall: **PASS for execution; no positive improvement supported.**

All 10 preregistered training runs completed 20/20 optimizer updates, and all
640 preregistered held-out trajectories completed. The update-20 held-out
task-averaged success rate was:

| condition | seed scores | mean |
|---|---|---:|
| baseline GRPO | 31.25%, 35.94%, 35.94%, 37.50%, 35.94% | **35.31%** |
| Terminal-RLSD | 37.50%, 23.44%, 39.06%, 34.38%, 20.31% | **30.94%** |

The preregistered paired estimate, Terminal-RLSD minus baseline, was
**−4.375 percentage points**. The frozen paired hierarchical bootstrap 95%
CI was **[−14.375, +3.438] percentage points**, which includes zero and does
not support a positive Terminal-RLSD improvement in this PoC.

Per-seed paired deltas were +6.25, −12.50, +3.125, −3.125, and −15.625
percentage points for seeds 11, 23, 37, 53, and 71 respectively.

## Protocol and execution integrity

- Training runs: 10/10; baseline 5/5 and RLSD 5/5.
- Training updates: 100/100 total, with 20/20 for every run.
- Held-out evaluation: 640/640 trajectories, exactly 8 tasks × 8 fixed
  evaluation seeds × 10 final checkpoints.
- Primary endpoint and analysis script were unchanged after protocol freeze.
- The original canonical exports remain preserved; the evaluation-only
  metadata views were used only for inference loading.
- No held-out task, seed, hyperparameter, endpoint, or schedule was changed
  after formal outcomes became available.

The only process deviation was a monitoring mistake: before evaluation had
finished, a log-tail command exposed part of one per-seed JSON reward block.
No training, stopping, selection, analysis, or protocol decision was changed
as a result. This is recorded as a monitoring-only deviation rather than a
scientific protocol amendment.

Known vLLM generation-only teardown warnings (`destroy_weights_update_group`
missing `_model_update_group`) recurred, but each affected run wrote a complete
64-row output and the frozen aggregation gate passed.

## Inference metadata compatibility recovery

The initial evaluation failed before producing any trajectory because vLLM
0.9.2 does not register the FSDP wrapper architecture
`FSDPQwen3ForCausalLM`. The recovery event was recorded as
`INFERENCE_METADATA_COMPATIBILITY_RECOVERY`.

For each of the 10 final exports, an independent
`eval_compat/global_step_20/policy` view was created. The canonical export was
not modified. Only a copied `config.json` changed:

```text
architectures: ["FSDPQwen3ForCausalLM"]
    -> ["Qwen3ForCausalLM"]
```

All other files were reused as symlinks, including the seven safetensors
shards, safetensors index, tokenizer, generation config, and chat template.
The four required gates passed:

1. Config diff gate: PASS for all 10 runs; no field difference other than
   `architectures`.
2. Weight identity gate: PASS; every shard and index matched the canonical
   SHA256 and same-file identity.
3. Transformers equivalence gate: PASS for all 10 runs; canonical and
   compatible views loaded as `Qwen3ForCausalLM`, max absolute synthetic-logit
   difference was 0.0, and greedy generation matched.
4. vLLM gate: PASS on vLLM 0.9.2 with a synthetic non-held-out prompt;
   `reward_or_environment_used` was false.

The common config hashes were:

| view | SHA256 |
|---|---|
| canonical config | `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8` |
| eval-compatible config | `ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393` |

Per-run weight and index hashes are preserved in
`docs/evidence/formal_poc_v1/inference_metadata_compatibility_recovery.json`.
The compatibility fix changed inference metadata only and is not a protocol
amendment.

## Evidence artifacts

The committed non-raw evidence is under
`docs/evidence/formal_poc_v1/`:

- `inference_metadata_compatibility_recovery.json`
- `inference_metadata_compatibility_gates.json`
- `formal_transformers_compat_equivalence.json`
- `formal_vllm_compat_smoke.json`
- `formal_results_aggregate.json`
- `formal_results_analysis.json`

Raw conversations and model weights are not committed. Server-side logs remain
under `/mnt/data/ywj/formal_poc_v1/`.

## Limitations and conclusion

This is a controlled five-seed, 20-update PoC on six mixed training tasks and
eight held-out tasks. The estimate is noisy and the confidence interval is
wide. The result should not be generalized to other model sizes, task pools,
training budgets, or agent environments.

Under the frozen Task 11 protocol, the complete experiment does **not** provide
evidence that Terminal-RLSD improves the primary held-out success endpoint
over plain GRPO. The next research step, if pursued, should be a separately
reviewed experiment aimed at diagnosing the negative/variable effect rather
than silently extending this protocol.
