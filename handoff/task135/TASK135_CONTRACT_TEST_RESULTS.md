# Task135｜静态语义合同测试结果

## 裁决

**`TASK135_STATIC_SEMANTICS_QUALIFIED`**。

该状态表示冻结源码静态语义和 CPU 合同测试达到 Task135 验收条件；它不是 Docker 环境资格、Verifier 实际执行或 Reference 成功证明。

## 固定服务器复验

服务器固定 Python：**Python 3.12.14**。

在 Task135 独立 CPU workspace、对最终待交付文件执行：

| 检查 | 结果 |
|---|---:|
| 固定任务源树身份复算 | PASS；10 个文件，123,519 bytes，SHA256 `4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a` |
| 静态覆盖审计器 | PASS；5 个 Verifier 用例、5 个初态用例，未分类访问 0，未解析语义 0 |
| CPU 合同单元测试 | **19/19 PASS** |
| Python 编译检查 | PASS |
| Policy / evidence JSON 解析 | PASS |

19 项测试名称与结果：

```text
PASS test_assertion_site_cannot_be_rebound_to_another_line
PASS test_complete_frozen_source_and_provenance_contract
PASS test_frozen_source_tree_mismatch_is_rejected
PASS test_missing_frozen_case_identity_is_rejected
PASS test_missing_verifier_path_binding_is_rejected
PASS test_unproven_preexisting_input_cannot_enter_negative_allowlist
PASS test_unreviewed_dynamic_path_is_rejected
PASS test_absent_output_files_are_negative_at_exact_assertions
PASS test_directory_absence_is_a_negative_but_not_an_environment_error
PASS test_directory_containing_task_output_is_invalid
PASS test_existing_directory_without_task_artifacts_is_allowed
PASS test_file_not_found_error_is_never_a_pristine_negative
PASS test_fixture_collection_error_or_skip_is_invalid
PASS test_pytest_returncode_must_match_actual_cases
PASS test_required_input_missing_is_invalid_not_reward_zero
PASS test_reference_collection_error_or_skip_is_invalid
PASS test_reference_failure_or_missing_state_never_gets_reward
PASS test_reference_gets_reward_only_when_all_five_cases_pass
PASS test_two_reset_snapshots_must_match_pristine
```

测试覆盖冻结用例与路径身份、断言位置绑定、未审计动态路径拒绝、预期输出缺失的精确负例、初态目录条件分支、必要输入缺失与 FNF 拒绝、测试执行/收集/跳过及退出码一致性、Reference 全通过条件和 Reset 快照一致性。

## 边界与未验证项

- 未创建正式 Claim 或 RUN_STARTED。
- 未运行 Docker、冻结 Verifier、Reference、模型、GPU 或能力评估。
- Reference 脚本仅做了静态路径流审查和 `bash -n` 语法检查；它是否在实际容器中成功、后台进程是否完整退出，仍为 **NOT RUN / NOT VERIFIED**。
- 新 policy/合同模块尚未接入 Task134 生产 runner。未来任何正式 Claim 前，必须先完成独立 runner 集成、固定服务器回归及同身份的端到端工程验证；结构化报告若无法证明预期断言位置或目录分支，必须拒绝判分。

## 可复现检查入口

在 Task135 workspace 中运行 `task135_static_audit.py`、发现 `test_*.py` 的 `unittest` 测试、Python `py_compile`，并解析 policy/evidence JSON。服务器实际使用的解释器版本和执行结果如上；完整源码和策略身份见 `TASK135_SHA256SUMS.txt`。
