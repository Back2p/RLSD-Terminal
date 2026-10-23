# 下一步实验决策

## 结论

Task146 的 CPU receipt 合同可以进入固定服务器集成测试，但不能接收真实运行结果，直到三个模型与真实 generator/recorder/environment/Verifier 均接入可信签发端。Task147 的 index138、139 仅静态合格；按当前授权不能建镜像、启动容器或消费 Claim。

## 推荐顺序

1. **申请 index138 的单任务环境资格授权。** 先做当前磁盘快照、峰值估算、受限构建与真实 Docker 装配；门禁通过后再创建它自己的 one-shot Claim。index138 有 9 个函数、11 个展开用例，必须以 11 个为测试数。收益是优先争取第三个合格 PRIMARY；风险是 Docker 容量和实际权限尚未验证。
2. **打通真实回执生产端。** 将现有 agent event recorder、环境执行器与冻结 Verifier 的真实输出映射到 Task146 envelope；在服务器用单条受控测试记录做 builder→validator，再锁定生产 signer 身份和密钥保管。收益是消除“只有合成数据”的 evaluator 阻断；风险是如果生产组件不能提供必要事件/回执，需补 instrumentation。不得用资格阶段的 Reference/Pristine reward 作为模型槽位结果。
3. **预注册初版配对评估协议并另行申请模型资源。** 优先保持 24×4 完整冻结协议；若环境覆盖不足，可先定义新的 preliminary 子集并固定任务、槽位、缺失规则和统计计划，再运行 M0/M3/M2_POSTHOC_CANDIDATE。正式模型加载/GPU 评估必须单独授权。

## 目前不应做的事

- 不运行 Task138/139 正式 Claim，直到取得新授权且其 Docker 工程门禁通过。
- 不因只合格 2 个 PRIMARY 就将任务身份改造成临时 2-task 的 Task122 协议。
- 不将 Task146 合成 bootstrap 数字当成模型结果或显著性证据。
- 不把 M2_POSTHOC_CANDIDATE 改称标准 SFT_COMPLETE，也不抹去 M3 来源证据 PARTIAL。

## 沿用的研究边界

- M0 是 Task83 merged-SFT 初始化，不是原始 Qwen3-8B；M3 的来源证据仍为 PARTIAL；M2_POSTHOC_CANDIDATE 是 Task115/117 事后核验产物，不是标准 `SFT_ONLY_COMPLETE` 训练产物。
- 旧 DEV40 的 20/40、24/40、28/40 是已反复观察过的开发集描述性结果，不等同独立任务集结果、统计显著提升或外部泛化。
- Task122 的完整协议是 24 个任务 × 4 槽/模型，每模型最多 768 次、三模型合计最多 2,304 次生成请求。若阶段性使用 6–8 个任务，必须先冻结新的 preliminary 子集协议及缺失规则；不允许从模型输出挑选任务。
- 当前完整认证 builder 要求全部冻结 24 任务的已资格环境 registry。两项合格 PRIMARY 尚不足以运行该完整协议；本轮未加载或 live rehash 三个模型权重，也未估算可信 GPU 小时。
- 本轮新 Claim 数为 0。Task140–142 历史资格及 Task141 失败状态不变；Docker、冻结 Verifier/Reference、模型与 GPU 均未运行。
