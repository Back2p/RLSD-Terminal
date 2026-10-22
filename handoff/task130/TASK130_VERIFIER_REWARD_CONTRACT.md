# Task130 Verifier 判分合同

合同标识：`TASK130_VERIFIER_ADAPTER_RESULT_V1`

此版本修正 Task129 对负例过度要求异常类型必须为 `AssertionError` 的限制。测试源码、环境、参考解和评分断言均保持冻结不变。

## 产生 reward 的必要条件

每次评分必须同时满足：

1. 运行被冻结的四项测试，JUnit XML 中恰好有 4 个唯一用例，身份集合与冻结集合一致。
2. pytest 完整终止；JUnit suite 计数与 testcase 节点计数一致，控制台恰有一个完整摘要，退出码、控制台和 XML 的通过/失败/错误/跳过计数相互一致。
3. 不存在收集、导入、fixture/setup、执行错误、超时、skip/xfail、缺失/损坏报告或测试数量不符。
4. 冻结测试文件 SHA256 与 Task122/123 输入身份一致。

满足以上条件后：

| 阶段 | 合法结果 | reward |
|---|---|---:|
| Reference | 四项全通过且 pytest 退出码为 0 | 1 |
| Pristine | 四项均为已接受的任务验收失败且 pytest 退出码为 1 | 0 |
| 其他情况 | 结果不完整、环境/执行错误、身份不匹配或输出矛盾 | 不写 reward（INVALID） |

## Pristine 负例策略

Pristine 负例可由 `AssertionError` 构成，也可包含本次只读审计确认的两项特定输出文件缺失。FileNotFoundError 只有在以下条件全部成立时才算正常任务失败：

- 当前阶段为 Pristine；
- JUnit 将其记为测试主体的 failure，而不是执行 error；
- testcase 身份 SHA256 与冻结测试中的指定用例一致；
- 异常目标路径 SHA256 与该用例唯一批准的输出路径一致。

不以异常名称单独判定。其余 FileNotFoundError（包括输入、依赖、夹具或其他路径）均不在白名单中，结果为 INVALID。Reference 阶段没有任何失败例白名单，失败不得写 reward。

原始异常路径和私有测试名不写入 GitHub 证据。运行时只保存必要的异常类型、case/path 哈希和报告哈希。

## 版本和历史边界

该合同只属于 Task130 新执行。Task129 仍为 `FAILED / ONE_SHOT_CONSUMED`；其历史结果不追认、不补写，也不与 Task130 的阶段结果拼接。正式资格执行前，需先通过固定服务器 Python 回归、真实 Docker 合成端到端场景和装配预检；任何门槛失败均不创建正式 Claim。
