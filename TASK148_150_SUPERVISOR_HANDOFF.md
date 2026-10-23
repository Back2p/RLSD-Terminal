# Task148–150｜Supervisor 交接

## 总体结论

本轮新增合格 PRIMARY 环境：**0**。index138 的 Task148 与 index139 的 Task149 都创建并消费了各自唯一 Claim，均以 FAILED / ONE_SHOT_CONSUMED 封存；两者都只完成 Pristine，Reference 和 Reset 未运行。项目此前已有的合格 PRIMARY 仍为 2/16（Task140/index135、Task142/index136），没有新增。

Task150 达到 REAL_PRODUCER_CODE_CPU_INTEGRATION_PASS，但生产回执来源认证仍为 PRODUCTION_PROVENANCE_PENDING。因此尚不能把真实运行回执认证后送入 OBSERVED 评估合同；未运行模型、GPU 或正式评估。

## 任务结果

| 任务 | 目标 | 工程门禁 | 正式 Claim | Pristine | Reference | Reset | 终态 |
|---|---|---|---|---|---|---|---|
| Task148 | index138 / 164fd07b | 通过 | 已创建并消费 | 初态 5/5；Verifier hook/计数无效，无 reward | NOT_RUN | NOT_RUN | FAILED / ONE_SHOT_CONSUMED |
| Task149 | index139 / 8113449f | 通过；同代码合成四阶段 E2E 通过 | 已创建并消费 | 初态 2/2；4 testcase 执行，但原 classifier 返回 INVALID，无正式 reward | NOT_RUN | NOT_RUN | FAILED / ONE_SHOT_CONSUMED |
| Task150 | 真实回执生产端 CPU 接线 | CPU 合成生产代码路径通过 | 未创建 | 合成 Verifier fixture | 不适用 | 不适用 | REAL_PRODUCER_CODE_CPU_INTEGRATION_PASS；生产来源认证待完成 |

### Task148

失败层为 pytest hook 对参数化身份的映射，不是环境或 Verifier reward。修复后的 hook 现已在服务器固定版本中通过真实 pytest 两参数参数化回归；不改变 Task148 正式结案。

### Task149

失败层为语义策略与静态证据的角色/操作词汇映射。修复已作为封闭 crosswalk 集成到生产 classifier。只读后验回放让修复后的 production classify_result() 消费封存的 Task149 Pristine 证据并返回 VALID_NEGATIVE / reward=0，同时核对 Claim、事件和失败文件哈希不变、reward 文件不存在。此结果属于**工程 replay**，不是正式 Task149 reward，也不构成环境资格。

## 回归与代码身份

- 工程修复提交：b8d52e3f74061b01b273ac8ccf9c7388ff5c3bac（Task148 参数化 ordinal）。
- 执行/集成提交：5f670906996d78bb7dd461aff9378f64f45e74ce（Task149 预检身份回绑、Task150 接线）。
- 后续 classifier 修复提交：5d1f75ad7ae977725dd4a620f62e6b02759cf29a。
- 固定服务器 Python 3.12.14 回归：92 项，91 PASS、0 FAIL、1 SKIP。唯一跳过的是需要额外 TASK144_SOURCE_ROOT 的源树副本审计；没有将其计为通过。Task148 两参数真实 pytest 测试、role/operation crosswalk 测试、Task149 只读 replay、Task150 集成测试均通过。
- Task149 最终预检与同代码 synthetic four-phase E2E 均通过；其正式失败不推翻工程 E2E 结果。
- SHA256 见 TASK148_150_EVIDENCE_SHA256.json 和 TASK148_150_SHA256SUMS.txt。

## Claim、资源与安全边界

- 本轮正式 Claim 使用：**2/2**。不再创建 Task148/149 的新 Claim，也不恢复或重试旧 Claim。任何新环境资格运行须另行授权。
- 两次正式运行都没有进入 Reference 或 Reset，不能将各自 Pristine 阶段相互拼接。
- 未启动模型、GPU、训练、Merge、GRPO 或 DEV40；未启动正式模型评估。
- Task149 执行前 Docker 根盘快照约 47.5 GiB 可用，高于 44 GiB 警戒线；构建只为该任务生成专用镜像，没有清理共享 Docker 资产。资格容器使用 CPU-only/既定受限配置。
- 此前已有的两个合格 PRIMARY（index135、index136）仍不能算作模型成绩，也不能替代 index138/139 的资格结果。

## Task150 的真实回执边界

现有 Stage0A generation loop 与 TermiGen adapter 已接入 unsigned capture：能记录模型请求/响应字节、工具命令和 stdout/stderr/return code/timeout、observation、episode 与 Verifier 结果，并验证 observation 进入下一轮输入。该路径用 fake inference client 和合成 adapter 做 CPU 测试，生成 2 次请求和 1 次工具交互。

因为没有与真实 producer 进程独立绑定的生产签发者身份/密钥，Task150 不能签发 OBSERVED_AUTHENTICATED。Task146/145 仍不属于可运行的真实模型 evaluator；CPU 回执合同不是 vLLM、模型加载或真实 Terminal 轨迹证据。

## 距离首次三模型配对比较还缺什么

1. 更多按 Task122 冻结顺序取得资格的 PRIMARY 环境；当前仍只有此前的 2 个，index137 继续静态阻断。
2. 独立的生产 producer 身份注册与签名/密钥托管，使真实生成、交互、环境、Verifier、closeout 回执可以认证。验证器不能自签。
3. 将 Task150 capture 接至实际推理和环境生产端，并由 Task146→Task145 完成真实 receipt builder→validator 持久化、重读和失败分支验证。
4. 另行核验 M0、M3、M2_POSTHOC_CANDIDATE 的 live 模型树、tokenizer/chat template 与来源边界；M0 不是原始 Qwen3-8B，M3 来源仍 PARTIAL，M2 是事后候选而非标准完成回执的 SFT。
5. 在查看任何新模型结果前冻结可执行任务子集、缺失规则、统一采样与资源预算；当前 2 个合格 PRIMARY 不足以代表完整 24-task/96-key 协议。
6. 新的正式环境 Claim 和模型/GPU 评估授权。本轮授权不包含后续运行。

## 建议的下一步

1. 先请 Supervisor 审阅 classifier crosswalk 与 Task149 replay；若认可，另行决定是否为 index138/139 分别签发新 Claim。收益是复用已通过的镜像与修复后的分类链；风险是新运行仍是 one-shot，且 Reference/Reset 尚无证据。
2. 并行补完生产签发者信任边界及 Task150 到真实执行组件的接入设计，只做 CPU 和合成回归；在密钥隔离未落地前，不将 unsigned capture 升格为 OBSERVED。
3. 先冻结一个 reward 无关、可执行环境明确的 preliminary 任务子集及三模型统一协议；完成 live 模型身份核验并取得独立授权后，再讨论 GPU pilot。不要用当前两环境结果作显著性或泛化结论。

## 最终裁定建议

接受本轮工程交付，但维持 Task148、Task149 的失败终态；接受 Task149 后验 classifier replay 仅作为工程诊断；接受 Task150 CPU 接线通过但生产来源认证待完成。当前不建议启动三模型比较或 GPU pilot。
