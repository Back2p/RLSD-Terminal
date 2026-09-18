# Formal v2.1 ordered universe and blind materialization

## Pre-build freeze

- Status: `PRE_BUILD_ORDERED_UNIVERSE_FROZEN`
- Source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- Raw metadata-complete tasks: `3566`
- Permanent DEV exclusions: `12`
- Global identity/tree collision exclusions: `0`
- Ordered candidates after frozen exclusions: `3554`
- Duplicate full-tree groups: `0`
- Ordering salt: `formal-v21-termigen-confirmatory-v1`
- Ordered-universe JSON SHA256: `3f87fcb0ce7453c61b24a1b00176f138cd600a0b214d91fe083369af3efe1baa`
- Ordered-universe PRE-BUILD commit: `133c927fd0005a2266b73fd9e5e883ad5f0844ae`

The complete ordered candidate list is stored in `docs/evidence/formal_v21/formal_v21_ordered_universe.json`.
The candidate order is determined only by the frozen source commit, task identity, full task-tree hash, and the preregistered salt.

## Hard stop before candidate builds

At this freeze point, no candidate image build, archive relay, SIF import, verifier run, target-model rollout, reward screening, critic run, teacher run, optimizer update, or formal evaluation has started.

The next phase may process candidates one at a time in this exact order, after this commit is pushed. The process must stop after the first 14 structural qualifiers, reserving 12 primary and 2 alternates, and must not select the later 48-task training-screen window in this task.

## Structural qualification and blind freeze

- Status: `BLIND_SET_FROZEN`
- Materialization window (UTC): `2026-09-18T07:02:42.585914+00:00` to `2026-09-18T08:12:13.071648+00:00`
- Ordered-universe PRE-BUILD commit: `133c927fd0005a2266b73fd9e5e883ad5f0844ae`
- Ordered-universe JSON SHA256: `3f87fcb0ce7453c61b24a1b00176f138cd600a0b214d91fe083369af3efe1baa`
- Candidates structurally attempted: `15`
- Local `linux/amd64` builds PASS: `14`
- Offline SIF imports PASS: `14`
- Pristine verifier reward `0` PASS: `14`
- Fully structurally qualified: `14`
- Structural failures: `1` (`LOCAL_DOCKER_BUILDER_NOT_READY`, ordered index `11`)
- Server free bytes before materialization: `533924179968`
- Server free bytes after materialization: `519237709824`
- Server emergency floor: `60000000000`

The failed index 11 (`pihole_ad_blocking_dns_server_medium`) stopped at local Docker builder preflight with `Docker builder is not ready for linux/amd64`; no candidate image, archive, SIF, or server qualification artifact was created for that index. Docker Desktop was restarted locally before continuing with the next frozen index. No Dockerfile, task, verifier, source, or ordering rule was changed.

The first 12 qualified identities in frozen order are reserved as `BLIND_PRIMARY`:

1. `tokenizer_special_tokens_hard`
2. `apt_cache_depends_circular_medium`
3. `ray_serve_model_deployment_medium`
4. `mqtt_qos_level_configuration_hard`
5. `mcts_uct_exploration_hard`
6. `boost_library_version_mismatch_hard`
7. `metal_memoryless_render_targets_hard`
8. `install_name_tool_macos_rpath_hard`
9. `pytorch_dataloader_workers_medium`
10. `smote_oversampling_hard`
11. `model_distillation_compression_medium`
12. `metafor_meta_analysis_hard`

The next two qualified identities are reserved as `BLIND_ALTERNATE`:

1. `outlook_pst_extraction_medium`
2. `tcpdump_permission_denied_interface_hard`

The immutable per-candidate evidence is in `docs/evidence/formal_v21/formal_v21_structural_qualification_ledger.jsonl`, SHA256 `a51232099823561629eb9dbb8606400e9e1b854fa25352554f321014f0f54f36`. The frozen reservation is in `docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json`.

## Model-free stop condition

Before this blind freeze:

- non-DEV target-model rollouts: `0`;
- model reward screening: `0`;
- Hindsight critic runs: `0`;
- privileged teacher/guideline generation: `0`;
- optimizer updates/backward passes: `0`;
- formal evaluation trajectories: `0`;
- 48-task training-screen window selected: `NO`.

The blind manifest was committed and pushed before any later training-screen materialization or Qwen screening. Per the task instruction, execution stops here.
