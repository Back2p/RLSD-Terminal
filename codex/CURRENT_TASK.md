# CURRENT TASK — Recover DEV4 Method Gate, Then Run Monday N=36 Pilot

> Monday pilot protocol:
> `docs/133_MONDAY_DEADLINE_N36_PILOT_PROTOCOL.md`
>
> Teacher-guideline policy:
> `docs/134_FROZEN_TEACHER_GUIDELINE_DERIVATION_POLICY.md`
>
> Method-gate engineering recovery:
> `docs/135_MONDAY_METHOD_GATE_ENGINEERING_RECOVERY.md`
>
> Stage-A IPC path correction:
> `docs/136_MONDAY_DEV4_TMPDIR_IPC_PATH_CORRECTION.md`
>
> Stage-A Ray socket path correction:
> `docs/137_MONDAY_STAGE_A_RAY_SOCKET_PATH_CORRECTION.md`
>
> Stage-A metadata handoff correction:
> `docs/138_MONDAY_STAGE_A_SINGLE_ENGINE_METADATA_HANDOFF.md`
>
> Recovery protocol commit:
> `e829de11d7f55c5a5f2a96a7daa97aed541e4284`

## Current state

Previously verified GitHub main and server execution-clone base, before the
metadata-handoff amendment:

`cb9d687dfda3352327ab3a1d3f5dcc5bf8351f6a`

The single-engine metadata-handoff fix is committed and reverse-verified in
`cd6411ff49c3689f04015a806923925df7206667`. A fresh, model-free-validated
`tmpfix5` config set now exists on the server and has been copied into this
checkout, but its config freeze amendment has not yet been pushed. No new GPU
attempt has started.

Frozen and verified:

- N=36 train pool;
- DEV4 / DEV6 split;
- 40/40 teacher-only guideline manifest;
- prompt-isolation preflight;
- exact Qwen3-8B identity.

Method gate is still blocked.

Recorded GRPO startup failures:

- tokenizer proxy serialization recursion;
- FSDP initialization CUDA OOM;
- Stage-A vLLM ZMQ IPC path exceeded the 107-byte AF_UNIX limit before any
  generation request; see doc 136;
- after shortening `TMPDIR`, Ray's plasma-store AF_UNIX path still exceeded
  107 bytes because `RAY_TMPDIR` remained too long; this failed in `ray.init`
  before actor/model initialization; see doc 137;
- Stage-A tmpfix4 initialized Qwen3-8B and reached the DEV4 generation call,
  then raised `KeyError: engine_stop_details` because SkyRL's trajectory
  routing wrapper discarded the pilot's exact output metadata; see doc 138.

The tmpfix4 fsynced accounting ledger records 16 target-generation request
attempts (4 DEV4 tasks x 4 samples), but no completed rollout-batch event and
no raw assistant journal. Do not assign rewards or reuse this attempt.

No valid method-gate result exists yet.

Scientific counters remain:

- target-model generation request attempts in tmpfix4 = 16
- completed reward rollouts / canonical gate rows = 0
- optimizer updates = 0
- teacher forwards = 0
- critic calls = 0
- DEV evaluation = 0
- seed17 training = NOT_STARTED

Batch-3 remains deferred.

## Execute now

### A0. Exact metadata handoff correction

1. Implement and test the documented single-engine metadata passthrough in
   `docs/138_MONDAY_STAGE_A_SINGLE_ENGINE_METADATA_HANDOFF.md`.
2. Preserve the tmpfix4 log and accounting ledger; use a fresh attempt ID/run
   directory for any subsequent GPU launch.
3. The tmpfix5 configs have already been generated and all four passed the
   pinned SkyRL `validate_cfg`; verify their manifest/config hashes and the
   shared Stage-A config SHA in doc 138.
4. Commit/push the tmpfix5 config artifacts, updated incident record, and
   CURRENT_TASK to GitHub main; fetch them back and verify hashes on the
   server execution clone before launching another gate attempt.
5. Run only the fresh tmpfix5 GRPO Stage-A gate after all checks pass.
6. This is not an FSDP OOM; keep Stage A TP=4. Stage B remains unauthorized.

### A. Verify tokenizer repair

1. Fetch latest main.
2. Verify execution clone contains `e8c6d72`.
3. Run model-free dataset/tokenizer construction preflight.
4. Require the ModeAwareTokenizer path to construct the frozen DEV4 dataset
   with `num_workers=1` and no recursion/serialization failure.
5. Do not change tokenizer/chat-template semantics.

### B. Recovery Stage A

6. Update the Monday config materializer for ALL four trainable methods and
   both gate/seed17 phases to include identically:
   - `trainer.policy.fsdp_config.cpu_offload=true`
   - `+trainer.policy.gradient_checkpointing=true`
   - `trainer.gradient_checkpointing=true`
7. Require launch env:
   `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`
8. Keep vLLM TP=4 in Stage A.
9. Keep all scientific settings unchanged.
10. Regenerate four gate configs and record new resolved-config hashes.
11. Run focused tests / py_compile / git diff --check.
12. Commit/push the Stage-A engineering amendment before the GPU retry.
13. Preserve the failed attempt log and do not reuse its run directory.
14. Use the new attempt-specific DEV4 gate configs committed with doc 137;
    verify their shared normalized config hash equals the frozen Stage-A hash.
15. Use the fresh short Ray root and matching short `TMPDIR`, `TMP`, and `TEMP`
    specified in doc 137, following the existing Task16 runner convention.
    Keep TP=4 and all scientific and Stage-A memory settings unchanged.
16. From a clean Ray/GPU state, run GRPO DEV4 one-update gate. Stage B is
    permitted only if this produces a reproducible FSDP initialization OOM.

If GRPO completes one optimizer update without OOM:

- Stage A PASS;
- use the exact same Stage-A runtime profile for PURE_RLSD, HINDSIGHT,
  HINDSIGHT_RLSD;
- do NOT enter Stage B.

### C. Recovery Stage B only if Stage A still OOMs

14. Preserve Stage-A stack/config/memory evidence.
15. Change ONLY:
    `generator.inference_engine_tensor_parallel_size=2`
16. Retain all Stage-A memory safeguards.
17. This TP2 layout is the prior Task16 known-working Qwen3-8B runtime profile.
18. Regenerate/hash/commit the Stage-B configs.
19. Retry GRPO gate once from a clean Ray/GPU state.

If Stage B still FSDP-OOMs:

STOP:
`MONDAY_PILOT_FSDP_MEMORY_BLOCKED_AFTER_KNOWN_WORKING_RECOVERY`

Do not reduce model size, task count, N, rollouts, or use Qwen3-1.7B.

### D. Finish method gate

20. After GRPO passes, run:
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
21. All arms use the SAME recovered runtime profile.
22. Require all existing mechanism diagnostics and exactly one valid optimizer
    update per trainable arm.
23. Commit/push gate evidence.
24. Record:
    `MONDAY_PILOT_METHOD_GATE_PASS`

### E. Immediately run seed17 pilot

25. Without another Supervisor round-trip:
    - N=36
    - seed17
    - 9 updates/method
    - 144 trajectories/method
    - fixed order GRPO -> PURE_RLSD -> HINDSIGHT -> HINDSIGHT_RLSD
26. Validate final exports.
27. Run frozen DEV6 pilot evaluation.
28. Generate Monday result pack.

## Hard rules

- exact Qwen3-8B only
- no Batch-3 before Monday result pack
- no blind
- no Terminal-Bench
- no coefficient changes
- no student guideline leakage
- no method-specific runtime profile differences
- no silent retry beyond the staged recovery and the explicitly recorded,
  non-scientific IPC/Ray socket path corrections in docs 136-137

Storage guard remains 1.1 TB.
