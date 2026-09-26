# Monday N=36 Pilot — Row-Alignment Preflight Evidence

Date: 2026-09-26  
Scope: Protocol 143 Sections A–C, before the single authorized fresh PURE_RLSD
gate retry.  
Result: `MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS`.

## Runtime and change boundary

- Authoritative task at inspection: `codex/CURRENT_TASK.md`, main commit
  `f300fe2fe98d4c421b5127e227181259c546f52e`.
- Recovery protocol: `docs/143_PURE_RLSD_ROW_ALIGNMENT_RECOVERY.md`, commit
  `1dc7aafdcc866919e4939646b65ae4e58c1cbee5`.
- Server: `lh4090-node031` (`120.221.130.26:56015`).
- Active pinned SkyRL commit:
  `fc591709e31e215c0147db748cb03208bb1c9e8b`.
- Active SkyRL source imported by the existing launch environment:
  `/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train`.
- Active source worktree is dirty; it was inspected but not modified. Its
  `TensorBatch.chunk()` copied the full metadata mapping without row slicing.
- Repair is an isolated copy at
  `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train`.
  Only `training_batch.py` differs from the active package source; the patch
  backup `training_batch.py.orig` is byte-identical to the active source.
- The overlay slices only the explicit row-aligned keys `uids`,
  `turn_metadata`, `teacher_target_response_ids`, `turn_credit_records`, and
  `turn_credit_values` using the same `i:end` as the tensor fields. Other
  metadata—including a same-length run-level list—remains unchanged. A
  malformed present row-aligned value fails closed.
- No tensors, ordering, masks, sampled IDs, advantages, loss, teacher
  construction, guideline, model, H8, SP2, TP4, seed, optimizer, or rollout
  budget was changed.

## Hashes observed on the server

| Artifact | SHA256 |
|---|---|
| Active `skyrl_train/training_batch.py` before overlay | `46e9ed973b134f94885c16b52806b0daf001f8cf59e0aa892ce1bef7128a5c3d` |
| Active `skyrl_train/workers/worker_utils.py` | `d517b7583439fb366ae5cd48d12e92af447663b1f2572a064926b5da2c0a87ce` |
| Monday adapter `turn_credit_pilot_train.py` | `423d871c3c49ed17b288073595c6811d3e1b7beca5bd6d234c5cff45a4f645c6` |
| Overlay `training_batch.py` actually imported in preflight | `c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53` |
| `training_batch.py.orig` (active-source backup) | `46e9ed973b134f94885c16b52806b0daf001f8cf59e0aa892ce1bef7128a5c3d` |
| Project patch `skyrl_fc591709_monday_row_alignment_only.patch` | `d6c62cbf69b8356a982be6271fd8420eab94ad0d1b499eef26d5cb59e609b9d9` |
| Model-free test `test_monday_row_alignment_preflight.py` | `112be5132b353ebb2410617c8500c4de25e74bbb2b0b3b61327d799496ad19f2` |
| Saved preflight result `row_alignment_preflight_v1.json` | `59b3545733228d56c33c0d431722ce62e7aeff9968324e9d36b15911eb21c08d` |
| Overlay source-tree verifier | `646ba0e4d1c722175cdd49fd084aede7f0bf59a62d0c28da8f82ae83d7199372` |
| Exact retry launcher | `0c2ca25cba7473d36672e90e112972e8eb5fdac80a68a0cc0d16d103278c4137` |
| Immutable retry-config generator | `c9174be01c15864a4c2cbc1fbc546d7da5812aaf3977d7baaa594d4cc4fea8e3` |

## Model-free checks

The test used the exact active `TensorBatch` implementation copied into the
project overlay and the existing common-worker identity guard. It ran on CPU.

- 16 synthetic identifiable rows split into two 8-row DP-equivalent shards.
- Each shard split into eight 1-row microbatches: 16 microbatches checked.
- All tensor fields retained exact source slices at both boundaries.
- All five row-aligned metadata keys retained the same row identities and
  matching task/rollout/sample identities.
- Teacher and student response suffixes and metadata target IDs all matched
  sampled response IDs for every microbatch.
- Deliberately permuted target metadata was rejected by the unchanged
  `_verify_worker_teacher_student_identity` guard.
- A same-length `run_notes` list plus scalar/string run metadata remained
  unchanged.
- A model-free GRPO regression compared base and overlay tensor outputs at
  both chunk boundaries: tensor keys, shapes, and values were identical; no
  teacher or credit fields were consumed. The frozen GRPO config SHA remained
  `0215a478bf8f3a31a03cde6a972d913fa50a0f74bad78b0e82cacec314eeef0e` and
  matched its attempt manifest.
- A separate CPU Ray worker imported the exact overlay file and returned the
  same path and SHA as the driver; this verifies the `PYTHONPATH` overlay is
  visible to Ray workers.
- Negative setup note: an initial Ray probe used a long `/mnt/data/...` temp
  path and was rejected by Ray's AF_UNIX 107-byte socket-path limit before a
  worker started. No model call or GPU allocation occurred. The test was rerun
  with short temp root `/tmp/m36r143` and passed; no Ray processes remained.

Preflight counters: model calls `0`; teacher forwards `0`; critic calls `0`;
optimizer updates `0`; blind/formal evaluations `0`.

## Captured preflight output

```json
{"device":"cpu","dp_shards":2,"grpo_critic_fields_consumed":0,"grpo_frozen_config_sha256":"0215a478bf8f3a31a03cde6a972d913fa50a0f74bad78b0e82cacec314eeef0e","grpo_optimizer_updates":0,"grpo_teacher_fields_consumed":0,"grpo_tensor_regression":"PASS","marker":"MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS","microbatch_rows":1,"microbatches_checked":16,"model_calls":0,"negative_misalignment":"REJECTED_BY_COMMON_WORKER_IDENTITY_GUARD","optimizer_updates":0,"ray_worker_tensorbatch_module":"/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/training_batch.py","ray_worker_tensorbatch_module_sha256":"c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53","row_metadata_keys_checked":["uids","turn_metadata","teacher_target_response_ids","turn_credit_records","turn_credit_values"],"rows_per_shard":8,"run_level_metadata_preserved":["turn_credit_condition","turn_credit_seed","response_length","run_notes"],"teacher_forwards":0,"tensorbatch_module":"/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/training_batch.py","tensorbatch_module_sha256":"c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53"}
```

The preflight itself is complete, but no new PURE_RLSD rollout has started.
The one authorized fresh retry remains pending until this code and evidence
are committed to GitHub main, reverse-verified, and the new immutable retry
config/attempt manifest passes prelaunch checks. The launcher requires the
committed verifier at the isolated row-alignment recovery root; it does not
modify the older server checkout or the active pinned SkyRL source tree.
