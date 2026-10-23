# PRIMARY_MODEL_EVAL_PLAN｜Task144–145 后评估准备

## 当前结论

Task142/143 的交接记录了三份模型文件树身份与冻结来源的只读核验；本轮 Task145 只复核 Task122 manifest 中的预期身份，没有重新访问模型目录或重算文件树。因此这些仍是最近一次已记录的身份快照，不应误解为本轮 live rehash。**现在仍不具备启动独立模型比较的准入条件**：Task122 的 24 个候选池总体为 `INDEPENDENT_POOL_NOT_READY`，本轮没有模型/GPU授权，也没有加载模型。

Task144–145 后 PRIMARY 环境状态：原冻结 PRIMARY 共 16 个；已验收资格合格 2 个（index135、136）；index133 的 Task141 失败封存；index134 是环境工程 Canary，不作为未适配模型评估任务；index137 的静态合同与源码身份已形成，但发现冻结 Reference/Verifier 输出语义冲突，故 `STATIC_PRECLAIM_BLOCKED`。index138、139 的静态语义合同已覆盖，但服务器固定 Python 与环境资格未验证。另有 index150 为 ALTERNATE 工程 Canary，同样不计入 PRIMARY 环境池。

| 模型条件 | 当前只读身份 | 来源和限制 | 可用性 |
|---|---|---|---|
| M0 | Tree SHA `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`；14 文件、16,397,432,912 bytes；本次 live 重算匹配；config SHA `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` | Task83 merged-SFT 初始化，不是原始 Qwen3-8B。恢复回执 SHA `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`，live 文件 SHA 与回执匹配 | 身份已核对；没有加载 |
| M3 | Tree SHA `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`；17 文件、32,778,904,174 bytes；按 Task86 原始 newline/path/size/SHA 算法重算匹配；config SHA `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8` | Task86 M2→GRPO 5-update 模型。M3 preflight 文件 SHA `65af6cd5b546c374f784e16ea611110cb5dd27d50900f8d5f2f73292ba8db3d7` 当前匹配；M3 导出身份由 accounting/evaluator preflight 交叉绑定，但缺少独立命名的 GRPO export receipt，历史审计判为 PARTIAL | 文件身份已核对；来源强度保留 PARTIAL；没有加载 |
| M2_POSTHOC_CANDIDATE | Tree SHA `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`；14 文件、16,397,433,728 bytes；本次 live 重算匹配；config SHA `434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4` | Task117 receipt SHA `09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9` 当前匹配。Task115 仍为 `FAILED / ONE_SHOT_CONSUMED`、原 completion receipt 缺失；Task116 接受 post-hoc 候选、Task117 CPU merge 完成 | 候选文件身份已核对；不能改称标准 `SFT_ONLY_COMPLETE` 或 M2′；没有加载 |

模型 live hash 使用的树算法分别与冻结产物来源一致：M0/M2_POSTHOC 使用规范化文件 inventory；M3 使用 Task86 原评估辅助程序定义的制表符 inventory。初次试算错误使用统一算法，已废弃，不列为权重失配证据。

## 任务池、暴露与资格

- Task122 冻结池为 16 PRIMARY + 8 ALTERNATE，共 24 个候选；每模型原方案 96 个 task-slot。该池与已审计训练、DEV 运行记录在 task ID 层面不重叠，但不证明预训练语料或语义层面无近重复。
- 新资格：index135（Task140）与 index136（Task142）。两者均是研究者已接触任务源/reference 的 model-held-out 候选，不是 researcher-blind。index135 经过多轮任务特定静态语义与环境适配，解释时应单独标注；index136 的资格也不等于模型结果。
- index134（f592bd63）与 index150（6c29145d）是工程 Canary，前者历经大量任务特定恢复工作，均不应作为独立主评估成绩回填。
- index133（b4502202）Task141 正式资格失败，Claim 已消费；Task122 还记录该任务有部分 truth 暴露。不得重试或作为 researcher-blind 候选。
- index137（bd9b4fcf）Task144 完成逐用例静态策略，但冻结 Reference 对声明输出执行两次 append，而 Verifier 的冻结语义要求单一结果，因此 `STATIC_PRECLAIM_BLOCKED`；原 SIF 当前不存在，Task87 历史 0/1 不能替代新资格。
- index138（164fd07b）与 index139（8113449f）Task144 静态语义合同已覆盖，但目标服务器 Python 3.12.14、容器权限/环境与正式资格尚未验证，仍不得进入 Claim。
- 其余 Task122 候选的 SIF/输入状态/当前 verifier 资格仍需逐项恢复与验收。 Task122 原候选与顺序不得因本轮结果而改写。

历史 Task121 的 28/40（70%）仅是固定、反复观察过的开发集事后数据接受结果。它不是这批 PRIMARY 环境上的成绩，也不是独立泛化证据。Task115 的训练来源和 Task117 的 post-hoc 产物状态必须随 M2_POSTHOC_CANDIDATE 一并披露。

## 预注册比较协议（待新授权后执行）

沿用 Task122 冻结草案，不改变任务、seed/slot 或采样设置：

- 三模型：M0、M3、M2_POSTHOC_CANDIDATE。
- 原始完整池：24 任务 × 4 槽 `(311,0)`, `(311,1)`, `(313,0)`, `(313,1)` = 96 槽/模型，288 个模型-槽运行。
- 上限：每槽最多 8 次生成请求，即最多 768 次/模型、2,304 次总计。缺槽、超时和运行失败单独报告，不静默计为 reward=0，也不补跑。
- 推理参数：H8、TP4、BF16；temperature=0、top_k=-1、top_p=1、min_p=0；stop `</command>`、`</action>` 且保留 stop string；每轮最多 4096 新 token、输入上限 36,608 token、环境输出截断 20,000 字符、max batched tokens 4096、max sequences 4、GPU utilization 0.4、trust_remote_code=false。
- 三模型使用相同冻结任务、环境版本、Verifier、槽位、提示、采样与执行顺序。历史 M0/M3 数据仅在确认证据身份后只读复用，不重跑。
- 首要指标：按任务等权的宏平均成功率，并同时报告每任务 4 槽比例、总体有效槽率和缺失率。次要指标：候选相对 M0/M3 的配对四格表、逐任务差值、parser/runtime/timeout、轮数和请求数。
- 区间估计以任务为重采样单位做预注册的 95% cluster bootstrap；槽位不当作独立任务。样本任务很少时只报告描述性结果，不以区间跨零与否替代研究设计。
- Task145 已将 Task121 `normalize_key()` 与 Task122 的 96-key helper 接入新的 builder→validator 合同，并以三模型 288 条纯合成记录完成本机 CPU 回归。该合同目前只接受 `SYNTHETIC`，不是生产 evaluator：尚无真实 96-key GPU runner、真实槽位 receipt 认证或 Task145 到实际生成/Verifier 入口的集成；固定服务器 Python 3.12.14 也未验证。不得把 Task145 的合成合同称为生产模型评估器已就绪。

## 当前不能执行及准入门槛

夜间资格任务的 Claim 使用量已达 3/3（Task140–142）；Task144–145 新建 Claim 为 0。没有模型评估授权。即使只对当前两个合格 PRIMARY 做 3 模型 pilot，也会涉及 24 个模型-槽运行、最多 192 次生成请求，并且只有 2 个任务，统计信息量很低；不能用它替代原 24 任务设计。

后续正式比较前至少需要：

1. 取得新授权并按 Task122 冻结顺序恢复更多任务，逐一完成 source/Verifier/initial-state/Reference/Reset 当前资格；不可使用历史 Task87 0/1 替代。
2. 在 model call 前冻结实际纳入任务集和缺失规则；若改变原 24 任务方案，发布新版本协议并明确这是计划变更，不看任何模型结果后选题。
3. 在固定服务器 Python 3.12.14 集成并验证 Task145 96-key 合同、真实 receipt 采集适配、评估 runner、Claim/receipt、任务事件和失败语义；当前 Task145 仅是合成合同，不能单独算生产集成完成。
4. 再次完整核对三模型树、Tokenizer/chat template、模型加载配置、vLLM 运行时和采样参数；M3 的导出回执 PARTIAL 限制保留。
5. 获得单独模型/GPU/资源预算及一次性评估授权；检查 GPU 独占、磁盘、显存、RAM 和执行安全。当前不得创建任何模型评估 Claim。

## 科学解释边界

即便未来 24 任务全部完成，该 Task122 池也不是 researcher-blind benchmark；它最多支持对冻结候选池的 model-held-out transfer 描述性比较。对“扩展 SFT 是否导致提升”的因果结论，还需在可比的初始化、数据和更新预算下另行设计 SFT/GRPO 对照；Task115 的 post-hoc 候选 lineage 限制不得忽略。
