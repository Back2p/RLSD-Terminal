# RLSD-Terminal｜下一步实验决策

## 当前结论

目前有 **2/16 个 PRIMARY 环境合格**（Task140/index135、Task142/index136），但尚未进行任何独立模型评估。Task122 的完整 24 任务池仍为 `INDEPENDENT_POOL_NOT_READY`；本轮 Task145 建立的是 CPU 合同，不是生产 GPU evaluator。因此现在还不能启动可信的跨任务模型比较。

Task132/index134 与 Task134/index150 是已合格的工程 Canary；它们证明环境恢复链可运行，不计作新的 PRIMARY 模型比较结果。Task141/index133 保持 `FAILED / ONE_SHOT_CONSUMED`。

## Task144 静态准备结果

| 冻结顺序 | 当前判断 | 是否可用于正式模型比较 |
|---|---|---|
| index137 | 源码身份和用例策略已静态绑定，但冻结 Reference 对声明输出执行两次 append，而 verifier 的静态契约要求单一结果；`STATIC_PRECLAIM_BLOCKED` | 否；不能通过放宽判分规则消除冲突 |
| index138 | 9 个测试函数展开为 11 个 verifier 用例，初态 5 个；静态语义合同完成 | 否；尚无当前合格环境，且服务器固定 Python 3.12.14 回归未验证 |
| index139 | 4 个 verifier 用例、2 个初态用例；目录枚举保持条件判分；冻结 Dockerfile 要求可写身份 | 否；数值 UID、容器权限与环境资格未验证，服务器固定 Python 3.12.14 回归未验证 |

本轮未 build/run Docker、未执行冻结 Verifier/Reference、未创建 Claim。Task144 本机 Python 3.12.13/3.14.6 回归通过，不等于目标服务器 Python 3.12.14 验收。

## Task145 评估器就绪度

Task145 已按 Task122 冻结 manifest 生成每模型 96 个唯一、有序 key，并让合成记录经过实际 builder→validator，覆盖三模型 288 条记录、终态/非计分错误、配对四格和任务等权宏平均。任务失败与执行错误分开；未运行或未计分槽保留 `null`，缺槽拒绝，不会静默补成 0。

但 Task145 的 builder/validator **只接受 `SYNTHETIC`**。`OBSERVED` 需要真实、可追溯的每槽生成/环境/Verifier 回执链，目前没有这条 evaluator 集成。它也没有实现 Task122 所需的任务聚类 bootstrap 区间。三份模型目录、tokenizer 和 vLLM 运行时身份未在本轮 live rehash/load。

## 建议的下一步（按顺序）

1. **先在目标服务器完成静态合同和 CPU 合同复核。** 对 index138/139 使用固定 Python 3.12.14 重跑静态绑定及旧回归；对 index137 保留 Reference/Verifier 冲突，不消耗资格 Claim。结果只决定哪些候选能进入环境构建前置，不自动授权 Docker 或正式 Claim。
2. **工程接通真实 evaluator 的证据入口。** 让正式 runner 只在真实 receipt 齐全后产生 `OBSERVED` 记录，集成 Task145 的 builder→validator、固定模型/采样身份、failure 状态和持久化回读；实现并预注册任务聚类 bootstrap 的随机种子与重复次数。继续使用合成 CPU 测试，不加载模型。
3. **再冻结一批环境与一次正式配对协议。** 按 Task122 冻结顺序扩充合格 PRIMARY；建议阶段目标 6–8 个，但不得依据模型输出增删。明确缺失环境处理、模型顺序、每槽请求上限和统计方法后，另行申请 Docker、Claim 与 GPU/模型推理资源授权。

## 模型身份与研究边界

- **M0**：Task83 merged-SFT 初始化，非原始 Qwen3-8B。
- **M3**：Task86 SFT+GRPO，来源证据为 `PARTIAL`。
- **M2_POSTHOC_CANDIDATE**：Task115 训练流程失败、Task116 事后 Adapter 候选接受、Task117 CPU Merge；不是标准完成的 SFT run。

Task145 只核对 Task122 manifest 中的预期树 SHA，没有重算当前模型文件或加载权重。冻结协议上限为每模型 768 次生成请求、三模型共 2304 次；实际资源/时长尚无本轮实测依据，不能据此给出可靠 GPU 小时估计。

历史固定 DEV40 的 20/40、24/40、28/40 仍是反复观察过的开发集描述性结果；不等同于独立任务池结果、统计显著提升或外部泛化。Task122 的研究者盲测边界仍须保留。

## 授权与资源状态

- 本轮新建正式 Claim：0；夜间授权的 3/3 Claim 已在 Task140–142 用完。
- Docker build/run、冻结 verifier/reference、模型加载、GPU 推理/训练：本轮均未授权/未执行。
- 固定服务器 Python 3.12.14：未访问、未验证。
- Task122 仍未获正式评估授权；任何后续模型比较都需要新授权及新资源核验。

本轮执行代码提交：`56a75c04ff4e4b931b8d063eb4f405f32be328ba`。结案文档另以独立提交保存。
