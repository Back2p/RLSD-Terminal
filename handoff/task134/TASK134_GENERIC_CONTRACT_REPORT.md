# Task134 跨任务环境恢复结案报告

日期：2026-10-22（UTC）

执行代码：`116ff5a8b21701fce069ada628937ed434736b45`

服务器根目录：`/mnt/data/ywj/task134_cross_task_env_recovery_20261022`

## 总结

Task134 的共享环境合同在 index150 上通过真实 Docker 装配、合成四阶段 E2E 和一次正式资格运行；index150 `task_000000_6c29145d` 结论为 `TASK134_CANARY_ENV_QUALIFIED`。index135 `task_000000_77c55706` 的静态负例语义覆盖不完整，在 Claim 前返回 `PRECLAIM_BLOCKED`。没有创建 index135 Claim 或运行目录，也没有运行该任务的冻结测试或参考操作。

因此，本轮证明环境恢复流程可以迁移到另一个任务，并取得一个合格的 ALTERNATE 工程 Canary；尚未取得可用于未来模型比较的 PRIMARY 环境。没有运行模型、GPU、训练、能力评估或产生模型分数。

## 实际完成情况

### 工程门禁

- 冻结执行提交、干净工作树和运行时身份：`116ff5a8b21701fce069ada628937ed434736b45`。
- 服务器固定 Python：3.12.14。
- Task126–Task134 共 9 个回归套件、253 项测试全部通过；日志 SHA256：`cf6126f30584189e7a94b7c1dadbf8f611dfe1e9c3f46b85a14566dc3ff48c6d`。
- index150 的真实 Docker 装配探针通过。Ubuntu 22.04 / amd64 镜像 ID：`sha256:403e72754be60c7b5cea650e665169a742ce39ae8cc441623cd8000c342ea71f`。
- 与正式 runner 共用状态机的真实 Docker 合成四阶段 E2E 通过：合成 Pristine、合成 Reference、Reset-01、Reset-02；阶段顺序、校验、事件链及 summary 均通过。E2E 不执行冻结任务测试或参考解，不生成正式 Claim 或任务 reward。
- 容器使用 UID/GID 0，但能力集合严格限制为 `DAC_OVERRIDE`：`CapEff=0x2`、`CapPrm=0x2`、`CapInh=0x0`、`CapBnd=0x2`；`--cap-drop=ALL`、`--cap-add=DAC_OVERRIDE`、`no-new-privileges`、`network=none`，未使用 privileged、GPU 或 Docker socket。冻结任务输入和参考脚本只读挂载；只有本任务自己的 evidence/logs 挂载可写。

### 工程权限问题的根因与修复

早期工程尝试以宿主映射的非 root UID 运行，并附加 `DAC_OVERRIDE`。服务器真实探针显示该非 root 进程没有获得预期有效能力；合成 Reference 随后无法在镜像中 root-owned 的 `/home/user` 写入合成输出。这个问题发生在权限/容器身份层，不是 Verifier 或冻结任务失败；当时尚未创建正式 Claim。

最终方案没有改成全权限容器：改为临时容器内 UID 0，同时 `--cap-drop=ALL` 后只添加 `DAC_OVERRIDE`，并以实际 `/proc/self/status` 能力掩码作为运行时门禁。任务输入只读、网络关闭、容器 `--rm`，宿主仅暴露本任务自己的 evidence/logs 可写目录。真实装配探针与合成 Reference E2E 均验证这条路径后，才进入正式 Canary。回归还增加了 UID/GID 不能用布尔值冒充整数 0、能力掩码不能漂移的负向测试。

### index150 正式环境资格

唯一 Claim 已消费并关闭，禁止重试。源树 SHA256：`b9daece47100bf052e59adc011ca6d8acbb382280a5afa87246a28ddc8c701e4`；Verifier SHA256：`972c0dff55d1558fd73b01d1893c7e1a1d4f6230b6237a6a745814ffacafacf0`；Reference SHA256：`1bb2749cb1d1cc94af4cc1f780619851bbd1ec82f84e760f0262a693e2fa7a93`。

- Pristine 初态检查：4/4 通过；冻结 Verifier 的 3 个用例完整执行，得到 `VALID_NEGATIVE / reward=0`。
- Reference-positive：从新容器执行冻结 Reference，3/3 用例通过，得到 `VALID_POSITIVE / reward=1`。
- Reference 操作前快照、Pristine 和两个独立 Reset 的规范化 SHA256 均为 `67bf40a70c8748b5005cc1c33f9da89e75cea7332be9973e423b9b216fe542df`。
- 四阶段事件链 11 个事件，链校验通过；Summary 写入后回读并独立校验通过。
- Claim SHA256：`e3db8fa20e2a4f910dd824a8dbaa57c6c2173f40a31b39912d0bedf15a72bb89`；最终 Summary SHA256：`d47369bdb6d78b57285c37a5890e1dae08062a7aa502bd2768501fdc7b6b7d11`。

### index135 主候选

正式预检在静态配置阶段停止：`index-135 missing-output failure semantics are incomplete`。现有 Task133 语义映射只覆盖 5 个直接读取参考输出用例中的 3 个；剩余读取没有足够的预注册、逐用例路径语义绑定。该缺口不能通过扩大异常白名单或依据本次运行结果补规则来解决。

结果为 `PRECLAIM_BLOCKED`：index135 Claim 不存在，run root 不存在；未构建 index135 镜像，未运行其容器、Verifier 或 Reference。Docker 根盘空间在检查时仍高于 44 GiB 警戒线；未清理任何共享镜像、容器或缓存。Task134 自有容器执行后均退出，没有残留。

## 研究池状态及下一步

| 候选 | Task134 状态 | 后续使用边界 |
|---|---|---|
| index150 `6c29145d` | `ENGINEERING_CANARY` / 环境资格通过 | 不纳入模型比较；其任务源/Reference 用于资格验证 |
| index135 `77c55706` | `PRIMARY` / `ENV_NOT_QUALIFIED` / Claim 未创建 | 必须先对冻结源码完成独立、静态、逐用例的负例语义裁决，并由 Supervisor 审核；不得沿用不完整映射启动 |
| index149 `d1b8653e` | Task133 历史失败状态 | 保持不可变，不重试 |

当前没有合格 PRIMARY 环境，尚不具备启动冻结模型比较的最低环境条件。index150 的成功只证明流程可迁移至另一任务，不代表其余任务已合格或模型具有泛化能力。

本轮停止于 index135 的 Claim 前门禁；不自动扩建其他任务，不进行训练、推理、评估或任何历史 Claim 恢复。

## 证据导航

- 机器结果：`TASK134_ENGINEERING_E2E_RESULT.json`、`TASK134_CANARY_150_RESULT.json`、`TASK134_PRIMARY_135_RESULT.json`。
- 服务器正式运行：`/mnt/data/ywj/task134_cross_task_env_recovery_20261022/tasks/index150-6c29145d/`。
- index150 Preflight 与合成 E2E：`/mnt/data/ywj/task134_cross_task_env_recovery_20261022/preflight/index150/20261022T131917Z-116ff5a8b2-dc3ba32c/`。
- 原始任务测试输出、Reference 原文和完整阶段文件留在受控服务器；本分支只记录必要哈希及汇总字段。
