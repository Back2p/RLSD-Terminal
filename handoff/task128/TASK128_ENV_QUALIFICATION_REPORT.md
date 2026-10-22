# Task128 环境资格结案报告

## 最终裁决

`FAILED / ONE_SHOT_CONSUMED`。正式运行在 Pristine 阶段启动了冻结 Verifier，但 Task128 adapter 未能解析 pytest 输出，因此没有写入 reward。Reference-positive 和两个 Reset 阶段均未启动；Task128 不具备环境资格。不得重试、恢复、补跑，也不得将本次记为 `Pristine=0`。

Task127 的历史状态及现场不变。Task128 运行所用代码是提交 `d8c4ecebfa5d1237bae2f23b432114490dbe4396`；下文的解析器修复是在正式 one-shot 结束后另行完成的 CPU-only 修复，不能追溯改变该次运行结果。

## 阶段结果

| 阶段 | 结果 | 证据边界 |
|---|---|---|
| Task127 curl 分析 | `PARTIAL` | curl 位于 `tests/test.sh` 的 uv/pytest 安装引导；为何下载停滞无法确认 |
| Task128 固定服务器 CPU 回归（启动前） | `PASS` | Python 3.12.14，三组回归原有 70 项通过 |
| 真实 Docker 装配探针 | `PASS` | 冻结镜像；`--network none`；只检查文件/权限/解释器；无任务逻辑、参考动作或 Verifier |
| 最终只读预检 | `PASS` | 2026-10-22 05:33:48 UTC；当时 claim、run root、RUN_STARTED 均不存在 |
| Task128 正式 Claim | 已创建并消费 | `TASK128_QUALIFICATION_CLAIM_V1`，仅一次，无 retry/resume |
| Pristine | `FAILED` | pytest 被调用并返回 1；adapter 返回 51，因摘要解析拒绝而未写 reward |
| Reference-positive | `NOT_RUN` | Pristine 阶段失败后停止 |
| Reset 01/02 | `NOT_RUN` | Pristine 阶段失败后停止 |
| summary / 完成回执 | 不存在 | 不能构造完整资格结论 |
| Task128 容器残留 | 0 | 最终只读核验未发现 Task128 容器 |

## 正式运行中确认的故障

Task128 使用的旧解析器把所有 `==== 标题 ==== ` 行都当作候选摘要，再要求候选数恰好为一条。pytest 的 session banner、short-summary 标题和最终统计行可能共用等号边框格式；本次 adapter 收到的结果为 `pytest_returncode=1`，解析器报告 `expected exactly one pytest summary line, found 5`。adapter 状态为 `PYTEST_EXECUTION_INVALID`，`reward_written=false`。我们只读取了该结构化结果与原始输出的字节数/SHA，没有查看原始输出正文，因此不声称本次五条候选分别对应哪些具体行。

这属于 Task128 验证器适配层故障，不是有效的负向 Verifier 结果。我们没有把 pytest 输出原文带入仓库；私有日志仅记录在受控服务器并以 SHA256 索引。由于未取得可接受的唯一最终摘要，本报告不声称四项断言全部完成或给出任何 reward。

## 预检与运行身份

- 执行代码提交：`d8c4ecebfa5d1237bae2f23b432114490dbe4396`
- 固定镜像：`sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`
- 冻结任务源 SHA256：`354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245`
- 冻结 `tests/test.sh` SHA256：`52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298`
- 冻结 `tests/test_final_state.py` SHA256：`4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15`
- 离线 pytest：Python 3.12.15 / pytest 8.4.1；依赖树 SHA256：`31039265d53924a765ff2fd865f1690ae7b5093ec37390ef798db3ecb1249972`
- Task128 Docker 装配探针：exit 0，容器已移除，Docker 根盘增长 4096 bytes；无 GPU、模型、任务快照、参考动作或 Verifier 执行。
- Docker 根盘预检后可用空间：`50,984,300,544` bytes；`/mnt/data/ywj` 可用 `709,972,316,160` bytes。

各原始服务器证据的大小与摘要见 `TASK128_PRIVATE_EVIDENCE_SHA256.txt`。正式 Claim、RUN_STARTED 和 FAILURE 的 SHA 另见 `TASK128_ONE_SHOT_RESULT.json`。

## 后续解析器 CPU 修复

正式运行停止后，只修复了摘要行筛选：仅将完整匹配 `N passed/failed[, warnings] in Ns` 语法的等号框内容作为 pytest 结果候选；仍要求唯一结果、精确测试数、预期结果类型及对应退出码。新增 session banner、summary 标题、完整四项失败行与最终统计行的合成回归，并保留多条实际结果行拒绝行为。

服务器固定 Python 3.12.14 的后续 CPU 回归：Task126 `22/22`、Task127 `22/22`、Task128 `29/29`，共 `73/73 PASS`。修复未在 Docker 或正式阶段重新运行，未创建第二个 Claim，也没有复用原运行目录。

因此，这项 CPU 修复仅为未来独立任务提供依据；它不恢复 Task128，也不授予新的环境资格运行。
