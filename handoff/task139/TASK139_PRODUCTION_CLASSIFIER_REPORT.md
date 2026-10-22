# Task139｜生产判分器修复与历史证据回放报告

## 最终裁决

**`TASK139_PRODUCTION_CLASSIFIER_ENGINEERING_PASS`。** Task138 不可变的真实 Pristine 证据经逐文件 SHA256 核验后，由修复后的生产判分函数完整消费，Task139 回放结果为 `VALID_NEGATIVE / reward=0`。该标签仅属于 Task139 工程回放，不能追认 Task138。

Task138 仍为 `FAILED / ONE_SHOT_CONSUMED`；其原始 Claim、失败回执、事件、reward 和 Summary 均未修改，未补写 reward 或完成事件。Task139 没有创建正式 Claim、`RUN_STARTED` 或正式资格结果。

## 修复内容

Task137 V2 Policy 用对象表达固定与条件期望，而旧 `_expected_pristine()` 只接受字符串。Task139 在 `handoff/task137/runtime/task137_contract.py` 中增加统一、严格的期望结构校验，并让配置校验、合成配置校验和生产判分共用同一逻辑：

- 固定对象支持 `TASK_NEGATIVE` 和 `PASS`，要求非空 `basis`。
- 条件对象只接受冻结登记的 `ABSENT`、`PRESENT_WITHOUT_REFERENCE_ARTIFACTS` 两个分支，分支必须完整且无重复。
- 未知字段、模式、目录状态、缺失字段和冲突结构均拒绝；历史字符串形式只为兼容保留。
- 没有修改 Task137 V2 Policy/Evidence、冻结测试、Verifier、Reference、测试身份、断言位置或允许异常。没有扩大异常白名单，`FileNotFoundError` 仍不能被当作合法任务负例。

Task139 的合成测试直接读取完整冻结 V2 Policy，并使用与生产相同的 `classify_result()`；不再以字符串夹具掩盖生产对象结构。

## Task138 历史证据回放

回放器在解析前核验 Task138 证据索引中的 **32 项文件哈希**，并在结束后再次确认原始哈希未变化。回放实际调用 `task137_contract.classify_result()`，并交叉检查 JUnit、pytest 控制台、call-report、返回码、初态结果、路径状态、用例身份及 V2 Policy 绑定。

| 检查 | 只读回放结果 |
|---|---|
| 冻结用例身份 | 5/5，唯一且完整 |
| JUnit / 控制台 | 5 项；4 failed、1 passed、0 errors、0 skipped |
| pytest 返回码 | 1，与测试结果一致 |
| 固定输出缺失负例 | 3 项均匹配冻结断言身份、位置及策略 |
| 固定 PASS 用例 | 通过 |
| 条件目录分支 | 实际为 `ABSENT`，选择冻结的 `TASK_NEGATIVE` 分支 |
| 初态测试 | 5/5 通过，返回码 0 |
| 生产分类 | `VALID_NEGATIVE / reward=0`，仅为 Task139 回放解释 |

回放结果文件：`TASK139_TASK138_READONLY_REPLAY.json`，SHA256 为 `80559e613edc8aa5b76f5cdc8298020e2033a30c19a81ca1e27e84bcad03ba4f`。该报告不包含原始任务输出、pytest 原文、Verifier 真值或 Reference 内容。

## 工程验证

最终执行代码身份为 `9ee35ea37303f3f0364b4b974e1a0afa1eda9b31`，固定服务器 Python 为 3.12.14。

- 固定服务器回归：14 个套件、379 项测试，全部通过；日志 SHA256：`2773edbc6f85a1d2edb62785ea77e5ef69c535c55a7f45d8c2812edba40fe961`。
- Task139 本地合同测试 8/8、Task137 回归 57/57、Task138 回归 11/11 通过；语法检查及 `git diff --check` 通过。
- 真实 Docker 生产挂载探针通过：Pristine 不含 Reference 挂载；Reference 阶段只读挂载；两个探针均未运行冻结 pytest 或 Reference。
- 同代码身份的真实 Docker 合成四阶段 E2E 通过：Pristine、Reference、Reset-01、Reset-02 均通过宿主生产状态机；事件链、Summary 写入和回读复验通过。
- 复用 Task138 已有镜像；没有 build、pull、模型、GPU、冻结 Verifier 或冻结 Reference 执行。测试结束后 Task139 容器数为 0。Docker 根盘剩余空间由 47.44 GiB 变为 47.44 GiB，始终高于 40 GiB 下限。

远程最终 preflight 回执 SHA256：`0700c1dd4d0745b4b03a5ad144201873b86c0eb22587fd6e6b8f3fe8ca516ea3`；合成四阶段 E2E 回执 SHA256：`66f3711fca3d521cafa79562ec85fadc7c414f7196f530cac275ef6ad8546e5c`。摘要见 `TASK139_DOCKER_E2E_RESULT.json`。

## 故障复盘与证据边界

两次早期只读回放尝试被保留为 Task139 工程阻断：一次 staging 路径定位错误；另一次把 adapter 进程返回码误当成 pytest 返回码。Adapter 的合同返回码反映“判分有效性”，pytest 的返回码反映“测试是否通过”，两者不能等同。修正后，最终回放使用冻结输入与正式分类器通过。两次早期阻断均未修改 Task138，也未运行 Verifier 或 Reference。

本次证明的是：修复后的生产分类器能够正确读取 Task137 V2 对象结构，并能将 Task138 的历史 Pristine 证据一致地分类。它**不**证明 Task138 已正式取得 reward=0，不证明 Reference-positive 或 Reset，不证明 index135 环境合格，也不批准新的正式 Claim。下一步需 Supervisor 单独决定是否重新启动独立正式资格运行。
