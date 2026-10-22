# Task140｜index135 PRIMARY 环境资格结案

## 结论

**`TASK140_PRIMARY_ENV_QUALIFIED`。** index135（`task_000000_77c55706`）在唯一一次 Task140 正式 Claim 中完成 Pristine、Reference-positive 和两个 Reset 阶段。Claim 已关闭；本任务未运行模型、GPU、训练或模型能力评估。

Task132–139 历史状态未修改。Task138 仍为 `FAILED / ONE_SHOT_CONSUMED`；Task139 历史回放只作为 Task140 的 Claim 前工程证据，没有追认 Task138。

## 冻结身份与资源

| 项目 | 结果 |
|---|---|
| Task140 执行代码 commit | `f618935eab3691d36af058fbcff740af92dd893e` |
| 冻结任务 | index135 / `task_000000_77c55706` / PRIMARY candidate |
| Task source-tree SHA256 | `4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a` |
| 复用镜像 | `sha256:a16268c822dc52d33d3a2cab71b7b703f8276264c7bdeec5eebfa27695fc9645` |
| 固定服务器 Python | 3.12.14 |
| 运行时身份 | 38 个绑定文件；identity SHA256 `bde1a5fa7c8271a18103649474eb8f8e45e50b14ed3373acd7c95f644067d34f` |
| Claim | `CONSUMED_AND_CLOSED`；唯一一次，无 retry |
| Docker 根盘余量 | 资格执行后 `50,928,160,768` bytes（约 47.43 GiB），高于 44-GiB 警戒线 |
| Task140 容器 | 执行结束后 0 个残留容器 |

没有 build、pull 或清理共享 Docker 资产；使用的是 Task138 已身份核验的镜像。

## Claim 前工程门禁

最终执行代码的 15 个固定服务器回归套件全部返回 0，包括 Task126–140 对应套件。回归日志 SHA256：`75f3dd222c0c8e745d270d0ad50ad9d50a9c636d83062f7f02f7e0eee9b1e459`。

真实 Docker 装配探针、生产 Pristine 源码探针和 Reference 源码探针均通过。Pristine 未挂载 Reference；Reference 只在其专属探针/阶段以只读方式挂载。探针没有运行冻结 pytest 或参考操作。

Task138 的 32 项不可变证据经 Task139 生产回放代码只读复核，Task140 回放结果为 `TASK140_HISTORICAL_PRISTINE_REPLAY_PASS`。该回放没有写入 Task138 的 reward、summary 或成功事件。回放 SHA256：`7bb1a7971a2916e0d582c85006baeb0c6551c306178406907739398c1311432c`。

同一代码提交下的真实 Docker 合成四阶段 E2E 通过，阶段顺序为 Pristine → Reference → Reset-01 → Reset-02；事件数 9，E2E receipt SHA256：`75fe5f2593e370253914a213ccf0ab5194f811b0f1b19d6159473ae0d4b1431a`。

## 正式资格结果

| 阶段 | 结果 |
|---|---|
| Pristine | `VALID_NEGATIVE`，reward `0` |
| Reference-positive | `VALID_POSITIVE`，reward `1` |
| Reference 操作前状态 | 与 Pristine 一致 |
| Reset-01 | 与 Pristine 一致 |
| Reset-02 | 与 Pristine 一致 |
| 事件链 | 11 个事件，SHA 链 `PASS` |
| 最终 Summary | 写入后回读复验通过 |
| 最终 Claim | `CLOSED_QUALIFIED`，`retry_allowed=false` |

最终 Task140 结果 SHA256：`59726de33e6f95bcc459b5f4850faf75c3996261a3f35a8ff87c0a2ceaf5ad17`；Summary SHA256：`4d1ba7cc34ce30c436c500b650273eecd7e5df4f59a09ed0caa267e18631d4ea`；事件文件 SHA256：`65b9ea96ae1b693688708e6b609dc1499514c6dc98400b3b15d94e8ccea2c6a4`。最终事件链 SHA256：`07378967e7a931f7cbf01de6e9f1063e08e2bbba103848fdb708ed1a46799528`。

原始 Verifier 输出、参考解和任务私有内容继续只保存在受控服务器；本报告仅记录阶段判定、身份和哈希。

## 工程问题与自主修复

第一次服务器 preflight 使用提交 `602ba3c`，在启动 Docker 前被固定服务器回归挡住：新增的 Task140 测试需要导入 Task139 replay 模块，但回归 `PYTHONPATH` 没有包含 Task139/140 runtime 目录。Task137–139 的既有套件通过，Task140 套件未能导入。

修复：将 Task139 与 Task140 runtime 目录纳入固定回归路径，增加显式路径合同测试，提交 `f618935`。此后在该精确提交上 15/15 服务器套件通过，并重新完成 preflight、只读回放、Docker 探针和合成四阶段 E2E。早期工程阻断没有创建正式 Claim，也没有修改任何历史运行。

## 科研边界

Task140 证明的是：这个经静态语义审计并多轮工程适配的 PRIMARY 候选环境可重建、可判分且可重置。index135 已被研究者检查并适配，不是研究者盲测任务；本次资格运行不是模型评估分数，也没有验证模型泛化。

按 Task122 冻结顺序，下一候选转向 index133。该候选曾有研究者 truth 暴露记录，必须如实标记；不能称为研究者盲测。模型是否曾基于其答案训练/调参，须在后续数据泄漏合同中单独核查。
