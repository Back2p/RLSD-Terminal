# Task40｜开题科学问题证据包（Codex 自主研究，READ-ONLY / CPU-small）

**优先级 P0：2026-11-01 硕士论文开题所需研究依据。** 导师最新明确要求：“已有实验是为了引出一个真实、有依据、有通用性的研究问题；必须区分个人/工程疏忽与现有方法难解决的局限；暂不要求提出已验证的新算法”。本任务不是追求性能分数，也不是 Task39 的实验补丁。

**本任务的唯一目标**：在不改变任何冻结科学实验、训练记录或评估数据的前提下，基于真实 RLSD-Terminal 已有证据，严谨回答：
1. 哪些训练/Agent 失败现象真实存在，覆盖多少任务/组/回合？ 
2. 哪些能被数学机制或可复核日志解释？哪些只是局部工程问题/日志缺失/未经验证的推测？
3. 哪些问题具有超出单任务、单次实现的研究价值，足以支撑算法型硕士论文《面向长程交互智能体的多粒度信用分配方法研究》？
4. 如果需要追加证据，最小的后续研究/验证协议是什么？**本任务只提出，不启动。**

## 0. 权限、安全、与正在进行任务的隔离（必须先读）
- **允许**：GitHub/用户有权限的旧研究报告与只读服务器历史日志、既有轨迹元数据的检索；轻量纯 CPU 离线解析/聚合、公式推导、报告/CSV/少量单元测试；GitHub 独立分支提交与回帖。本任务有权修复自己新建的分析代码里的普通问题，自主做到最终交付，不因单份历史证据缺失而停掉其他工作。
- **禁止**：GPU/CUDA/Ray 模型初始化、任何新模型/API 调用、Teacher/Critic 重新评分、训练、SFT/GRPO、环境/Verifier 执行或回放、DEV40/held-out 评估、重新采样、修改奖励/优势/训练门禁、生成模型权重、创建任何训练/评估 Claim、任何 one-shot 重试；不得触碰、删除、覆盖 Task35/36/37/39、Task86/102/117 的历史资产，不能改 main。
- **Task39 仍在处理 SIF/未见任务评估**：绝对不得读取或回显 Task39 replacement16 / quarantined primary16 的 task.json、truth、solution、隐藏测试/断言、Verifier 文本或其他答案信息；不得接触 Task39 当前 run/build/Claims/SIF/weights，不得造成高 I/O 或阻塞构建。优先直接复用 GitHub 上现成 Task35/Task102 报告及衍生 CSV；确有必要才有限只读访问服务器旧路径，服务器繁忙时跳过并标 UNKNOWN。
- **DEV40 已多次观察**：可以分析已发布汇总和无泄密的动作元数据，绝不能将 DEV40 失败题/答题内容导入 TRAIN、修改提示词后还称原 DEV40 为盲测。只在可公开审查且已允许的范围内记录必要的命令/反馈片段，敏感任务文本、隐藏 verifier/答案不得上 GitHub。
- **无观测不造数**：一切陈述按 VERIFIED（直接证据）、PARTIAL（有限佐证）、UNKNOWN（缺失）、HYPOTHESIS（待测）、REFUTED（已否定）分级，结论附源路径、SHA/commit、记录键及统计口径；不凭“模型分数低”推断信用分配导致失败。

## 1. 必读冻结证据（先复用，禁止重复发明/重复调用实验）
A. Task35，已审计的生产公式、U1–U4 group 统计、Credit 分布和证据边界：
- https://github.com/Back2p/RLSD-Terminal/blob/codex/task35-r0-credit-a3-20261026/handoff/task35_20261026/C3_CREDIT_SIGNAL_AUDIT.md
- 同目录 `C3_CRITIC_SEMANTIC_CASES.md`、`derived/C3_UPDATE_GROUP_METRICS.csv`、`EVIDENCE_INDEX.md`、`NEXT_EXPERIMENT_DECISION.md`。
B. Task102，固定 DEV40 六模型 10 tasks × 4 slots 的失败审计：
- https://github.com/Back2p/RLSD-Terminal/blob/codex/task102-capability-gap-20261020/handoff/task102/TASK102_CAPABILITY_GAP_REPORT.md
- 同目录 `TASK102_TASK_CASEBOOK.md`、证据索引、合规的逐槽/动作元数据。
C. Task117 v12 closeout（不重开/不重试）：
- https://github.com/Back2p/RLSD-Terminal/blob/codex/task117-v12-gpu-closeout-20261025/docs/TASK117_V12_GPU_TRAINING_CLOSEOUT.md
D. 任务隔离：目前 Task39 https://github.com/Back2p/RLSD-Terminal/issues/39 ，是**另一个**训练/评估环境流程，本 Task40 不能插队修改或触碰它。

**冻结背景，必须原样保留证据边界**：
- v12 U1–U4 每批 4 个 task group × 4 trajectories；reward=1 个数依次 11/16、11/16、9/16、0/16。具有 reward 组内差异的任务组依次 1/4、2/4、3/4、0/4；合计 6/16 groups、24/64 Episodes 具有非零 outcome GRPO Advantage。
- U1–U3 仅 3 次真实 optimizer update；272 Turn 中 118 非零优势，199,929/430,085 个 Action tokens 落在非零 Turn Advantage（46.49%）；这不是“RLSD 创造的新信号”。
- U4 Critic 已产生 101 个数值 Turn Score（Task35 记录 16/16 Critic valid），但非零 Turn Advantage 为 0；没有 U4 backward/optimizer，门禁 `all_advantages_zero` 触发。U4 的 16/16 全失败是日志聚合支持，缺逐 Episode 冻结 reward rows 时不要编造。
- 实际 Hindsight：`A_turn=A_episode * (1+0.5*z_critic)`，其中 z clip 至 [-1,1]；实际 RLSD：`A_token=A_turn*w_eff`, `w_eff=0.5+0.5*clamp(exp(sign(A_turn)*(logp_teacher-logp_student).detach()),0.8,1.2)`，故有效权重在 [0.9,1.1]；(A_{`episode}=0) 时链式 advantage 严格为零。**请从实际生产 source/Task35 审计核实、记录源码路径/commit，不要声称总 loss 梯度为零**（可能另有 KL；U4 在更新前被拒绝）。
- Step3 R4 DEV40 28/40，历史扩展 SFT 28/40，但初始化同字节未证实，DEV40 反复观察；不能据此判断新算法带来/不带来性能收益。独立统计 TRAIN/DEV，不混称。

## 2. 工作包 A｜训练信号退化：事实→数学→是否可泛化
1. **基于已有冻结记录复现统计**（若原始行缺失则用 Task35 结果并标证据等级）：按更新 U1–U4 / task group / reward group 构造 `SIGNAL_COVERAGE.csv`：group_size、reward_pattern(可公开聚合)、reward_variance、nonzero episode A、nonzero turn A、active action tokens、optimizer 是否发生、证据来源。明确 group 数不是独立样本量；区分 U1–U3 已训练与 U4 attempted。
2. **精确还原公式链与停点**：GRPO outcome advantage -> Hindsight turn multiplier -> RLSD token multiplier -> policy surrogate objective -> U4 gate；用生产 code pinned hash/行位置确认，记录 KL/entropy 是否参与目标，区分数学零策略梯度与工程中止。明确 Critic 数值有效≠对应的 Turn Advantage 有效≠符合语义。
3. **小规模纯 CPU 数学负控测试**：同任务 reward=(0,0,0,0)、(1,1,1,1) 两种全同组 -> A=0；混合 (1,0,0,0) -> 非零；任意有界 z / 正权 w 不会从零产生 A；检验 group/sample normalization 对零方差的定义；不导入生产模型、不运行环境。
4. **推广边界**：分析同组二元奖励在 *给定条件独立成功概率 p* 的示意概率 `p^G+(1-p)^G` (G=4)；指出任务内相关采样、难度混合、采样非独立时不可直接预测真实数据。若已有历史不同任务/组大小可在无新采样下作描述性复核；无法则只列待验证。验证是否为通用“组内奖励方差不足”问题，而不是误称“多轮独有”。
5. 量化有效学习比例时同时列 episode/turn/action-token 分母，不把 24/64 说成训练失败率，也不把 Action Token 数说成独立样本数。分析 task 难度、Episode 长度相关性时标出样本小、混杂因素，不做没有依据的显著性推断。

## 3. 工作包 B｜真实 Agent 失败案例：区分任务失败、能力不足、机制局限
1. 以 Task102 **10 个 DEV40 任务 × 4 slots/模型**汇总已有 metadata（这是 10 个任务，不是 40 独立任务），按事先列出的框架做失败模式 census：无工具/命令、错误恢复/反复试错、路径/环境假设、输出/终局契约、生成/解析边界、知识/规划不足、不能判定。**允许同一案例多标签，标签必须注明是否仅猜测**；原始数据字段缺失时计入 UNKNOWN，不以非零返回码直接认定不理解反馈。
2. 重点审阅 Task102 的案例 `952b8148`（yq/sed 替代）、`a539b78a`（路径）、`bee558b4`（输出格式）、`a01cdd99`（length/parser）、`08d6deda`（工具探索），另加 `665388ba` 正控；从原既有审计文本和合规历史元数据找可核验动作链，不可补造缺失 stdout/stderr/Observation/verifier assertions。
3. 对每个案例输出 **`TASK_FAILURE_CASEBOOK.csv`**：task_id_short / model / eval_slot(若有) / final_reward / observed_action_or_event / proposed_cause / alternative_explanation / evidence_level / missing_evidence / whether_credit_algorithm_can_address (YES/POSSIBLE/NO/UNKNOWN) / citation。**不准把“失败”自动标为 Credit Assignment 错误。**
4. 聚合出 **`FAILURE_TAXONOMY.md`**：每类失败的可确认样本数、部分支持数、未知数、分母、是否多任务/多模型出现及可反驳证据；如果原日志不足以做准确发生率，只报告可确认案例数与观测缺口。
5. 跨接训练机制和行为失败时，**严禁将 DEV40 案例直接与不对应的 TRAIN U4 轨迹做因果连接**；顶多列“有待在同一可重放环境检验的机制假设”。必须单列基础能力/提示工程、解析器/环境、训练算法三类修复边界。

## 4. 工作包 C｜论文科学问题提炼（绝不预设某方法能成功）
1. 用一张 `CAUSAL_EVIDENCE_MATRIX.md` 分别说明：A 全同 reward 组→GRPO 无相对信号→乘法式 Turn/Token 也为零（数学/实证）；B Agent 错误反馈处理等行为问题（部分证据/非直接因果）；C 独立 Teacher/过程信号可能补充更新方向（理论可行但方向正确性未证）；每条链明确“现象—已证因—未证假设—怎样证伪”。
2. 与 **GRPO、RLSD、HCAPO、FACTOR、ECPO、OPSD、SIPO** 方法对比：奖励/教师/辅助信号来源、在 Episode advantage=0 时理论上是否存在**可用于 Actor 的独立非零学习项**、合法性前提、误信号风险、计算成本。引用可核查论文/源代码、精确版本/公式；找不到来源就列 NEED_VERIFY，不能根据二手转述猜公式或宣称首次。
3. 明确对硕士论文最有价值的 **1 个核心科学问题 + 1–2 个次问题**，每个给出：真实证据、通用性论证（或未证）、为何不是工程疏忽/简单替换奖励、前沿工作覆盖、可证伪实验、实现依赖、风险退路。
4. 开题可用的问题链：**已有真实实验→零方差有效优势退化/行为失败→方法失效边界→研究问题→候选技术路线**。题目暂保留《面向长程交互智能体的多粒度信用分配方法研究》，若证据更支持“稀疏奖励下有效学习信号构造”，可提出题目备选，但不擅自改变题目。
5. 开题不需声称提出并验证了新算法；给出下一阶段的最小科学实验设计（数据/同 R0/组大小/新增独立学习信号/信用可靠性/未见任务/等预算对照），只列协议，不执行。

## 5. 最终交付：一次完整封装，Obsidian 可直接使用
分支由 Codex 自行新建，建议 `codex/task40-thesis-problem-evidence-20261027`，只写 `handoff/task40_20261027/`；**不要改 main 或既有其他目录**。
1. `README.md`（一页执行摘要：3条已证事实、3条不能宣称的因果、核心研究问题、下一步最小证据）。
2. `A_SIGNAL_COLLAPSE_ANALYSIS.md` + `SIGNAL_COVERAGE.csv`（真值、公式、停点、分母和负控）。
3. `B_FAILURE_TAXONOMY.md` + `TASK_FAILURE_CASEBOOK.csv`（代表真实样本、未知字段、证据分级、反事实替代解释）。
4. `C_SCIENTIFIC_PROBLEM_ARGUMENT.md` + `CAUSAL_EVIDENCE_MATRIX.md` + `PRIOR_WORK_BOUNDARY.md`（每个科学问题能被证伪的方式、与现有方法差别）。
5. `THESIS_3PAGE_PROBLEM_BRIEF.md`（**最重要**：面向汪老师和开题评审的3页中文讲解稿：第1页真实现象和案例，第2页数学原因/方法边界，第3页要解决的科学问题/候选路线；每页判断句标题、少废话、配1个表/流程图或公式，概念不跳步，讨论“错误是疏忽还是方法局限”）。
6. `EVIDENCE_INDEX.md`（冻结 source commit + 每项数字对应的 source path/行/记录键；敏感材料仅记访问受控路径/哈希）、分析脚本 `scripts/`、CPU 单元测试 `tests/` 及输出摘要。
7. **Markdown 兼容 Obsidian**：公式仅用 `$...$` 和独占行 `$$...$$`，不要 `\\[...\\]`；引用用相对链接或完整公开链接；Mermaid 可用但不得代替证据；绝不把隐藏答案/机密轨迹写进 GitHub。

**验收**：
- 既有数字复核一致或明示不可复核；确保 U4=101 numeric turn scores, 0 turn advantage, 0 optimizer，且不会误报“Critic 失效”。
- U1–U4 全同 reward group 数、非零 Advantage 比例、真实公式的数学负控测试均有可复核证据。
- 至少 5 个优先失败案例+1 个正控有证据等级，不能完成语义判断的案例必须保留 UNKNOWN。
- 明确区分组内奖励退化（算法机制）、全零批门禁（工程策略）、模型错误行为（仍需证据），不宣称 Hindsight/新算法已提升泛化。
- 产出恰当的开题研究问题，但不提前声称实验效果/唯一创新；所有引用及交叉任务身份检查通过。
- 运行自己的纯 CPU 轻量回归测试，报告 command、count、结果；**只读服务器旧资产**，不得启动训练/验证/评估。
- **状态**：`TASK40_RESEARCH_COMPLETE` 或 `TASK40_PARTIAL_EVIDENCE_GAPS`（仍须交齐已有证据可完成部分）；真正无法访问任何必要输入才 `BLOCKED`。发布独立 commit、链接，并在任务 Issue 回帖核心结论和未证事项；不得仅因为脚本启动或单一小测试成功就提前结案。

## 6. 工作优先级（开题紧迫）
**P0** Task35 公式/信号 + Task102 案例 → 3页开题问题论证；**P1** 更广历史统计、文献逐公式核验；**P2** 追加验证建议。任何证据无法获得，不耽误 P0 输出，禁止因缺证据把假设写成结论。
