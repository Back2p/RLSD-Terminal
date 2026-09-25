# Formal v2.3 Batch-2 Pre-Qwen Freeze Result

Date: 2026-09-25

Protocol: `docs/131_FORMAL_V23_BATCH2_PRE_QWEN_FREEZE_AND_SCREEN.md` (commit:
`2f4ff56a183ed05a58bab62090fb44abaf002a82`).
Freeze parent at preparation: `afee2d1083e4ecaa5d07d929a92fdd57e6911b8e`

## Gate status

`BATCH2_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

Artifact commit: `762c965ac0d27865f0d876c76cd52c38a29d1e52`. Reverse-verification
source: GitHub `main` at that exact commit. Its parent is
`afee2d1083e4ecaa5d07d929a92fdd57e6911b8e`.

The 13 evidence files were fetched from GitHub and every raw SHA256 matched
the server/local ledger below. The fetched screening manifest's full
canonical SHA256 independently recomputed to
`adb123efaf2f968520f4463fd9683febbaa91b4629aee467c8247210591dc90a`.
The reverse-fetched manifest contains 32 tasks, 256 rollout keys, and zero
pre-Qwen model/training/evaluation counters.

## Frozen qualification and screening design

- Deterministic stream: ordered indices 291–333 (43 candidates, strictly after
  ordered index 290).
- Build outcomes: 43/43 `BUILD_PASS`.
- Runtime outcomes: 32 `RUNTIME_QUALIFIED`, 11
  `RUNTIME_QUALIFICATION_FAILED`; qualification retries: 0.
- The selected 32 tasks preserve their ascending qualified order; no family- or
  reward-aware reordering was applied.
- Screening ranks: 129–160; 8 slots/rank; 256 unique canonical keys and
  effective seeds 71024–71279.
- Full canonical screening-manifest SHA256:
  `adb123efaf2f968520f4463fd9683febbaa91b4629aee467c8247210591dc90a`.
- Recomputed canonical SHA256 equals the manifest declaration and the
  qualification summary.
- Raw manifest cross-references match the SHA256 values listed below.
- Frozen family labels use the existing instruction-only classifier. The
  candidate-type manifest's canonical SHA256 is
  `48ede1bb60475c4eaee4605e676ac1a315a7d4c358bcdbbc4615eecbb1cbe28f`.
- Classifier version is `formal_v23_primary_family_rules_v2_instruction_only`;
  classifier script SHA256 is
  `008ccb18f6078329c2a15589c4c4785ed2326ba1fde6970f280910805e3fd1d4`,
  matching Batch-1 and the current-main classifier source.

## Identity, isolation, and live preflight

- Batch-2 screening-task IDs have no overlap with the 96 Batch-0 screening
  tasks, 32 Batch-1 screening tasks, 10 DEV tasks, 16 blind-primary tasks, or
  8 blind-alternate tasks read from the frozen manifests on main.
- The frozen runtime is
  `formal-v23-forward-only-offline-runtime-20260922-r2`; relay is
  `formal-v23-forward-only-offline-relay-20260922-r2`.
- The deployed screening runner, Stage 0A action-format helper, and TermiGen
  lifecycle adapter match the current-main Git blobs used for this freeze.
- The Qwen identity matches the existing DEV identity:
  `Qwen3-8B` at
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`, context 40960.
  Configuration, tokenizer, safetensors index, and all five weight-shard
  SHA256 values were rechecked against the frozen model-identity record.
- Screening contract rechecked against the completed Batch-1 runner config:
  H8, 8 rollouts/task, generation budget 4096, max input 36608, temperature
  0.7, top-p 0.95, top-k -1, min-p 0, thinking on, stops
  `</command>` and `</action>`, TP=4, two inference engines.
- Official runner `--validate-only` returned `MODEL_FREE_PREFLIGHT_PASS`,
  verified all 32 live source/task-tree/metadata/SIF identities, the frozen
  offline runtime, all 256 keys, rank/seed ranges, and the disk guard. It
  created no output directory and made no target-model call.
- Free disk bytes at preflight: `1499527118848`; minimum: `1100000000000`.
- Before screening: model calls = 0; canonical outcomes = 0; optimizer updates
  = 0; critic calls = 0; teacher forwards = 0; blind/formal evaluation
  trajectories = 0.
- Carried cumulative screening counters before Batch-2 remain 1024 canonical
  outcomes, 1026 target-model attempts, 2 infrastructure failures, and 2
  authorized retries.

## Copied artifact SHA256 ledger

The files below were copied byte-for-byte from the completed server evidence
directory. The raw SHA256 values were independently computed on the server
and on the local staging copy before commit. Paths are relative to
`docs/evidence/formal_v23/screening/batch_002_expansion/batch_002_pre_qwen_freeze/`.

| Repository path | Raw SHA256 |
|---|---|
| `batch2_pre_qwen_freeze_summary.json` | `e28aa43b00beda10f70a45df46d500754f9d9994c97d166dbd60213a3b847193` |
| `build_attempts.jsonl` | `902d80b453bc556ceba8f9d5060055bda8426b5ffa4c2812913640a48243fd13` |
| `candidate_dispositions.jsonl` | `edad24aa45917cda6b048325366ef8af9146cf576a32bc3b277a6bcc8c8c82b6` |
| `events.jsonl` | `1a8f755ed8323bb3da3ec7f77e07797caf7b4c8f94e5a1b3cb4f0709f68f0891` |
| `implementation_identity.json` | `331155e5624bb9b099df3a1cae8d1cb44749b132a89a8e2edb7c9dffd37ee1aa` |
| `manifests/formal_v23_h8_batch2_candidate_type_manifest.json` | `7e044774dc4ad0da514243e43b23762bb47ce7122c60c6e063a3a3ed4a0ceeda` |
| `manifests/formal_v23_h8_batch2_qualification_manifest.json` | `e5adf8bc27264eb158523f42249e32b4422abd8347add95bdee9ee26a1d62297` |
| `manifests/formal_v23_h8_batch2_screen_execution_manifest.json` | `d6bc3e789fb2210f86694d77941c4b5480cc0c7cb88ca8a5425952e07e76d3bc` |
| `manifests/formal_v23_h8_batch2_source_resolution_manifest.json` | `f887ada2f532afafe9c8989a5e72fe6c617b540772fdea489f69a8a80df7dc88` |
| `qualification_attempts.jsonl` | `bdef16903e57b8e4a78479b5b63e8b43d1f05251a5c52fc542beeccde5ac9761` |
| `r2_offline_bundle_manifest.json` | `d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08` |
| `r2_runtime_identity.json` | `8fc564a679b87b9a9cd94eb814998f8e920bdf80a5fbe0f61f3205d1af8d48e2` |
| `state.json` | `e28aa43b00beda10f70a45df46d500754f9d9994c97d166dbd60213a3b847193` |

The live Qwen3-8B identity matched the frozen DEV record: `config.json`
`f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`,
`generation_config.json`
`2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2`,
`tokenizer_config.json`
`d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101`,
`tokenizer.json` `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4`,
and `model.safetensors.index.json`
`f9fdbcb91c23971c13ec5d5f2573d2349e8f61f2f049371ec699281748fdb1bc`.
The five weight shards also matched the frozen record:
`31d6a825ae35f11fb85b195b4c42c146c051e446433125a215336abdf95cbf5f`,
`5991236cea6fe21f3d43cab0f0e84448734fbbe0789816202989f2ddc9d18282`,
`c5185c4794be2d8a9784d5753c9922db38df478ce11f9ed0b415b7304d896836`,
`b5ee7de71fbf17db3d5704e0c8f2bc7d005ca9e1d7ca2aeb19827b0cfcaa917a`,
`20c2d6366ab85c90786ccdd829cd2b9e7d30ef3b2ebbb998280e7e4014b542ff`.

The screening runner SHA256 is
`3e385c3e1eebb9bef44947867b1b2f7eb8151348cdf42e68206da7267d3ef870`;
the action-format helper SHA256 is
`9e2cc0696be4f7f82cf694f18457d23c362a1557b9a9909cb833b178f398fe85`; the
TermiGen adapter SHA256 is
`c4aaeb1670a2c8da37ce3cfbef7e7dcaa83c4a7dd50d265453b87f1b57a75b41`.
Their Git blob identities match the current-main sources.

## Authorized next step

The pre-Qwen freeze gate is passed. Re-read GitHub `main` and the remote
screening directory immediately before launch, then run exactly the frozen
32-task H8 screening (ranks 129–160, seeds 71024–71279; 256 canonical keys).
Do not rerun qualification, resample, substitute tasks/seeds, or start DEV,
training, critic, teacher, or evaluation work.
