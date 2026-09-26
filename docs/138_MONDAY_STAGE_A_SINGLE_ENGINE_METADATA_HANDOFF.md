# Monday N=36 DEV4 Stage-A — Single-Engine Metadata Handoff

Date: 2026-09-26

Status: ENGINEERING-ONLY FIX; CURRENT GRPO METHOD GATE DID NOT PASS

This amendment records the failed `tmpfix4` attempt, the adapter-layer cause,
and a fail-closed correction. It does not change the model, task split, H8,
sampling, optimizer, credit methods, or Stage-A TP4 memory profile.

## 1. Preserved attempt and observed failure

The attempt used the clean execution clone at
`cb9d687dfda3352327ab3a1d3f5dcc5bf8351f6a`, the attempt-specific resolved
GRPO config
`configs/dev4_method_gate_stage_a_tmpfix4/grpo.json` (SHA256
`f4c3dd54dc23cfd5cc8f5ca9b16a02b54056ad44c47cf2ae12da3d663cfa80b2`), and
the frozen Stage-A shared config SHA256
`b600f4d8d2639b8674d2160adb304c364582c7ccb3fc922060d450a488958417`.

The model was the frozen Qwen3-8B at
`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`. The resolved
config had one inference engine, TP=4, H8=8, and train batch size 4. Ray,
FSDP, vLLM, and model weight initialization completed without the Stage-A
FSDP OOM. Generation then failed in
`scripts/turn_credit_pilot_train.py:241` with:

`KeyError: 'engine_stop_details'`

Preserved log:
`logs/dev4_gate/grpo.stageA-tmpfix4-cb9d687.log`

Log SHA256:
`ace697d458652440bb5ab82d029f0887f0da837031a6cb4b720c84bb0b0afa81`

Fsynced request ledger:
`runs/dev4_method_gate_stage_a_tmpfix4/gate/grpo/metrics/accounting.jsonl`

Ledger SHA256:
`4470f9a63677ce99aef247241da63660b3eea07bcec985fee481e2e8afb4567c`

The ledger contains 16 `target_model_generation_request_attempt` events: four
frozen DEV tasks times four samples, all at update 1 / turn 0. It contains no
`rollout_batch_completed` event, and no `raw_assistant_outputs.jsonl` was
written. Therefore record **16 target-generation request attempts**, **0
completed reward rollouts/canonical gate rows**, and **0 optimizer updates**.
The failing path had received an engine response with `responses` and
`stop_reasons` (those fields were read before the KeyError), but the full set
of responses is not durably available; do not reconstruct outcomes, assign
reward zero, or reuse this attempt as a completed rollout.

Other counters for this attempt: critic calls 0, teacher forwards 0, DEV
evaluation trajectories 0. The GPU allocations were released after process
exit. `/mnt/data` had 1,497,647,001,600 bytes available, above the 1.1 TB
guard.

## 2. Root cause

The pinned SkyRL `InferenceEngineClient._generate_with_trajectory_routing`
groups by trajectory ID, calls the selected engine, then constructs a fresh
`InferenceEngineOutput` containing only `responses` and `stop_reasons`. That
discards the exact `generated_token_counts` and `engine_stop_details` added by
the pilot's vLLM actor postprocessor. The pilot's frozen config has exactly
one inference engine, so routing always selects engine 0; bypassing only this
lossy reconstruction is semantically equivalent to the existing modulo-one
routing and preserves the original token IDs and sampling parameters.

This is an adapter metadata-handoff defect, not an FSDP memory failure. Stage
B is **not** authorized by this event; retain TP=4 and every Stage-A memory
setting.

## 3. Runtime-only correction

In `scripts/turn_credit_pilot_train.py`, dispatch each one-prompt request
directly to the sole engine in `InferenceEngineClient.engines`, passing the
same `prompt_token_ids` and `sampling_params` that the single-engine routing
path would pass. Fail closed unless there is exactly one engine, exactly one
tokenized prompt, and exactly one value for each required output field:

- `responses`
- `stop_reasons`
- `generated_token_counts`
- `engine_stop_details`

Do not edit the pinned SkyRL checkout. Do not change tokenizer or prompt
semantics, reward/verifier/parser behavior, rollout seeds, generation budget,
H8, policy/ref placement, optimizer settings, method definitions, or TP4.

The project-local unit tests must prove: (a) sole-engine direct dispatch
preserves all exact metadata and passes only the same routed input fields,
(b) multiple engines are rejected before dispatch, and (c) missing exact
metadata is rejected. Run the targeted tests, syntax compilation, and
`git diff --check` before any GPU launch.

## 4. Fresh tmpfix5 configuration freeze

The official model-free materializer generated a fresh `tmpfix5` gate config
set with a new output/accounting root. All four resolved configs pass the
pinned SkyRL `validate_cfg`; they retain the exact shared Stage-A profile
SHA256 `b600f4d8d2639b8674d2160adb304c364582c7ccb3fc922060d450a488958417`.
The only per-method/config-set differences are the already-required method
condition and attempt-specific run/checkpoint/export/accounting/evidence
paths. Qwen3-8B, TP4, FSDP CPU offload, both gradient-checkpointing flags,
seed17, DEV4, H8, sampling, batch, and optimizer settings are unchanged.

Attempt-specific manifest:
`configs/dev4_method_gate_stage_a_tmpfix5/config_manifest.json`

Manifest SHA256:
`26006d179d5e125ec539320c0df8cbd8201896ca8f3cba8ad173ac0a25532dda`

Resolved config SHA256 values:

- GRPO: `379c750a0efaef6c446e01710abbbcdbcee2241ea2839895078655340001fff1`
- PURE_RLSD: `d52489e5028e1f698b1230912dc007647fb4429ef0406f834a9a18246a86c9b6`
- HINDSIGHT: `60dc412febbed7e3e5b840af920e123f38c67c5b869ca5f38ad19b7febf074c4`
- HINDSIGHT_RLSD: `ac1de235228dfa06c82cee61f4821762cd44abddc14f9a8c5622f36fad2100e9`

The tmpfix5 manifest and configs were copied from the server and their local
SHA256 values matched the remote files. All four configs passed the pinned
SkyRL validator. The model-free tokenizer/dataset preflight on the frozen
DEV4 parquet also reconstructed all four rows with `num_workers=1`; prompt
lengths were 664, 553, 609, and 675 tokens (limit 36,608). No model was
loaded and no model call was made during this preflight.

## 5. Authorized continuation and stop conditions

After the tmpfix5 config artifacts and this record are committed to GitHub
main, fetched back, and hash-verified on the server execution clone, a fresh
Stage-A GRPO DEV4 one-update gate may run using
`configs/dev4_method_gate_stage_a_tmpfix5/grpo.json` and its unique run/log
paths. The failed tmpfix4 run and its 16 request attempts remain preserved
and are not reused. Record any new request attempts separately; never
overwrite or merge them into a successful rollout row.

If GRPO passes the exact one-update gate, continue the remaining three arms
with the identical adapter and Stage-A TP4 profile. If exact metadata is
still absent, if the single-engine invariant fails, or if another unresolved
runtime/lifecycle failure prevents a valid gate, preserve the evidence and
stop for diagnosis. Enter Stage B only after a reproducible FSDP
initialization OOM, as specified by Protocol 135.
