# Runtime Rollout → GRPO → One-Step RLSD Validation

Date: 2026-09-14
Task: codex/08_RUNTIME_ROLLOUT_GRPO_ONE_STEP.md
Overall gate: PASS

This is a runtime-chain validation, not a training result. The accepted runs completed one policy optimizer step each and stopped there.

## 1. Safety and execution boundary

- Host: lh4090-node031, user ywj.
- All mutable runtime files were under /mnt/data/ywj/rlsd_terminal_runtime08.
- The model was read from /mnt/data/ywj/world_model_phase2_pilot_20260827/models/Qwen3-1.7B and was not modified.
- No sudo, system package installation, /etc, /usr, or /opt edit, global Ray/Apptainer change, or unrelated process termination was used.
- Accepted runs used CUDA_VISIBLE_DEVICES=0,1; GPUs 2–7 were not allocated. The final server check showed 0 MiB on all eight GPUs and no owned runtime processes.

## 2. Locked runtime

The accepted jobs used the audited source pins:

- Endless: 99f4c74b75faacf21e53d3dc01df170902e924cb
- SkyRL: fc591709e31e215c0147db748cb03208bb1c9e8b
- RLSD reference: aca313b978de4fb3a509ddf1831bf61fe597a2eb
- Project patch: patches/skyrl_fc591709_terminal_rlsd.patch

The project-local GPU environment passed the import/CUDA sanity check:

    Python 3.12.14
    ray 2.44.0
    torch 2.7.0+cu128; CUDA available; RTX 4090 canary passed
    vllm 0.9.2
    skyrl-train 0.1.0
    skyrl-gym 0.1.1
    transformers 4.53.0
    flash-attn 2.8.0.post2
    flashinfer-python 0.2.6.post1+cu128torch2.7
    xformers 0.0.30

The real model path was accepted by both vLLM and the SkyRL policy worker.

## 3. Real Endless task and verifier

Selected task: task_000000_02c76919.

- Staged task directory: /mnt/data/ywj/rlsd_terminal_runtime08/tasks/task_000000_02c76919
- SIF SHA256: 3f3b02b6f6a76e2bac92db25df4ac9d1b1577e51bc08cf34e71f76fca8e4e75d
- Provenance: /mnt/data/ywj/rlsd_terminal_runtime08/tasks/task_000000_02c76919/staging_provenance.json
- verifier_bytes_unchanged: true in the staging provenance.
- The separate real-container smoke ran initial tests, executed the known solution inside the Apptainer task container, and ran final verification: 4 passed.

The runtime dataset contains two copies of this task so that the two-policy-GPU FSDP topology does not truncate the training batch to zero. The public prompt does not contain the oracle guideline. The teacher-only sidecar is /mnt/data/ywj/rlsd_terminal_runtime08/data/oracle_guideline.jsonl. Its guideline is derived from the verified solution artifact and is attached only through extra_info.oracle_guideline.

## 4. Real multi-turn rollout

Accepted baseline run log: /mnt/data/ywj/rlsd_terminal_runtime08/logs/baseline_runtime_2gpu_v10.log

Accepted RLSD run log: /mnt/data/ywj/rlsd_terminal_runtime08/logs/rlsd_runtime_2gpu_1.log

Both jobs used use_conversation_multi_turn=true, max_turns=2, the real Endless environment, and stop control at </command> to bound the Qwen chat turn. The logs contain a genuine environment cycle, including:

    <command>mkdir -p /home/user/deployment</command>
    Command executed successfully. Output:
    (exit_code=0)
    <|im_start|>assistant
    <command>echo "SERVICE_NAME=inventory-api\nIMAGE_TAG=v1.4.0\nREPLICAS=3\nPORT=8080" > /home/user/deployment/service_release.conf</command>
    Command executed successfully. Output:
    (exit_code=0)

Thus the model output was sent through the real SkyRLContainerEnv, the real Apptainer-backed command executor returned an observation, and the next model turn was generated from the updated conversation. The final verifier remained the unchanged binary Endless reward path. These two-turn trajectories did not finish the manifest file, so the accepted training batch had binary rewards all equal to 0; this is a rollout/plumbing smoke, not a task-success score.

## 5. Runtime GRPO gate

PASS. The resolved runtime configuration recorded:

    trainer.algorithm.advantage_estimator: grpo
    generator.n_samples_per_prompt: 4
    environment.env_class: endless

The two task rows were each repeated four times, giving eight trajectories. The pinned SkyRL call chain used compute_advantages_and_returns with adv_estimator=grpo, which dispatches to compute_grpo_outcome_advantage in the pinned skyrl-train source. The runtime log recorded group-level raw reward/advantage metrics, the expected response tensor layout, and a finite actor update. For the accepted smoke, all groups were homogeneous zero-reward groups:

    reward/avg_pass_at_4: 0.0
    reward/avg_raw_reward: 0.0
    loss/avg_raw_advantages: 0.0

No mixed-outcome group was observed within this bounded run. This is recorded as MIXED_SIGNAL_NOT_OBSERVED, not as a GRPO implementation failure. The homogeneous group correctly produced a zero learning signal without NaN/Inf.

## 6. Runtime loss-mask and teacher alignment

The RLSD run resolved trainer.terminal_rlsd.enabled=true and emitted:

    terminal_rlsd/missing_oracle_ratio: 0.0
    terminal_rlsd/teacher_forward_time: 0.2801 s
    terminal_rlsd/action_token_ratio: 0.6369
    terminal_rlsd/delta_mean: -0.2022
    terminal_rlsd/delta_abs_mean: 0.2684
    terminal_rlsd/weight_mean: 1.0

The patched worker performs both forwards with the same current policy module; the teacher forward is inside torch.no_grad(). The patched trainer calls build_teacher_batch with the original chat history plus the teacher-only guideline and the exact response_ids returned by the generator. The alignment implementation copies those IDs verbatim and does not decode and re-tokenize the sampled response.

The project-owned dump check was run against the real serialized training batches:

    same_response_id_multiset: True
    matched_rows: 8
    matched_student_tensors_and_masks_equal: True
    teacher_target_ids_equal_student_response_ids: True
    student_response_mask_shape: [8, 1284]
    student_loss_mask_shape: [8, 1284]
    teacher_sequence_shape: [8, 1952]
    teacher_attention_shape: [8, 1952]
    rlsd_training_tensors_finite: True

The teacher/student log-probability shape contract is also exercised by the successful RLSD worker call: build_terminal_rlsd_advantages rejects any shape mismatch among teacher log-probabilities, student log-probabilities, advantages, and loss_mask, and the runtime completed that call.

The pinned multi-turn generator sets loss_mask=1 only for generated model output tokens and appends zero mask entries for template/observation tokens. The existing actor loss continues to multiply by this loss_mask; RLSD only reweights the existing GRPO advantage and does not create observation credit.

## 7. Same-batch baseline/RLSD comparison

The baseline and RLSD accepted jobs used the same task, model, config, seed, group size, and stop-bounded rollout settings. vLLM returned the same response ID multiset but placed two rows in a different order between the independent jobs. scripts/verify_runtime_dump_alignment.py matched rows by an exact response-token hash. After matching, all of the following were exactly equal for all eight responses:

    sequences
    attention_mask
    response_mask
    loss_mask

Both runs had identical binary verifier rewards and identical pre-RLSD raw GRPO advantages (0.0 for the homogeneous zero-reward groups). This is the accepted same-rollout-group comparison; a future formal experiment should capture one rollout once and fork baseline/RLSD computations in-process if row-order identity is required rather than hash-matched group identity.

## 8. One optimizer step

### Baseline

Log: baseline_runtime_2gpu_v10.log

    policy_update_steps: 1.0
    policy_loss: 0.0
    raw_grad_norm: 0.0
    timing/generate: 78.9605 s
    timing/policy_train: 6.7257 s
    timing/step: 93.9591 s
    Training done!

Status: PASS, ZERO_SIGNAL_STEP.

### Terminal-RLSD

Log: rlsd_runtime_2gpu_1.log

    policy_update_steps: 1.0
    policy_loss: 0.0
    raw_grad_norm: 0.0
    timing/generate: 79.0066 s
    timing/policy_train: 7.1490 s
    timing/step: 94.9359 s
    Training done!

Status: PASS, ZERO_SIGNAL_STEP. RLSD diagnostics were emitted and all diagnostic/training tensors were finite. The zero gradient is expected here because the real verifier produced an all-zero homogeneous GRPO group; it is not evidence of learning or convergence.

## 9. GPU and failure accounting

- Accepted allocation: 2 × RTX 4090 (CUDA_VISIBLE_DEVICES=0,1).
- vLLM tensor parallel size: 2.
- FSDP policy/reference placement: 2 GPUs; no critic model.
- Exact peak GPU memory was not instrumented in the accepted jobs (record_memory=false). A post-run nvidia-smi check showed 0 MiB on every GPU, so no post-run value is being misreported as a peak.

Earlier bounded attempts were not used as acceptance evidence: single-GPU policy initialization OOMed; a one-row dataset was correctly filtered to zero under the two-GPU topology; unbounded Qwen output failed to produce a bounded command turn; and a final greedy retry hit a pinned vLLM V1 CUDA illegal-memory access before producing a batch. The accepted temperature-0.2 stop-bounded runs completed cleanly.

## 10. Repository validation

Using the project-local server venv after installing pytest into that same
YWJ-owned venv:

    pytest -q: 6 passed in 11.80 s
    scripts/smoke_terminal_rlsd.py: status=ok
    target_alignment: true
    flag_off_baseline_equivalent: true
    observation_credit_unchanged: true

The real dump comparison was run by
scripts/verify_runtime_dump_alignment.py. `git diff --check` also passed.

## 11. Remaining risk and formal-PoC boundary

The runtime chain is ready for formal PoC design, but this report does not claim a Terminal-RLSD improvement. Remaining risks are:

1. The smoke used one real task duplicated to eight trajectories and observed no positive or mixed reward; meaningful GRPO/RLSD learning signal remains untested.
2. The accepted validation used two GPUs for correctness and did not validate 8-GPU throughput, memory headroom, or multi-node behavior.
3. The task was intentionally bounded at two turns for the smoke and did not reach a successful final verifier state in the training batch.
4. The independent baseline/RLSD jobs had a row-order permutation; hash matching proves the same response group and masks, while an in-process single-rollout fork is still preferable for formal causal comparisons.
5. The </command> stop override was needed to obtain a genuine bounded multi-turn Qwen rollout with this model/runtime combination and should be reviewed as part of the formal experiment configuration.

Conclusion: the three Task 08 hard gates pass for runtime validation. Formal 8-GPU baseline-versus-Terminal-RLSD experiment design should begin only with positive/mixed-reward task coverage, explicit peak-memory capture, and a single-rollout baseline/RLSD comparison protocol.
