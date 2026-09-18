# CURRENT TASK — Formal v2.1 Blind-Order Integrity Correction for Ordered Index 11 (NO MODEL)

> Supervisor correction after commit 406fc04a5cc197ea1a95192cf69b26676070d565.
> The previous blind freeze is PROVISIONAL because ordered index 11 was not structurally tested: Docker builder preflight failed before candidate build.
> Blind reservation is defined as the first 14 STRUCTURALLY_QUALIFIED identities in frozen order. Therefore index 11 must receive a real structural outcome before the blind set is final.
> No non-DEV model outcome has occurred, so this is a preregistration-consistent pre-outcome integrity correction.

## Frozen inputs

- Ordered-universe PRE-BUILD commit: 133c927fd0005a2266b73fd9e5e883ad5f0844ae
- Ordered-universe SHA256: 3f87fcb0ce7453c61b24a1b00176f138cd600a0b214d91fe083369af3efe1baa
- Source: ucsb-mlsec/terminal-bench-env@03bddac74ada2fa344df0e93b4a3ace2034294d1
- Only authorized candidate: ordered index 11 / pihole_ad_blocking_dns_server_medium
- order_key: 013a602b6f94c631916698f96abfa3cbfff6222a2f1dd3747d9f7df83ee540be
- task_tree_sha256: 9cb5a9f5d82929cbc15d152e24a0ca18b2dc93dbf7b72f43afed2cca6cf00c35
- Dockerfile SHA256: ba4c4bca589b41b93a82328b02ee40c51168c24b375b5ef207a98cec0591a57e
- instruction SHA256: 3fbe0043a400746ccd7bfff4bc427b63f7fe4a7c17eae516c9e4f0569733832c
- task.toml SHA256: 4233b08ebbdd923f63ab32264a16edb24c2acfdd45a8101da8f5eb9f6700e3f6
- test.sh SHA256: 7b59d3fb5796cc2610fe0336f9abb49f9552323d07b7610cb6a8b8168c7385ba
- tests tree SHA256: 9385aff45b98f19b1ef8432b0e3c22e183bb6e7d798b8091fdb5f07180347055

Previous index-11 result: LOCAL_DOCKER_BUILDER_NOT_READY.
Evidence says Docker daemon ping timed out before candidate build; no image/archive/SIF existed for index 11.

## Hard prohibitions

- NO Qwen/model rollout, critic, teacher, guideline, optimizer, backward, training, or evaluation.
- NO candidate other than ordered index 11.
- NO index 15+ build and NO training-screen selection.
- NO task/Dockerfile/dependency/test modification or alternate build semantics.
- NO manual blind-role choice.
- NO deletion of prior materialization evidence.

## Phase A — Docker builder health gate

Run bounded preflight:

    docker version
    docker buildx version
    docker buildx inspect --bootstrap
    docker buildx ls

Require engine reachable and linux/amd64 support.

If generic builder infrastructure is unavailable, STOP with BLOCKED_BLIND_FINALIZATION_INFRA.
Do not classify infrastructure unavailability as a task structural failure.

## Phase B — exact structural qualification of index 11

Use the exact same generic Formal-v2.1 structural procedure used for indices 0–10 and 12–14.

1. Recompute all frozen source/task hashes and require exact match.
2. Build the unchanged Dockerfile as linux/amd64.
3. If build starts and then fails because of this task/Dockerfile itself, record a genuine structural build failure. Do not repair.
4. If failure is another generic Docker/host outage, STOP BLOCKED_BLIND_FINALIZATION_INFRA.
5. If build succeeds, export archive, verify SHA256/bytes, relay unchanged, and offline-import SIF using --ignore-subuid --fakeroot with no server network.
6. Run verifier-isolated structural checks:
   - student phase: /tests/test.sh absent and /logs/verifier/reward.txt absent;
   - pristine fresh episode: immediate verify(), numeric reward exactly 0;
   - persistent marker across separate steps;
   - same-episode verifier runnable;
   - step after verify blocked;
   - teardown instances = 0;
   - fresh reset removes marker and keeps verifier files hidden.

No task-solving action and no model.

Index 11 must finish as either:
- STRUCTURALLY_QUALIFIED, or
- a genuine task-specific frozen-stage structural failure.

Infrastructure-unavailable is UNKNOWN and cannot justify skipping the task.

## Phase C — deterministic blind correction

If index 11 QUALIFIES, the first 14 qualified identities are ordered indices:
0,1,2,3,4,5,6,7,8,9,10,11,12,13.

Then corrected BLIND_PRIMARY is indices 0–11:
1. tokenizer_special_tokens_hard
2. apt_cache_depends_circular_medium
3. ray_serve_model_deployment_medium
4. mqtt_qos_level_configuration_hard
5. mcts_uct_exploration_hard
6. boost_library_version_mismatch_hard
7. metal_memoryless_render_targets_hard
8. install_name_tool_macos_rpath_hard
9. pytorch_dataloader_workers_medium
10. smote_oversampling_hard
11. model_distillation_compression_medium
12. pihole_ad_blocking_dns_server_medium

Corrected BLIND_ALTERNATE is indices 12–13:
1. metafor_meta_analysis_hard
2. outlook_pst_extraction_medium

Index 14 tcpdump_permission_denied_interface_hard becomes NON-BLIND and returns to the ordinary post-blind frozen stream.
Do not screen index 14 in this task.
Do not delete its existing SIF/evidence; mark its old provisional blind label as superseded before model access.

If index 11 receives a GENUINE task-specific structural failure under healthy infrastructure, the previous roles are scientifically confirmed:
- primary: indices 0–10 and 12
- alternates: indices 13 and 14

## Append-only correction evidence

Do not delete or rewrite historical commit 406fc04a5cc197ea1a95192cf69b26676070d565.

Create:
- docs/63_FORMAL_V21_BLIND_ORDER_INTEGRITY_CORRECTION.md
- docs/evidence/formal_v21/formal_v21_index11_correction.json
- docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json

The v2 manifest must record:
- previous provisional manifest commit/path/hash;
- correction reason;
- previous index-11 infrastructure failure;
- correction structural outcome;
- final exact 12 primary + 2 alternates;
- final role of index 14;
- target-model rollouts before/during correction = 0;
- critic/teacher/guideline/optimizer/eval = 0;
- role correction determined only by frozen order and structural outcome;
- no model/reward outcome informed role changes.

Old blind manifest is historical/provisional and is superseded by v2, not deleted.

## Storage

- No broad cleanup.
- If index 11 qualifies, retain its SIF.
- Retain existing indices 12–14 SIF/evidence for now.
- Never delete prior scientific experiment assets.
- Measure server free bytes before/after.

## Allowed final statuses

- BLIND_SET_FROZEN_CORRECTED: index 11 qualifies and roles shift to indices 0–13.
- BLIND_SET_FROZEN_CONFIRMED: index 11 has a genuine task-specific structural failure and prior roles are confirmed.
- BLOCKED_BLIND_FINALIZATION_INFRA: index 11 still has no genuine structural outcome due generic infrastructure.
- BLOCKED_ENGINEERING_GATE: source/hash/evidence integrity problem.

## Supervisor stop

Even after corrected/confirmed freeze, STOP.
NO training-screen selection, non-DEV model rollout, guideline generation, training, or blind evaluation.

## Completion format

Formal v2.1 blind-order integrity correction complete.
Commit: <sha>
Overall: BLIND_SET_FROZEN_CORRECTED / BLIND_SET_FROZEN_CONFIRMED / BLOCKED_BLIND_FINALIZATION_INFRA / BLOCKED_ENGINEERING_GATE
Corrected candidate: index 11 / pihole_ad_blocking_dns_server_medium
Docker builder healthy before task build: YES/NO
Index 11 local image build: PASS/GENUINE_TASK_FAIL/NOT_RUN
Index 11 offline SIF import: PASS/FAIL/NOT_RUN
Index 11 pristine reward=0: PASS/FAIL/NOT_RUN
Index 11 full structural qualification: PASS/FAIL/UNKNOWN
Final blind primary indices: [...]
Final blind alternate indices: [...]
Index 14 final role: ...
Non-DEV Qwen rollouts before/during correction: 0
Training-screen selected: NO
Optimizer updates: 0
Formal evaluation trajectories: 0
Server free before: ...
Server free after: ...
Report: docs/63_FORMAL_V21_BLIND_ORDER_INTEGRITY_CORRECTION.md
Corrected manifest: docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json