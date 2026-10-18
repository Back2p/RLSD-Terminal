# Task88 B-v3 U20 fixed-40 DEV evaluation preflight — revision 2

Observed on `lh4090-node031` at 2026-10-18 15:26 UTC. This is a model-free preflight receipt; it is not an evaluation result or evaluation authorization claim.

## Source and frozen inputs

- Branch: `codex/task88-b-v3-u20-closeout-20261018`.
- V2 adapter commit: `0f2daff1a037918259ea7f82e2f873141548db42`.
- V2 adapter SHA256: `e5161b5e1d8fbebd37a966528f4a890b635bd823efe8bc7499f9939e8f137267`.
- B-v3 training closeout commit/blob: `664854798e303c197497f02a0baaff580a3557fd` / `5014ca788ad6e406d7110c09f7c988ef3006ed47`.
- B-v3 U20 export tree SHA256: `b71b53739fcd86e24e1543f76e69666798866274bcc90b5e0a4cdf68dc70811a`.
- Frozen Task86 40-slot manifest SHA256: `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`.
- Frozen Task86 M3 evaluator adapter SHA256: `3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a`.
- Embedded Task86 evaluator harness SHA256: `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`.
- Embedded N20 evaluator core SHA256: `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`.
- Frozen evaluation parquet SHA256: `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`.

The pinned Python runtime is Python 3.12.14, PyTorch 2.7.0+cu128, Transformers 4.53.0, and vLLM 0.9.2. The exact Task86 M3 evaluator CPU suite passed 12/12 tests. Adapter revision 2 passes Python compilation. The preflight ran with `CUDA_VISIBLE_DEVICES` empty and Hub/Transformers offline.

## Preflight result

- Status: `TASK88_B_V3_U20_DEV_PREFLIGHT_PASS_NO_MODEL_CALL`.
- Durable preflight file SHA256: `df1e78e6dff8481b1516beb79bfaae491c201219e763aebe20f5ea0767a6ee39`.
- Canonical preflight SHA256: `a07c3711449a84afc2d4b2294541b0604f6f11b054ffd7b8bdc22631b623b0b0`.
- U20 export: 17 files, 7 weight shards, 399 tensors; config/index and tensor-shape checks pass. BF16-aligned M0/U20 comparison: 510,370,055 of 8,190,735,360 elements changed across 334 tensors; CPU loadability was already independently verified in the training closeout.
- Frozen prompt/task/environment/source hashes and reconstructed prompt token IDs pass against the same ordered M0/M2/M3 40-slot record.
- Resources: 8 expected RTX 4090 UUIDs present; every GPU reported 0 MiB; no compute PIDs; 527,018,053,632 B available RAM; 846,213,263,360 B free disk; after the frozen 128-GiB reservation, 708,774,309,888 B projected free, above the 64-GiB guard.
- Model loads/calls, generation, optimizer, critic, teacher, endpoint: all zero.
- At preflight completion, Task88 evaluation claim and evaluator run root were absent.

The preceding revision-1 preflight stopped before writing status or a claim because its own expected plan-file SHA was mistyped. The canonical plan hash and training claim agreed; revision 2 binds the actual plan-file SHA. The v1 source and its failure report remain preserved on the branch. No training or evaluation claim was consumed.

## Boundary

This preflight does not score the model. The only next permitted action, after posting this evidence and a final fresh resource check, is the already-authorized single fixed-40 Task86 in-pool DEV evaluation. It has a 320-generation-request ceiling, zero optimizer/critic/teacher budget, no retries or resumes, and no blind/generalization evaluation.
