# Task129：单任务环境资格运行报告

## 最终状态

**`FAILED / ONE_SHOT_CONSUMED`；环境资格未通过。** 本次没有获得有效 Pristine reward，不能报告 `Pristine=0`、`TASK129_SINGLE_ENV_QUALIFIED` 或任务成绩。

正式 Claim 在 2026-10-22 06:19:10 UTC 创建，`RUN_STARTED` 随后写入。Pristine 容器完成初态快照和初态检查后，真实 pytest 运行返回 1；adapter 因结果不符合冻结的二值判分合同而返回 51。运行器立即停止。Reference-positive、Reset-01、Reset-02 均为 `NOT_RUN`。

## Pristine 证据

- 初态快照完成；冻结 initial-state 测试通过，return code 0。
- 冻结 Verifier 文件 SHA256 匹配：`4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15`。
- pytest 8.4.1 实际执行 4 个用例：0 passed、4 failed、0 JUnit errors、0 skipped、2 warnings；控制台与 JUnit 计数一致；pytest return code 1。
- 四个失败中，两项有 `AssertionError` 证据，另两项为测试函数内部的 `FileNotFoundError`。根据冻结合同，混合异常类型不构成有效负例；adapter 状态 `INVALID_EXIT_OR_MIXED_RESULT`，reward 为 null，reward 文件未创建。
- Docker 容器退出码 51，之后已确认无 Task129 残留容器。

这不能证明目标环境一定损坏，也不能证明 Pristine 通过。缺少 Reference-positive 结果，无法判断缺失文件是否是干净初态下的预期失败，还是环境/任务前置状态异常。Task129 不对该歧义进行事后改判。

## Claim 与执行边界

- Task129 新 Claim 已消费，绑定代码提交 `7bf72a46045a93010fe086f209a21d02483f03b6`、冻结任务源、镜像、runtime bundle、依赖树和工程 E2E receipt。
- 不自动重试、resume、替换任务或继续后续阶段。该 Claim 和失败现场保持封存。
- 无 SFT、模型、GPU、Reference 解执行或 Reset 运行；没有完成评估。
- Task125–128 的历史终态未更改。Task128 stdout SHA 在 Task129 完成后仍为冻结值 `a08247cd55e2836c0e483b2ac9fb26bdf15665ea901731ad732ebc33f52f709a`。

## 资源清理与证据

本次使用 Task125 repair1 镜像，没有 build/pull。工程 E2E 全程 `--network none`；正式 Pristine 结束后容器数为 0。Docker 根盘在工程 E2E 后剩余 50,983,825,408 bytes；正式阶段结束后为 50,983,809,024 bytes，仍高于 40 GiB 门槛。没有清理或修改共享镜像、容器、卷或缓存。

原始 pytest stdout/stderr、JUnit XML、快照、Docker 日志及完整 Claim 留在受控服务器。本分支只发布文件大小和 SHA256 索引，不上传可能包含任务内容的原始测试输出、参考解或环境状态。

## 下一步边界

任何新尝试都必须使用新任务/新 Claim，并先由 Supervisor 明确决定 FileNotFoundError 在该冻结 Verifier 中应属于可接受负例还是无效执行。不得通过修改 Task129 结果、补写 reward 或复用本 Claim 解决这一歧义。
