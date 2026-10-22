# Task137：index135 PRIMARY 环境资格结案报告

## 最终状态

**`FAILED / ONE_SHOT_CONSUMED`。** 唯一正式 Claim 已消费并封存。本次没有取得有效 Pristine reward；Reference-positive 与两个 Reset 均未运行。不得重试、恢复或把工程测试结果拼接为资格结果。

## 运行身份与执行前门禁

- 任务：Task122 index135，`task_000000_77c55706`。
- 正式执行代码提交：`e712d8b1ad85f1037743aadc3af6ca8c3cc1ea5c`。
- 正式运行前：固定服务器 Python 回归、Task137 真实 Docker 装配探针、V2 策略源码重核及合成四阶段 Docker E2E 均通过，并绑定该执行提交。
- 正式运行目录：`/mnt/data/ywj/task137_cross_task_env_recovery_20261022/tasks/index135-77c55706/run/`。
- Task137 Claim：`/mnt/data/ywj/task137_cross_task_env_recovery_20261022/tasks/index135-77c55706/TASK137_QUALIFICATION_CLAIM.json`。

## 正式阶段结果

| 阶段 | 结果 | 可确认事实 |
|---|---|---|
| Pristine 初态检查 | PASS | 初态快照及冻结初态测试通过，JUnit 和退出状态已保存。 |
| Pristine Verifier adapter | FAILED | adapter 在 pytest 启动前触发 `FileNotFoundError`；未生成 Verifier JUnit、调用报告或 reward。 |
| Pristine 判分 | 无 | 不存在有效 reward；不能把 adapter 启动错误记作 reward=0。 |
| Reference-positive | NOT_RUN | Pristine 未通过，状态机按失败停止。 |
| Reset-01 / Reset-02 | NOT_RUN | 未启动。 |
| 最终成功 summary | 不存在 | 没有生成 `TASK137_PRIMARY_ENV_QUALIFIED`。 |

## 根因（基于只读 traceback 与执行器源码）

正式 Pristine 的初态测试已经通过，随后调用 Verifier adapter。traceback 显示 adapter 在 `validate_runtime_verifier_source()` 中检查冻结运行时源码时，沿 `validate_task137_runtime_sources()` 对 Reference 文件执行 SHA256 读取，最终因文件不存在而退出。错误是读取阶段依赖的 Reference 文件，不是冻结 Verifier 内某项测试执行产生的异常。

原因是正式 Docker 启动合同不一致：`_docker_command()` 仅在 `phase == "reference"` 时挂载 `/task137-reference`；但 `task137_verifier_adapter.py` 对 Pristine 和 Reference 都无条件调用 `validate_runtime_verifier_source()`，该函数继而无条件校验 `/task137-reference/solve.sh`。装配探针以 `reference=True` 运行，因此通过；合成四阶段 E2E 也未覆盖“Pristine adapter 在无 Reference 挂载时执行真实冻结源身份检查”的组合，故未提前发现。

因此本次属于生产编排中的挂载/阶段依赖缺陷。它没有检验任务的 Pristine 负例，也没有证据表明策略 V2、冻结 Verifier 或 Reference 本身有误。

## 只读封存核验

受控服务器上的原始记录核验得到：

- Claim 状态：`CONSUMED`；`retry_allowed=false`。
- RUN_STARTED：存在且绑定上述正式代码提交。
- failure receipt：`FAILED / ONE_SHOT_CONSUMED`，失败类型 `GateError`。
- 事件顺序：`claim_consumed` → `run_started` → `phase_started:pristine`；没有 `phase_validated`。
- Pristine 初态证据存在；Verifier adapter stderr 哈希为 `56ad56a71ae61841923a7d4eff43f958c22c626bfd8ccf1de0be69dbb0f8bde9`。
- 唯一 Task137 容器已退出，无遗留的 Task137 容器。
- 最后只读核验时 Docker 根盘可用 `50,947,715,072` bytes（约 `47.45 GiB`）。

原始敏感输出仍留在受控服务器；仓库只保留脱敏阶段结论与原始证据哈希。完整回执 SHA256 见 `TASK137_FINAL_CLAIM.json`。

## 结论与边界

Task137 的策略勘误与执行前工程门禁通过，但 PRIMARY 环境资格未通过。正式运行仅完成了初态检查，冻结 Verifier pytest 未启动，故不能报告任何 reward、Reference 成功或环境合格结果。Task136 仍是独立的 `PRECLAIM_BLOCKED` 历史状态，不受本次运行改变。

本次正式额度已经消费。本报告只记录事实，不授权修复后重跑；后续如需新的正式资格运行，必须由 Supervisor 另行批准新的任务与 Claim。
