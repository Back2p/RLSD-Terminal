# Protocol 162 — TASK03 Export Architecture Compatibility Recovery

## Status

Engineering recovery only. This protocol does **not** change the scientific GRPO training run, task pool, seed, optimizer, rollout budget, verifier, endpoint manifest, or checkpoint weights.

It supersedes only the TASK03 runtime-loadability hard stop disposition after commit `992e89785cd9ae30937f92f7c01364b09e99a49d`.

## Known state

- GRPO seed17 training completed 20/20 optimizer updates and 320/320 canonical training rollouts.
- Frozen checkpoint/export pairs exist at updates 5, 10, and 20.
- Runtime-matched BASE endpoint is complete: 22/40.
- The only attempted update-5 endpoint produced 0 canonical trajectories because vLLM rejected exported `architectures=["FSDPQwen3ForCausalLM"]` before generation.
- Static trace shows the architecture string was serialized from the FSDP wrapper class during `save_pretrained`; the pristine base model uses `Qwen3ForCausalLM`.
- This is an export/runtime compatibility defect, not an endpoint reward result.

## Scientific invariants — MUST NOT CHANGE

Keep exact:
- Qwen3-8B weights from the already completed TASK03 run.
- checkpoints at actual optimizer updates 5, 10, 20.
- N20 task identities and SIF/source/verifier hashes.
- endpoint manifest and exact 40 task/seed/slot keys.
- H8.
- endpoint decoding: temperature 0, top_p 1.
- endpoint optimizer=0, critic=0, teacher=0.
- pinned Transformers 4.53.0 and vLLM 0.9.2 runtime unless this protocol explicitly authorizes only the metadata-compatible export copy below.

No training rerun, resume, extra update, tuning, seed change, or checkpoint selection is allowed.

## Recovery strategy

Do **not** modify or overwrite the original exports.

For each frozen export at updates 5, 10, and 20, create a new uniquely named **evaluation compatibility copy**.

The compatibility copy must be byte-identical to the original export except for the minimum Hugging Face model metadata required to restore the canonical base architecture name.

The expected narrow change is:

```json
"architectures": ["FSDPQwen3ForCausalLM"]
```

to

```json
"architectures": ["Qwen3ForCausalLM"]
```

in `config.json`.

No weight shard, safetensors index, tokenizer file, generation config, model hyperparameter, rope setting, dtype field, or model_type may change.

If any additional file or config key must change for loadability, STOP and report; do not broaden the repair automatically.

## Gate A — Immutable copy + byte audit

For update 5 first:

1. Record SHA256 of every file in the original export.
2. Create a fresh compatibility-copy directory; never overwrite original.
3. Copy every file byte-for-byte.
4. Modify only `config.json.architectures` as above.
5. Produce a machine-readable diff proving:
   - all non-config files are byte-identical;
   - `config.json` differs only in the architecture string;
   - model_type remains `qwen3`;
   - all model hyperparameters are unchanged;
   - all 7 weight shards and index hashes are unchanged.

PASS label:
`TASK03_U5_COMPAT_COPY_METADATA_ONLY_PASS`

Any other difference => HARD STOP.

## Gate B — Model-free compatibility validation

Before any GPU model load:

- pinned runtime imports succeed;
- AutoConfig resolves `Qwen3ForCausalLM`;
- tokenizer loads;
- safetensors index references all expected shards;
- state-dict key inventory is compatible with ordinary Qwen3 export naming;
- original and compatibility-copy weight hashes match exactly;
- endpoint manifest/config hashes still match frozen Protocol 159 values.

Do not instantiate a model in this gate.

PASS label:
`TASK03_U5_COMPAT_MODEL_FREE_PASS`

## Gate C — One loadability smoke, no generation

After A/B evidence is committed to GitHub main and reverse-fetched/hash-verified, authorize exactly one GPU loadability smoke for the update-5 compatibility copy:

- pinned vLLM/Transformers runtime;
- load model only;
- no endpoint prompt;
- no generation request;
- no optimizer/critic/teacher;
- clean shutdown after successful initialization.

Persist:
- process exit code;
- model-call/generation counters;
- load logs;
- GPU/disk state;
- exact compatibility-copy manifest/hash.

PASS label:
`TASK03_U5_VLLM_LOADABILITY_PASS`

If load fails for any reason, preserve evidence and HARD STOP. Do not make a second repair under this protocol.

## Gate D — Fresh update-5 endpoint evaluation

Only after Gate C passes:

Run exactly one fresh update-5 endpoint evaluation on the existing frozen 40-key manifest using the compatibility copy.

Requirements:
- 40/40 canonical trajectories;
- optimizer=0;
- critic=0;
- teacher=0;
- same endpoint sampling/config;
- no reuse of the failed initialization-only attempt;
- failed attempt remains preserved and excluded.

If runtime/model failure occurs, HARD STOP.

After completion, seal result before continuing.

## Gate E — Update-10 and update-20 compatibility copies

Only if update-5 endpoint completes:

For update 10 and update 20:
- create separate immutable compatibility copies using the exact same metadata-only transformation;
- independently verify non-config byte identity and unchanged weight hashes;
- model-free validation must pass for each.

A second GPU loadability-only smoke is not required if:
- the three original export configs have the same architecture defect,
- repair diff is identical,
- the same pinned runtime is used,
- update-5 loadability and full endpoint evaluation pass.

If any export differs structurally, STOP for that checkpoint.

## Gate F — Complete the frozen length curve

Run exactly one frozen 40-trajectory endpoint eval for:
1. update 10
2. update 20

No extra checkpoints.

Then report:

| checkpoint | optimizer updates | endpoint success / 40 |
|---|---:|---:|
| BASE | 0 | 22/40 |
| U5 | 5 | ... |
| U10 | 10 | ... |
| U20 | 20 | ... |

This completes TASK03 length-curve evidence.

## Prospective U* selection

Use Protocol 159's already frozen checkpoint-selection rule. Do not redefine U* after seeing U5/U10/U20.

If Protocol 159 does not contain an unambiguous prospective tie-break, STOP after reporting the three endpoint values and request a separate selection rule before TASK04.

## TASK04

TASK04 remains unauthorized until:
- all three TASK03 endpoint evaluations are sealed;
- compatibility-repair evidence is committed/reverse-verified;
- TASK03 final report is committed;
- U* is determined strictly by the pre-existing prospective rule;
- a separate explicit TASK04 authorization is added to main.

## Prohibited

- rerunning TASK03 training;
- modifying original checkpoints/exports;
- changing Transformers/vLLM versions;
- registering a custom `FSDPQwen3ForCausalLM` class;
- editing model weights;
- changing tokenizer/chat template;
- changing endpoint task/seed manifest;
- retry loops;
- running blind, Terminal-Bench, Batch3, extra seeds, LoRA, Hindsight, RLSD, SFT, or flagship-model experiments;
- cleanup/deletion.

## Evidence

Create under:

`docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/compat_recovery_162/`

At minimum:
- original_export_file_hashes_u5.json
- compat_export_file_hashes_u5.json
- metadata_only_diff_u5.json
- model_free_preflight_u5.json
- vllm_loadability_u5.json
- endpoint_u5_summary.json
- corresponding U10/U20 hash/diff/preflight records
- final_compat_recovery_summary.json
- SHA256SUMS

All server-derived evidence must be copied to GitHub and reverse-fetched/hash-verified before the next model-call gate.

## Final interpretation boundary

The compatibility copy is an engineering transport repair for loading already-trained weights. It does not create a new scientific method or training condition. Report the original checkpoint update number as the scientific checkpoint identity, while disclosing that evaluation used a metadata-only compatibility copy.
