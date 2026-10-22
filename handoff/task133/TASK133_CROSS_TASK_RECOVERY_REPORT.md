# Task133 跨任务环境恢复报告

## 最终状态

**整体：`FAILED / ONE_SHOT_CONSUMED`。** index149 Canary 的唯一正式 Claim 已消费，且在 Pristine 阶段失败；index135 未启动。Task132 及 Task125–131 的历史状态没有修改。

本任务没有证明环境恢复流程可迁移到第二个任务，也没有产生新的可用于模型比较的 PRIMARY 环境。不得把本结果写成 Verifier reward=0：Task149 的 Pristine 结果是 `INVALID`，没有 reward 文件或有效阶段回执。

## 执行前工程门禁

在正式运行代码提交 `911ed661912536d0ad6008613961d4a73c3c484c` 下，index149 的服务器预检、真实只读 Docker 装配探针及合成四阶段 E2E 均通过：

- 固定 Python 3.12.14 回归：Task126–132 七个套件均通过。
- Docker 装配探针：通过；使用既有镜像 `sha256:9c71a719931ac1ca04b1d4d4f3080566e01b2ee16ea675b0af05df7da6bcee53`，该版本预检复用同配方镜像，没有 build/pull。
- 合成四阶段 E2E：通过，Pristine=0、Reference=1、两个 Reset 一致，Summary 回读及事件链通过。它只证明合成工程链路，不是实际任务资格结果。
- 两项合成兼容 wheel 的来源和哈希经过固定清单校验：[exceptiongroup 1.3.1](https://pypi.org/project/exceptiongroup/1.3.1/)；[typing-extensions 4.15.0](https://pypi.org/project/typing-extensions/4.15.0/)。

这些门禁的收据均绑定运行代码提交 `911ed66`。不得将它们描述为之后补丁提交的 E2E 证明。

## index149 正式运行结果

Claim `task133-149-20261022T094937Z-b13838aba4ff` 和 `RUN_STARTED` 均已创建。真实 Docker 容器运行了初态检查和冻结 Verifier；随后 Verifier adapter 因 Pristine 判分为 `INVALID_EXIT_OR_MIXED_RESULT` 返回 2，正式状态机在阶段身份/退出状态门禁处停止。

| 证据 | 实际结果 |
|---|---:|
| 初态检查 | 3/3 通过，returncode=0 |
| 冻结 Verifier 用例 | 14/14 唯一用例执行，JUnit 与控制台计数相符 |
| pytest | 4 passed、10 failed、0 errors、0 skipped、3 warnings；returncode=1 |
| 失败类型 | 2 AssertionError、8 FileNotFoundError |
| 预先登记的精确缺失路径对 | 8 个 FileNotFoundError 中 6 个精确命中；2 个用例 ID 未登记 |
| adapter / phase | `INVALID_EXIT_OR_MIXED_RESULT` / returncode=2 |
| 合法 reward | 未产生；reward 文件不存在 |
| Reference / Reset | 未启动 |

因此，当前不能判定那两个未登记的缺失路径是任务输出还是环境前置输入，也不能把它们事后加进 allowlist。即便通用合同允许部分用例通过，只要这两项仍未在运行前得到语义审计，本次数据仍必须保持 `INVALID`。Task133 不能把本次结果追认为有效 Pristine 负例。

Claim 最终回执为 `FAILED / ONE_SHOT_CONSUMED`；事件链 3 项完整且哈希验证通过；无 Summary、无 Reference/Reset 事件、无 Task133 容器残留。Docker 根盘最后只读快照可用空间约 50.95 GB（约 47.45 GiB），仍高于 44 GiB 预警线。详见证据索引。

## 事后工程发现与修复边界

对已封存结果的只读分析发现通用判分器与配置文字不一致：配置声明“所有冻结用例正常完成时，AssertionError 可构成任务负例”，但实现要求 14 项全部失败、不能有通过项。这个要求过严，会拒绝“部分独立断言通过、其余已审计断言正常失败”的完整负向结果。

在独立提交 `85149bbc74aca57b508ec653ae09dd26f335f3b9` 中，仅修复通用条件：完整测试集中至少有一个失败，所有失败均须满足冻结的任务负例规则，且用例数、退出码、错误/跳过和控制台/JUnit 计数一致；没有扩展 index149 的缺失路径白名单。服务器固定 Python 下 Task126–133 共 210 项回归通过，其中 Task133 为 26/26。

该提交未用于已消费的正式运行。因正式 run root 已存在，正式 `prepare` 对后续复用返回 `PRECLAIM_BLOCKED`；未绕开该保护，也未为补丁提交伪造同提交 Docker E2E 回执。因此该补丁当前只有 CPU 回归证据，**没有新代码身份下的真实 Docker 装配探针和四阶段合成 E2E 证据**，不可标记为完整工程通过。

## index135 与研究准入

index135 `task_000000_77c55706` 没有创建 preflight、Claim、run root 或 `RUN_STARTED`，状态为 `BLOCKED_BY_CANARY_FAILURE / NOT_RUN`。不满足用户设定的“先验证跨任务 Canary，再进入 PRIMARY”门槛。

| 问题 | 结论 |
|---|---|
| 流程是否迁移到第二个任务？ | 未证明。Canary 未获得有效环境资格。 |
| 是否得到新的可执行 PRIMARY 环境？ | 否，0 个。 |
| 剩余任务批量恢复的主要阻断 | 通用负例判分边界需与逐用例静态语义对齐；index149 两个未登记的缺失路径尚无事前语义结论；补丁提交尚无同代码身份 Docker E2E。 |
| 是否具备固定模型对比的最低环境条件？ | 否。Task122 独立池仍为 `INDEPENDENT_POOL_NOT_READY`；本轮没有新增合格 PRIMARY。 |

本轮没有启动 GPU、模型、训练或模型能力评估，也没有将 Task132 的工程 Canary 分数回填进模型比较池。
