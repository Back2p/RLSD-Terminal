# R3: Text-Reconstructed N20 Supervision Diagnostic — Draft

**Status: R3 semantics accepted and a bounded paired diagnostic is authorized by the user's delegation on 2026-10-02.** The executable implementation and resource gates remain in progress. Protocol178 remains COMPLETE / STOP for TASK04 and is not amended by this R3 decision.

## Research-line fit

R3 addresses the current two-week research question: whether the already verified successful behaviors available in the N20 pool provide a learnable supervision signal for Qwen3-8B, rather than assuming the observed RL outcomes are caused solely by insufficient credit assignment or by a model-capability ceiling. This is a small in-pool diagnostic, not a credit-method sweep, held-out generalization test, or capability-bound estimate.

The existing frozen selection contains 19 successful, parser-valid demonstrations covering 19/20 tasks. Their source arms are GRPO 15, HINDSIGHT 2, PURE_RLSD 1, and HINDSIGHT_RLSD 1. Preserve this source skew: do not rebalance, replace, or select by downstream outcome. The missing task is not to be recollected for this diagnostic.

## Scientific evidence boundary

- The frozen N20 Parquet SHA256 is `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`.
- The frozen Qwen3-8B tokenizer JSON SHA256 is `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4`; tokenizer config SHA256 is `d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101`.
- The frozen task manifest file SHA256 is `c5d9770377fd320c9771a415905ae19ed49820a8f8b6d3f07c1c1d37df5bf3c4`; its canonical digest is `0124b2a6b58fd874c5e053bd7f45daee86ce999145f4e2ce51904a2c1ae9e53f`.
- The selected-19 action-token audit reports 16,029 supervised action tokens out of 27,612 response tokens (58.05%). This is a data descriptor, not evidence of sufficient or insufficient supervision.
- Historical complete prompt token IDs and the effective historical thinking mode were not persisted. Therefore R3 must be called **text-reconstructed** and cannot be presented as historical token-identical replay.
- Existing historical endpoint values are not a valid paired control for the proposed new serializer/runtime. A new zero-update BASE and SFT condition must share the same prefix serializer, model/tokenizer identity, generation mode, decoding/runtime, verifier, and a newly sealed evaluation manifest.

## Frozen paired comparison

Compare one selected-19 SFT condition against a zero-update BASE initialized from the same pristine Qwen3-8B identity. Use one shared, explicit serializer for training inputs and evaluation prefixes. The N20 task pool remains in-pool; it is not held out. Predeclare the paired evaluation identities before any model call, and report task-level and trajectory-level counts without treating 40 trajectories as 40 independent tasks or making significance claims.

The accepted mode is `template_default_no_override`, with chat-template calls using `add_generation_prompt=False` and no `enable_thinking` override. The shared prefix serializer is used by SFT materialization and every BASE/SFT inference turn. Per-key paired evaluation seeds are frozen by task order and slot as `830000 + n20_task_order * 10 + slot`; they must be verified disjoint from earlier evaluation manifests before model calls.

## Model-free code contract in this branch

`src/terminal_rlsd/r3_sft.py` provides:

1. One canonical allowlisted prefix serializer shared by SFT construction and the BASE/SFT evaluator interface.
2. Strict prompt checks: only system/user role-content messages, exactly one user message, exact equality to the frozen task instruction, and no extra message fields.
3. Exact ordered candidate joins on task ID, rollout ID, schedule update, and sample index. Projected rows must contain only the declared allowlist; whole Parquet rows and `extra_info` are rejected.
4. Original saved response token IDs and action-only mask are used directly. Prompt, observation, and padding labels are `-100`; over-context inputs fail without truncation.
5. `build_projected_sft_examples` and `collate_action_only_batch` as the SFT batch path; the collator returns only model arrays, so provenance, reward, teacher, verifier, and source/runtime metadata are not forwarded to the model.
6. `serialize_inference_prefix` and `generate_from_shared_prefix` as the BASE/SFT evaluator request path. The backend is dependency-injected; tests use a fake callback and make no generation call.

The module imports no Torch, Ray, Transformers, vLLM, tokenizer asset, or model. It does not read Parquet or write a training pack. Tests use a synthetic tokenizer and synthetic provenance only. The branch also contains a frozen-source Parquet materializer, full-parameter SFT trainer, paired BASE/SFT endpoint wrapper, and paired-manifest builder. The trainer refuses Qwen3-8B initialization before a validated 40/40 paired BASE seal exists. The endpoint wrapper checks the exact ordered 40-key identities, assistant-output hashes, output/turn alignment, aggregate reward/parser/timeout/model-call counts, and zero optimizer/critic/teacher/blind/formal/Terminal-Bench counters before writing an exclusive seal. These implementation contracts are not yet remote end-to-end qualified.

## Leakage and identity rules

The data adapter explicitly projects only the permitted prompt fields and candidate-join/provenance fields. It does not pass an entire Parquet row or `extra_info` into serialization. `oracle_guideline`, teacher inputs/targets/logits, `reward_spec`, ground truth, reward/verifier outcomes, source tree contents, endpoint outcomes, SIF paths, and unrelated runtime metadata are forbidden in student input and training labels. The serializer's strict projection validator is a secondary guard, not a substitute for the fixed source-column projection.

Response IDs are copied from the selected trajectory provenance; they are never decoded and re-tokenized. The saved binary loss mask is checked against action/observation spans by the project provenance validator and remains unchanged. Any identity or mask mismatch fails closed; there is no truncation, fallback identity, or sample replacement.

## Gates still required before any run

1. Verify selected-19 identities, source files and hashes; materialize only allowlisted token IDs and action labels.
2. Freeze the paired endpoint manifest, generation settings, runtime/verifier/model identities, optimizer budget, checkpoint rule, and storage guard before calls.
3. Complete implementation and model-free checks for multi-turn inference serialization, token-label alignment, distributed loss normalization, the final partial batch, and no-overwrite outputs.
4. Pass the pinned remote CPU integration over the exact projected Parquet/provenance, tokenizer, evaluator adapter, and frozen SIF/source identities; persist and re-verify manifests.
5. Run the paired zero-update BASE first. Only its validated 40/40 seal unlocks the one bounded SFT run; then evaluate only final U15 on the same frozen 40 keys. Report preparation, endpoint generation, and optimizer updates separately.

## Resource budget worksheet (no run estimate frozen)

Known, model-free data quantities:

| Quantity | Current evidence | Interpretation |
|---|---:|---|
| Selected demonstrations | 19 across 19/20 tasks | Frozen selection; source mix 15/2/1/1 remains skewed |
| Action-supervised tokens | 16,029 total; 99/619/2,265 min/median/max per example | One full epoch presents 16,029 action labels if every row is seen exactly once |
| Full response tokens | 27,612 total; 528/1,249/4,022 min/median/max per example | Observation and wrapper tokens remain in the sequence but have ignored labels |
| Reconstructed prompt+response length | 1,175/1,942/5,269 min/median/max in prior selected-19 preflight | All 19 previously fit the 36,608 candidate context ceiling; rerun against exact new bytes before materialization |

The delegated decision freezes three epochs, batch size four examples, and five updates per epoch (the final three-example batch uses one zero-loss distributed pad row): 15 optimizer updates and 48,087 action-label presentations. Full fine-tuning uses AdamW at LR 1e-6, constant schedule, β=(0.9,0.999), ε=1e-8, zero weight decay, and norm clipping at 1.0. Parameters and optimizer moments are stored in FP32; forward/backward compute and gradient reduction use BF16, with gradients upcast before the optimizer step. Loss sums active action labels and normalizes by the global active-token count per batch. There is no packing, truncation, duplicated training label, or intermediate checkpoint.

The repository contains a prior TASK02 full-FT engineering profile: 16 RL rollouts and one trainer update took 1,018 seconds external wall time, with model/environment generation, checkpointing, and teardown included. That is an RL pipeline measurement—not SFT throughput—and must not be linearly scaled to this 19-example SFT or its endpoint. Current R3 GPU peak memory, SFT tokens/sec, startup/teardown, checkpoint size, endpoint walltime, and required free-disk reserve are **UNKNOWN** until a separately authorized, exact-runtime profile. Before that authorization, a model-free host/storage audit must calculate input/output/checkpoint upper bounds and preserve the existing storage guard; do not reclaim unrelated assets to manufacture headroom.

## Interpretation limits

An improvement over the paired zero-update BASE would support learnability of these demonstrations under this new in-pool text-reconstructed pipeline. It would not establish held-out generalization, statistical significance, that supervision is the sole bottleneck, or an 8B capability limit. A null or negative result would be specific to this 19-example selection, optimizer, exposure budget, and pipeline; it would not show that successful demonstrations are generally ineffective.

## Local model-free implementation status — 2026-10-02

Prepared on isolated branch `research/r3-text-reconstructed-prep`, based on clean `HEAD=origin/main=ff0b7d9c29677f00e2ee6d634c2b17c5460ed285`. The user's stale/dirty checkout was not touched. This branch has not been pushed.

- `tests/test_r3_sft.py`: **32/32 standard-library CPU tests PASS**; all six R3 Python files compile. The endpoint manifest builder scans nested JSON and JSONL evidence for prior eval-seed collisions, records the single known truncated historical JSON copy by exact path/size/SHA256, and fails closed on any other malformed evidence. The live remote scan covered 566 JSON plus 173 JSONL files, found 44 prior eval seeds and zero overlap with the 40 proposed R3 seeds.
- Isolated subprocess checks confirm the serializer, trainer entry, and endpoint entry import without `torch`, `ray`, `transformers`, or `vllm`; endpoint sampling, output-root, and final-result seal regression tests pass.
- Full repository `unittest discover` could not import 13 legacy modules because this macOS Python lacks `pytest`, `cloudpickle`, and `torch`; one archived Protocol174 test also references a helper absent from this clean clone. No packages were installed. The R3-specific suite passes independently.
- Tests use only synthetic tokenizer/provenance. They make no model/generation/training/evaluation call and write no dataset/checkpoint/result artifact.
- A fresh read-only remote CPU integration then streamed the exact local R3 module and provenance validator over SSH stdin (no remote source file) and ran them against the real frozen Parquet/provenance projection with the pinned `tokenizer.json` plus its exact Jinja template. It returned **`R3_REAL_SELECTED19_CPU_PREFLIGHT_PASS`**: 19/19 exact ordered task/rollout/update/sample joins; source mix 15/2/1/1; 16,029 action labels; reconstructed full input length min/median/max 1,175/1,942/5,269; 0/19 over the 36,608-token ceiling; exact response IDs preserved; action-only mask validation passed. Frozen Parquet, manifest, tokenizer JSON/config hashes matched the expected values above. The actual Hugging Face `AutoTokenizer.apply_chat_template` wrapper has not yet been separately exercised; this check used the already audited Jinja + `tokenizers.Tokenizer` template path.
- Follow-up CPU-only preflight used the exact local R3 prefix serializer and the pinned remote `AutoTokenizer` (Transformers 4.53.0 / `Qwen2TokenizerFast`, `local_files_only=True`) on all 19 selected Parquet prompts. **19/19 HF output ID lists exactly matched** the frozen Jinja + `tokenizers.Tokenizer` reference; prefix length min/median/max was 559/792/1,433. The R3 source SHA256 in both streamed preflights was `c28d1ec5b60842e72df704a2d2b5938d0b702f9a7e464840269ea73e55c3e32c`. This verifies the serializer API against the pinned tokenizer/template for the selected text; it does not recover historical prompt IDs or test generation behavior.
- Remote preflight result was captured in the tool session only; **no status/result file or training pack was written**. It reported model loaded/calls, generation, optimizer, critic, teacher, evaluation, GPU use, and file writes all zero. This does not prove historical prompt-token replay, which remains impossible from the missing historical prompt IDs/mode.

At the start of delegated execution, model/generation/optimizer/critic/teacher/endpoint-evaluation counters were **0**. A fresh read-only SSH audit at 2026-10-02 08:55 UTC confirmed `lh4090-node031`, no matching TASK03/TASK04/R3 process, no R3 output root, eight RTX4090 at 0 MiB (one at 2% utilization, others at 0%), 1,314,323,877,888 bytes free, and 529,869,746,176 bytes available RAM. After the 50 GB reserve, projected free space is 1,264,323,877,888 bytes, 164,323,877,888 bytes above the 1.1 TB guard. The Qwen config confirms BF16 source weights. Its exact 16,381,516,776 weight bytes imply a 32,778,948,469-byte conservative FP32 export-plus-metadata bound; adding a 1 GB ancillary data/log bound yields 33,778,948,469 bytes, below the 50 GB reserve. This frozen-model-based bound is still checked against live disk immediately before each model-consuming stage.

The runtime path was re-audited as well. The generic project `rlsd_reproduction_20260907/venv` is a Python 3.10 shim that imports OPSD packages (Torch 2.8.0, vLLM 0.11.0, Transformers 4.57.3); it is **not** the frozen TASK03 runtime and is now rejected by executable preflight. The actual `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` remains Python 3.12.14 with the frozen TASK03 package set: Torch 2.7.0+cu128, Transformers 4.53.0, vLLM 0.9.2, PyArrow 20.0.0, tokenizers 0.21.2, safetensors 0.5.3, Ray 2.44.0, Hydra 1.3.2, OmegaConf 2.3.0, SkyRL train 0.1.0, and SkyRL gym 0.1.1. R3 materialization, preflight, training, and endpoint evidence now bind this exact interpreter/prefix and package map.

No R3 data pack, paired manifest, training, or endpoint has run on the server. Model/generation/optimizer/critic/teacher/evaluation counts remain **0**.

The remote integration checks exposed preparation-only defects before any output pack or model activity: the generic-venv rejection test depended on the interpreter used to run it; the materializer imported a shared `canonical_sha` helper that had not yet been defined; and its N20 check compared the expected canonical digest of the nested survivor manifest against the entire execution-manifest object. The test is now deterministic under the pinned runtime; the canonical helper is shared and tested; and the materializer validates both nested survivor-manifest raw and canonical digests while separately checking the execution-manifest file SHA. The repaired remote suite passes **32/32**, the six-file compile check passes, exact runtime/storage/seed-scan checks pass, and both failed materializer attempts ended before creating the data directory. These repairs are included in the current execution commit and bundle; data materialization remains pending.
