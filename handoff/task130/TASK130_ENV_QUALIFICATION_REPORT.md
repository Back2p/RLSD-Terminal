# Task130 环境资格结案报告

最终状态：`FAILED / ONE_SHOT_CONSUMED`。Task130 不具备完整环境资格；禁止恢复、重试或复用 Claim。

## 正式运行结果

正式运行使用提交 `fd789195db9e5c93db5f27a65ab10dab7ce2c052`。执行前 CPU 回归、真实 Docker 装配探针和 13 项合成 Docker E2E 均通过，随后一次性 Claim 与 `RUN_STARTED.json` 已创建。

| 阶段 | 结果 |
|---|---|
| Pristine 初态检查 | 3/3 通过，pytest returncode 0 |
| Pristine 冻结 Verifier | 4 个唯一测试均完成；0 passed、4 failed、0 execution errors；2 AssertionError、2 经审计的输出缺失；pytest returncode 1 |
| 新判分合同事后解析 | `VALID_NEGATIVE`，reward `0`；JUnit、控制台摘要、returncode 与 adapter 回执一致 |
| 阶段编排校验 | 失败：旧 Task126 helper 调用不存在的 `parse_pytest_summary`，抛出 `AttributeError` |
| Reference-positive | `NOT_RUN` |
| Reset | `NOT_RUN` |
| 正式 completion summary | 不存在 |

Pristine 的 Verifier 适配器确实执行完毕并写出阶段 reward=0；但宿主编排器未能完成 `phase_validated`，因此这不构成 Task130 环境资格闭环。不能把阶段 reward=0 表述成完整环境成功，也不能将 Reference 或 Reset 的未运行记成 reward=0。

Claim 和 Run-start 已存在，事件序列为 `run_started → phase_started(pristine) → run_failed(AttributeError)`。Failure receipt 记录阶段 `pristine`。只读复核确认没有 Task130 残留容器。Task129 及 Task125–128 的历史现场未改动。

## 关键证据摘要

- Task130 `FAILURE.json` SHA256：`a66f4bb24838b13c916b405c73b267da8d3869964669cd4761faef6f6ab9e1d1`
- `events.jsonl` SHA256：`a04aa108f81debf37823b85b934e4a7cf1627f835619f625e19c0f16c793fc02`
- Pristine adapter receipt SHA256：`0b08b1c8ea5c0c2b17a3bc18512f20d51f4e4ced06e9c056dd1e5b19b06a58b8`
- Pristine JUnit XML SHA256：`234fd2ef34ea0390fb275e14c6c8669dee9ab571a8d916472cdc58d79b07b9cb`
- 初态 pytest 输出 SHA256：`ae142ed6127b33742fd05e82a2fa30675cf54a0b211d16d6b0dd1e744b4d868f`
- 受控服务器原始 runner 日志 SHA256：`ce82e3493d2b568b72eda4357b8583abdead02cb6c272e7e7be9ea71a6cc2135`
- 正式运行 `PRECHECK.json` SHA256：`055746b093337a1606d393b7bd4a970b5725dcea2d7a334542d2a830a4be855e`

Task130 原始运行目录为受控服务器证据，未修改。上列 SHA256 绑定证据文件，不替代文件本身或状态解释。
