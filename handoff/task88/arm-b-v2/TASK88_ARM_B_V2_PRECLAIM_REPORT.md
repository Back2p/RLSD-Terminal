# Task88 Arm B-v2 preclaim report

As of 2026-10-18 (Asia/Shanghai), the conditional Task88 ruling's CPU/import,
source, configuration, data/model, and live resource gates pass. No training
claim or run root has been created. This report does not claim that GRPO has
started.

## Gate result

- V6 CPU Ray gate: failed before worker creation because the project-local
  Ray temp path exceeded the Unix socket 107-byte limit. Immutable failure
  receipt SHA256: `ddb53d6a0c400b4468b65e3cf4371dd24c03e790109b228a0be1c38ddd1ce289`.
  Counts: model/generation/rollout/optimizer/critic/teacher/evaluation all 0.
- V7 CPU Ray gate: `TASK88_RAY_DESERIALIZATION_GATE_PASS`; actual local CPU Ray
  child PID `2490050` imported the exact frozen Task83 callable identity via
  the B-v2 shim. CUDA uninitialized, vLLM absent, all model-work counters 0.
  Receipt SHA256: `5382f2e7cd66722cf8b3cfcf9343fb3b7500d8a1e4d20f2f4b09bb2c56ac2978`.
- The V7-only change is a short Ray temp directory and separate receipt path;
  V6 artifacts remain untouched.

## Frozen inputs and runtime

- Source branch: `codex/task88-arm-b-v2-ray-import-20261018`.
- V4 source commit: `52fe97871c2ba6f0dcb26e4f799e400aea5a679d`; all six V4 source,
  README, and hash-manifest files reverse-fetched byte-identically.
- Python: pinned server venv, Python 3.12.14; Torch 2.7.0+cu128, Transformers
  4.53.0, Ray 2.44.0, vLLM 0.9.2, and other pinned package versions match.
- Frozen M0 tree SHA256:
  `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`;
  14 files, 16,397,432,912 bytes. Existing CPU compatibility attestation is
  PASS (399 tensors, no missing/unexpected/shape-mismatch keys, no forward).
- Frozen Task86 train schedule SHA256:
  `953cecbf8ff563a50ec202815934c66d1f0b857a6a0d03154007bc6f83336780`;
  80 prompt rows over the same 10 frozen train tasks, 320 rollout slots.
  Train/dev disjointness is PASS; DEV manifest has 40 fixed slots.
- B-v2 config file SHA256:
  `5de629a7e4a8f06ec2f3ae8ff46620ca3ae3415c3ee8e2d9af39f47daaeb8627`;
  canonical SHA256 `3e11ecc3ece1ae5a463d8d7470e191aafb2467117fc31ec64c9eaecf50f49c6d`.
  Difference from the frozen base is exactly the nine operational paths/labels;
  seed 17, LR 1e-6, KL 0.001, temperature 0.7, top-p 0.95, TP4/SP2, H8,
  batch 4, 20 updates, 320 rollout slots, and pure-GRPO method are unchanged.

## Fresh resource and one-shot evidence

- Host `lh4090-node031`; all eight expected GPU UUIDs present, 0 MiB allocated,
  no compute PID. Available RAM about 527.3 GB. `/mnt/data/ywj` free bytes:
  `879613325312`; reserved estimate `82737677532`; post-run free floor
  `100000000000`; current disk gate PASS. No Docker container was inspected or
  modified.
- Fresh plan SHA256 (canonical):
  `d54a9fd124510d093b897514057dc249d6d3d09d990b83eb4e6f5f41bfddfd22`.
  Raw plan file SHA256:
  `be5a7e1fecb635520d2f8c716a3a02bde7543f18c2c762c41cfd4e0a34449dbe`.
- Fresh preflight status:
  `TASK88_ARM_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH`; file SHA256
  `8695cab7bc50c15d842171530c042e5a9b4f63605a29bae4500b45740e93e7c1`.
- Issue #3 conditional one-shot authorization was materialized, but not
  consumed. Authorization SHA256:
  `ecabbff1770156f4e89c357864bba4d09d17497859420f5b79c2ba7add17e638`.
- Claim absent, B-v2 run root absent. Current Task88 model calls, generation
  requests, rollouts, optimizer updates, critic calls, teacher forwards, and
  DEV trajectories are all 0.

The exact source, V7 gate receipt, both V6 failure and V7 pass receipts, plan,
preflight, and authorization must be committed and reverse-verified before a
fresh dispatch-time resource check. If that check passes, the Supervisor's
conditional GO permits exactly one Arm B-v2 launch. Any post-claim failure is
terminal; no resume, retry, Arm A recovery, or additional experiment.
