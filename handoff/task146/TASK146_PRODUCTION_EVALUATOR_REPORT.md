# Task146｜评估器回执认证与统计模块

状态：`PRODUCTION_EVALUATOR_CPU_INTEGRATION_PASS`（仅指 CPU 合同与适配层）

执行代码提交：`dfebca9aa3ea97695575ba9ad4a0d00d2aa89468`

## 结论

Task145 的 3×96 合成合同仍保持不变。新增适配层已在固定服务器 Python 3.12.14 / pytest 8.4.1 下，通过 288 个合成槽位回执的 builder→validator 验证，并核对模型、任务、seed/slot、环境镜像/manifest、协议、交互事件和 Verifier 回执身份。该结果是 CPU 工程证据，不是模型运行或真实评估结果。

适配器要求阶段回执由受信任签名者提供：generation、interaction recorder、environment adapter、Verifier、parser/failure controller 和 closeout 各有明确 producer。每条槽位记录形成 SHA256 链；证据文件路径限制在证据根目录内，拒绝符号链接、越界路径和摘要不符。下一轮生成输入必须包含此前工具 observation 的实际字节；工具 return code 不决定任务 reward，reward 只由绑定到合格环境身份的 Verifier 回执提供。未评分的 parser/runtime/timeout/environment/not-run 状态保留为不同状态，不能补成 0。

完整运行必须恰好覆盖冻结的 24 个任务、4 个 seed/slot、3 个模型条件，共 288 个槽位；每槽最多 8 个生成请求，合计上限仍为 2,304。Task121 的严格 key normalizer、Task122 的冻结 manifest、Task145 的模型/协议身份及配对汇总均被复用。

## 统计合同

新增任务聚类 bootstrap：以 task 为重采样单位，每个完整任务先计算 4 槽成功率，再等权汇总；重复 10,000 次，固定 seed 20261023，输出 95% percentile CI。缺槽或非终态槽不会补零；不完整任务单独报告。少于 10 个完整任务簇时只给描述性结果，不输出区间。模型配对差值也按共同完整任务簇计算。

合成测试使用有任务间变化的奖励模式，验证任务等权汇总、配对四格统计和非退化区间计算。具体合成数值见 `TASK146_CLUSTER_BOOTSTRAP_RESULTS.json`，不得作为模型指标引用。

## 验证结果

- 固定服务器总回归：69/69 PASS，无跳过；包括 Task121、122、144、145、146、147 合同测试。
- Task146 receipt builder→validator：13/13 PASS。
- Task144 冻结源树身份与 testcase/path bindings：三个策略覆盖任务均复核通过；index138、139 源树 SHA 与 Task122 冻结值匹配。
- Python 语法编译：相关交付 Python 文件通过。
- 未创建 Claim；未加载模型、调用 vLLM、运行 Docker、GPU 或 Verifier。

## 不能据此声称

目前没有接入真实推理器、环境执行器或 Verifier 的生产签名端，也没有生产密钥签发、轮换和隔离方案。HMAC 只在验证端持有的密钥确实通过独立安全渠道绑定到真实 producer 时才提供来源认证；持有相同密钥的验证方也能签发回执。当前全部运行回执由 `FIXTURE_ONLY` 密钥生成，验证器拒绝将其改标为 `OBSERVED_AUTHENTICATED`。因此，本结果不等于真实 receipt 已接入生产 evaluator，也不等于 GPU/vLLM 评估就绪。

完整冻结 24 任务协议还要求所有任务都有已资格认证的环境 registry。现阶段只有两个 PRIMARY 环境合格，另有工程 Canary；这不足以运行当前完整 96-key/模型协议。若未来要先跑任务子集，必须在看到任何模型结果前另行冻结版本化子集协议、任务抽样及缺失规则。

模型身份仍按 Task145 冻结名称保留：M0 是 Task83 merged-SFT 初始化而非原始 Qwen3-8B；M3 的来源证据为 PARTIAL；M2_POSTHOC_CANDIDATE 是 Task115/117 事后候选，不是标准完成回执的 SFT 产物。
