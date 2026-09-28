# TASK03 build02 premodel gate hashes

- Premodel manifest SHA256: `bc5d5f1acb1343454d25235cc5d159eeabc89f049966989d73477c6f12198737`
- GitHub package reverse-verification record: `docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build02/reverse_verification/TASK03_PREMODEL_PACKAGE_REVERSE_VERIFIED.json`; package content commit `9724d9ef30197d3dc3556e23ea3687949241dc4b`; record SHA256 `492e5b1082ca1c1ee9ac66ec59ecf7d83201e32d1dd6dc69f0eb6036fd908de4`.
- Runtime import preflight: `preflight/task03_runtime_import_preflight.json`, SHA256 `d5fdccd6eee1fa606b26e0c238b798b9eafc03008150f8652ff47a5be395983b`, status `TASK03_RUNTIME_IMPORT_PREFLIGHT_PASS`.
- Runtime-matched BASE model-free preflight: `preflight/task03_base_runtime_matched_preflight.json`, SHA256 `f7645340fcaf5c5e99f6b88908b943bd687ea121b38d833a47069f78bdab43c7`, status `TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS`.
- Premodel attestation: `status/TASK03_PREMODEL_ATTESTATION.json`, SHA256 `3e2bee1c1f3f3d45061e3d1f62e806e3d83d217ece5f658340336309d10a34bc`, status `TASK03_PREMODEL_ATTESTATION_PASS`.
- Remote host/runtime: `lh4090-node031`, Python `3.12.14`; free disk `2,035,828,563,968` bytes; projected free after TASK03+worst-case TASK04 reservations `1,216,528,563,968` bytes; hard guard `1,100,000,000,000` bytes; eight RTX 4090s at 0 MiB.
- Counters at attestation: model calls, reward rollouts, optimizer updates, critic calls, teacher forwards, blind evaluation, and formal evaluation all `0`.
- All 32 static files (including the UTF-8 base64 representation of the Parquet) were reverse-fetched from main and exact-compared with the local source package. The decoded Parquet round-trip SHA256 equals the original `99041292f6e9bf0ad17396114847a38e73f39341fd227076ef6d1f151aff5635`.

This is a model-free prelaunch attestation, not a model-call authorization.
