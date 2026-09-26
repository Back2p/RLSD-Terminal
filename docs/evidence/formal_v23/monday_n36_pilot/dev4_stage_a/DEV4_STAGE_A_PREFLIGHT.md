# Monday N=36 — DEV4 Stage-A Model-Free Preflight

Date: 2026-09-26

Status: `PREFLIGHT_PASS_GPU_RETRY_NOT_YET_RUN`

This record implements the runtime-only recovery in Protocol 135. It does not
record a model-gate pass and does not authorize the seed17 quartet before all
four DEV4 one-update arms pass.

## Frozen identities and runtime

- Project code: `babb27035288825437b7ba096d3bca7ec30ef699` (pushed to GitHub
  `main`, then transferred to the clean server execution clone by a verified
  Git bundle).
- Active SkyRL: `fc591709e31e215c0147db748cb03208bb1c9e8b` plus the committed
  project adapter patch.
- Model path remains exactly
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`.
- Frozen DEV4 parquet and provenance were reused; no task, split, prompt,
  guideline, seed, rollout, update, optimizer, or credit coefficient changed.
- Required Stage-A launch environment:
  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.

## Runtime-only Stage-A profile

All four resolved configs use the same profile:

- `trainer.policy.fsdp_config.cpu_offload=true`
- `trainer.policy.gradient_checkpointing=true`
- `trainer.gradient_checkpointing=true`
- policy/ref remain colocated on 4 GPUs; vLLM tensor parallel remains 4;
- `colocate_all=false` remains unchanged.

The scientific gate settings remain seed 17, H8, four rollouts per task,
exactly one optimizer update, and 16 expected trajectories per method. No
method-specific runtime profile was introduced.

## Model-free verification

- `pytest -q tests/test_formal_v22_stage0a.py tests/test_terminal_rlsd.py
  tests/test_turn_credit.py`: `36 passed`.
- `git diff --check` and Python compilation passed before the Stage-A source
  commit.
- All four resolved configs passed pinned SkyRL `validate_cfg` and explicit
  assertions for the model path, shared Stage-A memory profile, TP4, H8,
  36,608-token input cap, and four rollouts/task.
- The actual `ModeAwareTokenizer` constructed the frozen DEV4
  `PromptDataset` with `num_workers=1`; all 4 rows survived the prompt-length
  filter. No model weights were initialized and no generation was requested.
- The frozen train36, DEV4/DEV6 split, teacher-guideline manifest, and
  prompt-isolation preflight SHA256 values matched between local committed
  evidence and server freeze output.

## Resolved-config hashes

Shared normalized config SHA256:
`b600f4d8d2639b8674d2160adb304c364582c7ccb3fc922060d450a488958417`

- GRPO: `746b9d463610af7b997bfcf28d395957e1cfc2235092de6df0fdf398bb0c3c0e`
- PURE_RLSD: `2f81f9f4b0c613e82a637370474353cab311c9586a65ecc6d4a200759e538302`
- HINDSIGHT: `fc83e78bdab97728513c06c5322c7d49229e401c4a602412c88435f25917506a`
- HINDSIGHT_RLSD: `103e8d0922acce509137eee976fb01689bb54a297025af3bb0dca564c60edba0`
- `config_manifest.json` file SHA256:
  `a84e847363f171c2723a78b8a2c0ac9ecd4afb5c566b46c0386d6d244a77c725`

The exact generated JSON files and config manifest are checked in beside this
record. They are audit inputs, not gate-result evidence.

## Counters before the authorized Stage-A GRPO retry

- target-model calls / reward rollouts: `0 / 0`
- optimizer updates: `0`
- critic calls: `0`
- teacher forwards: `0`
- DEV/formal/blind evaluation trajectories: `0 / 0 / 0`

The three earlier GRPO startup failures remain preserved in their original
logs. The next action is the single Stage-A GRPO DEV4 retry from a clean
Ray/GPU state; if it still produces the specified FSDP initialization OOM,
preserve that failure and follow Protocol 135 Stage B exactly once.
