# Task144｜PRIMARY 静态合同准备

## 结论

`STATIC_ANALYSIS_PASS_WITH_PRECLAIM_BLOCKERS`。按 Task122 冻结顺序完成 index137、138、139 的逐用例静态策略和证据绑定；没有执行冻结 Verifier、Reference、容器、模型或 GPU。三项均未获得环境资格，也没有创建 Claim。

## 输入身份与审计范围

- Task122 manifest SHA256：`8f383867b3ed9d9e567ab74eda3b7ca36dcd17c59f3cec73dcfbef919e5770a4`
- 候选源：`obiwan96/endless-terminals`，固定 revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- 每棵源树均按既有 Task133 文件树算法重算；三个 SHA 与冻结 Task122 清单一致。
- 策略与证据只发布 testcase、函数、路径和断言的 SHA 身份及结构摘要；不发布 prompt、解答、真值文件内容或私有原文路径。

## 按冻结顺序的静态结论

| index / task | Verifier 函数 / 展开用例 | 初态用例 | 静态判分要点 | 状态 |
|---|---:|---:|---|---|
| 137 / `task_000000_bd9b4fcf` | 5 / 5 | 4 | 允许的负例只绑定到冻结输出的精确断言或读取位置；输入与目录完整性检查属于环境前置条件。冻结 Reference 对同一输出存在两次 append，而冻结 Verifier 要求单一结果，构成确定的源码级冲突。 | `STATIC_PRECLAIM_BLOCKED` |
| 138 / `task_000000_164fd07b` | 9 / 11 | 5 | 显式展开两个参数化测试；7 个失败分支绑定至断言源码片段，4 个缺失目标输出读取绑定到 Reference 输出身份。已有输入缺失、输入状态异常不得算任务负例。 | `STATIC_SEMANTICS_QUALIFIED`; preclaim blocked |
| 139 / `task_000000_8113449f` | 4 / 4 | 2 | 缺失目标文件只在精确输出路径和源码读取点可成为负例；目录枚举用例是条件分支，若出现未声明 CSV 则为环境无效。初态要求有效运行身份对目录有写权限。 | `STATIC_SEMANTICS_QUALIFIED`; preclaim blocked |

断言摘要采用冻结源码片段的 UTF-8 SHA256，而不是 Python 版本相关的 `ast.dump()` 序列化；因此同一断言身份可在本机 Python 3.12.13 和 3.14.6 下复核。参数化 Verifier 和初态测试都按实际展开用例数记录，而不把函数数误当测试数。

所有允许的 `FileNotFoundError` 都绑定到声明的任务输出、具体测试/源码行和引用身份。其他路径缺失均不能产生 reward=0。index139 的运行身份还必须满足冻结 Dockerfile 的用户及目录写权限；当前没有构建或启动镜像，数值 UID 和实际 capability 均未验证。

## 阻断与边界

- 本机 CPU 合同回归：Task144 10/10、Task145 13/13、Task121 12/12、Task122 14/14；合计 49/49。Python 3.12.13 与 3.14.6 均通过。复跑时提供了 Task144 固定 revision 的只读源码快照，因此源码树重算测试也实际运行并通过（无跳过）；机器结果见 `TASK144_STATIC_TEST_RESULTS.json`。

- index137 不应通过修改策略、扩大异常白名单或改写冻结 Reference 来解除冲突；需由 Supervisor 决定该候选后续是否停止恢复。
- index138、139 的静态语义已覆盖，但本轮没有目标服务器固定 Python 3.12.14、历史 SIF 或完整初态快照的现场核验；也未获本轮 Docker 构建/运行授权。因此两者仍是 preclaim blocked，不是可运行环境。
- 相关回归在本机 Python 3.12.13 与 3.14.6 均通过；服务器固定 Python 3.12.14 明确为 `NOT_VERIFIED`。
- Task122 的研究者盲测边界不变：此前有任务源码/参考解或 prompt 暴露记录，不能称为研究者盲测。静态准备不意味着模型已训练这些任务，也不构成模型评估。
- 历史 Task140/142 合格结果及 Task141 失败状态未修改。本轮正式 Claim 数为 0；夜间已消费的 3/3 不变。

## 运行身份

- 执行代码提交：`56a75c04ff4e4b931b8d063eb4f405f32be328ba`。
- 每任务 policy/evidence SHA 见 `TASK144_PRIMARY_READINESS.json`。
- 原始源码树只在本机临时受控目录进行只读身份与 AST 检查，未复制进交付目录。
