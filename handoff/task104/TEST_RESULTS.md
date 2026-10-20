# Task104 CPU 测试结果

## 环境与范围

- Python：3.12.13（本机 CPU-only）
- pytest：8.4.1（通过 `uvx` 临时环境调用）
- CUDA：命令中显式设置 `CUDA_VISIBLE_DEVICES=""`
- 未导入生产 Qwen 权重；未启动 Ray、Apptainer、API、训练、真实 rollout 或评估。

## 命令与结果

```text
CUDA_VISIBLE_DEVICES="" uvx --python 3.12 --with pytest==8.4.1 pytest -v \
  tests/test_interaction_recorder.py \
  tests/test_termigen_skyrl_env.py \
  tests/test_termigen_env.py
============================= test session starts ==============================
platform darwin -- Python 3.12.13, pytest-8.4.1
collecting ... collected 24 items
tests/test_interaction_recorder.py::test_synthetic_generator_feedback_equals_persisted_and_next_model_input PASSED
tests/test_interaction_recorder.py::test_parser_rejection_is_recorded_and_tool_fields_are_not_applicable PASSED
tests/test_interaction_recorder.py::test_identity_requires_environment_and_code_hashes PASSED
tests/test_interaction_recorder.py::test_receipt_is_exclusive_and_never_overwrites PASSED
tests/test_interaction_recorder.py::test_unavailable_fields_are_explicit_and_synthetic_verifier_is_not_hidden_truth PASSED
tests/test_interaction_recorder.py::test_unbound_evidence_mode_fails_in_env_init_before_model_request PASSED
tests/test_interaction_recorder.py::test_receipt_creation_failure_prevents_first_model_request PASSED
tests/test_interaction_recorder.py::test_model_input_write_failure_prevents_model_request PASSED
tests/test_interaction_recorder.py::test_feedback_write_failure_blocks_next_model_request PASSED
tests/test_interaction_recorder.py::test_action_receipt_failure_prevents_tool_side_effect PASSED
tests/test_interaction_recorder.py::test_event_payload_hash_is_canonical PASSED
tests/test_termigen_skyrl_env.py::test_parser_matches_frozen_endless_contract PASSED
tests/test_termigen_skyrl_env.py::test_wrapper_preserves_raw_and_postprocessed_action_and_terminal_lifecycle PASSED
tests/test_termigen_skyrl_env.py::test_wrapper_propagates_frozen_dependency_relay_contract PASSED
tests/test_termigen_env.py::test_step_ordering_and_action_observation_trace PASSED
tests/test_termigen_env.py::test_nonzero_return_code_is_retained PASSED
tests/test_termigen_env.py::test_timeout_is_explicit_and_bounded PASSED
tests/test_termigen_env.py::test_inner_timeout_preserves_episode_for_next_command PASSED
tests/test_termigen_env.py::test_outer_watchdog_fails_closed_and_force_cleans_owned_instance PASSED
tests/test_termigen_env.py::test_verifier_missing_reward_fails_closed PASSED
tests/test_termigen_env.py::test_pre_step_journal_is_written_before_adapter_step PASSED
tests/test_termigen_env.py::test_cleanup_is_idempotent_and_invalid_lifecycle_is_clear PASSED
tests/test_termigen_env.py::test_verifier_material_is_hidden_until_verify_and_step_closes_afterward PASSED
tests/test_termigen_env.py::test_provenance_bridge_forwards_ordered_text_without_tokenizer_claim PASSED
============================== 24 passed in 0.06s ==============================
```

本轮最终复跑耗时会因本机环境变化，测试数量是验收口径。原始输出记录在 `evidence/pytest_task104_cpu.log`。

## 覆盖范围

- 11 项 Task104 recorder/生产环境包装器 CPU 测试：多轮模型输入—环境反馈—下一轮请求一致性、receipt hash chain、行动解析与 parser rejection、stdout/stderr/returncode、Verifier 可用返回值、隐藏断言 `NOT_EXPOSED`、缺失字段状态、exclusive create 和权限、身份哈希格式、低层磁盘写失败。
- 13 项既有 TermiGen SkyRL wrapper / environment adapter 回归：parser、turn 生命周期、dependency relay、命令顺序、非零退出码、超时、journal 写入、Verifier 隔离及 provenance bridge。

这些测试证明的是 CPU fixture 和代码接口行为。它们不证明真实 SkyRL package 已部署补丁、真实容器可用、实际模型看到的 token IDs 与日志文本完全对应，也不证明 Verifier 隐藏断言。

补充限制：扩展收集到 `tests/test_terminal_rlsd.py` 时，本机缺少 PyTorch，收集阶段报 `ModuleNotFoundError: No module named 'torch'`。该文件未纳入本轮执行；未为此安装 PyTorch，也未加载模型。Task104 针对 recorder、TermiGen wrapper 和 adapter 的 24 项 CPU 测试不依赖 PyTorch。

## Pinned SkyRL patch check

测试准备期间从 `NovaSky-AI/SkyRL` 精确 commit `fc591709e31e215c0147db748cb03208bb1c9e8b` 建立隔离临时 clone，应用 Task104 patch，执行 `git diff --check` 和 `py_compile` 成功；临时副本不是本仓依赖或生产运行目录。此项为源码补丁可应用性检查，不是 Ray / GPU 集成测试。
