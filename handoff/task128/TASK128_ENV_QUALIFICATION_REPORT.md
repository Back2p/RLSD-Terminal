# Task128 环境资格结果

## 当前阶段

当前交付包含 curl 根因分析、离线 Verifier 执行合同、独立 runner、CPU 合同回归和正式运行前 Docker 装配探针。正式 Pristine/Reference/Reset 是否启动，须由服务器固定 Python 回归及真实 Docker 探针结果决定。

## 阶段状态

| 阶段 | 状态 | 说明 |
|---|---|---|
| Task127 历史执行 | `FAILED / ONE_SHOT_CONSUMED` | 保持不变，不恢复、不拼接结果 |
| 原始任务/Verifier 身份 | 待 Task128 服务器预检再次核对 | 必须与冻结 SHA 一致 |
| Offline pytest 依赖装配 | 待真实 Docker 探针 | 探针不得运行冻结四条断言 |
| Pristine | `NOT_RUN` | 无有效 reward 前不得记 0 |
| Reference-positive | `NOT_RUN` | 需要新鲜实例及冻结参考动作 |
| Reset | `NOT_RUN` | 需要两份独立新鲜初态 |
| Task128 Claim / RUN_STARTED | 未创建 | 所有门槛通过前不创建 |

## 终止规则

若服务器 Python 固定依赖缺失、真实容器无法从隔离层导入 pytest 8.4.1、挂载/文件哈希不一致、Docker root 低于 44 GiB 警戒线，或 CPU 回归失败，状态为 `VERIFIER_RUNTIME_NOT_READY`，不创建正式 Claim。若创建 Claim 后任一阶段失败，状态为 `FAILED / ONE_SHOT_CONSUMED`，不重试。只有 Pristine=0、Reference=1、两个 Reset 一致且证据链完整，才可报告 `TASK128_SINGLE_ENV_QUALIFIED`。
