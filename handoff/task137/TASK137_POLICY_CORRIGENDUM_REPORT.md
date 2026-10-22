# Task137：index135 语义策略身份勘误

## 状态

本报告记录静态身份勘误及工程接入设计；不代表正式环境资格运行已经启动或通过。正式 Claim 必须等固定服务器回归、Docker 装配探针和合成四阶段 E2E 全部通过后才可创建。

## 勘误结论

Task135 V1 的策略与证据中，同一逻辑任务输出路径被误录为错误 SHA256。对冻结源码树独立解析后，Verifier 在第 35、146 行的读取、初态测试在第 86 行的检查，以及 Reference 对该目标的创建记录，均绑定到同一个规范化路径摘要：

| 项目 | SHA256 |
|---|---|
| Task135 V1 错误绑定 | `0947f786662da21f668b5b33b31dd26fa4fee3caef27557f026fe99dd2a631bb` |
| 独立源码复核所得 | `0947f786662da21f668b5553b31dd26fa4fee3caef27557f026fe99dd2a631bb` |

路径规范化在受控服务器使用冻结容器工作目录 `/home/user`：绝对路径保持绝对；相对路径以该工作目录解析；应用 POSIX `normpath`；以 UTF-8 编码后计算 SHA256。源码文件身份为：Verifier `3d52ff12…537424`、初态测试 `8dc6b1d9…a6cc70`、Reference `7caf15f4…b28f56`，任务源树 `4db9fb21…79fb7a`。

独立复核工具不导入 Task134/135/136 的路径分析器。其完整输出只保留路径哈希、行号、用例身份和计数，不包含原始任务路径或源码正文。它重新核对了五个 Verifier 用例、五个初态用例及其静态访问；未发现其他未解析 Python 文件访问。修正前 V1 策略中的错误摘要出现 10 次，Evidence 中出现 5 次。

## V2 变更范围

`TASK137_INDEX135_SEMANTIC_POLICY_V2.json` 和 `TASK137_STATIC_COVERAGE_EVIDENCE_V2.json` 只做以下身份变更：将语义载荷中的上述错误摘要替换为源码复核值，升级 schema，并添加指向 V1、独立复核报告和复核代码的勘误元数据。将替换反向应用并恢复 V1 schema 后，原 V1 对象与结果逐字段相同。

下列内容保持不变：五个 Verifier testcase 身份、五个初态 testcase 身份、断言源码与行号、Pristine 语义、允许异常集合、目录条件分支、进程检查、Reference 脚本 SHA 和测试内容。`FileNotFoundError` 仍不被允许作为合法负例。修正后的摘要在 V2 Policy 语义载荷中出现 10 次、Evidence 中出现 5 次；旧摘要仅保留在两份勘误元数据中用于追溯。

V1 文件仍以原路径副本和原 SHA 绑定，不覆盖、不改写。生产 runner 将验证 V1→V2 的精确变更、勘误来源与 SHA，并在实际源树和容器挂载上再次计算路径及断言身份。

## 证据边界

独立复核确认了本次勘误涉及的 Reference 任务输出清单及目标目录清单；但独立 shell 解析器未重新分类 Task135 V1 记录的两个辅助异步进程输出重定向。它们不属于三个任务结果文件，且不含待修正的路径摘要。Task137 保留其冻结 Reference SHA 和 V1 证据，不声称这些辅助重定向已由新解析器独立重建。正式 Reference 运行仍受冻结脚本 SHA、隔离容器、超时、挂载边界和 Verifier 进程状态测试约束。

如果后续复核发现第二个路径身份不一致、路径动态化或测试/Reference 行为变化，应在 Claim 前停止；不得通过放宽路径门禁处理。

## 当前执行边界

- 目标：`task_000000_77c55706`，冻结 index135 PRIMARY。
- Task136：`PRECLAIM_BLOCKED` 保持原状，未消费正式 Claim。
- Task137：使用独立代码、状态目录、策略 V2、Claim 和结果命名空间。
- 本地 Python 3.14.6 已通过 Task137 50 项 CPU 合同测试。新增覆盖 Task135 已审阅的 5 项旧分析器告警精确对账、额外告警拒绝、路径型告警拒绝、聚合计数一致性，以及只有在 Reference 11 项旧 shell-parser 警告精确匹配并通过独立源审计时，才将有效覆盖标记为完成。原分析器状态会原样保留为 `STATIC_COVERAGE_UNRESOLVED`，不会被覆盖。服务器首次全套回归在 Task134 导入时暴露了测试启动环境遗漏 Task134/Task136 runtime 搜索路径；已补充路径和门禁测试，该次失败发生在构建前、无 Claim。后续固定服务器回归与真实 Docker 门禁待新提交验证。
- 尚未创建 Task137 正式 Claim，未启动冻结 Verifier、Reference、GPU、模型或评估。
