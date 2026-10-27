# 跨账号交接｜RLSD-Terminal 激励信号根因分析与硕士论文开题

> **交接快照：2026-10-27（北京时间）**  
> **状态：Task40 已交付但仍有因果证据缺口；Task43 已创建，等待 Codex 执行/回报。**  
> 本文件用于在另一个 ChatGPT 账号恢复上下文、避免重复工作。它不是 Task43 已完成的报告，也不代表候选研究方向已被验证。

## 0. 新账号接手时的优先操作

1. 先查看 [GitHub Issue #43：Task43 上游根因审计](https://github.com/Back2p/RLSD-Terminal/issues/43) 的最新状态、评论、关联分支与交付文件。本交接快照时 Issue #43 为 OPEN、0 条评论，尚无 Codex 回报；接手时可能已更新。
2. 阅读本文件链接的 Task40、Task35、Task102、Task117 和 Task43 材料。
3. **不要重复 Task40 已完成的乘法公式解释。** 现在的 P0 是查明为什么奖励同质化，尤其为什么 U4 的 16 条轨迹全部失败。
4. 若 Task43 证据不完整，要求 Codex补充只读证据文档，不能猜测或用新实验填补。
5. 根因分析完成前，不要大幅重写论文 V1，不要启动新训练或评估。

**第一原则：解释“为什么 Advantage 为零”不等于查明“为什么奖励相同”，更不等于查明“为什么 U4 全失败”。**

## 1. 用户目标与导师要求

用户希望做**算法研究型硕士论文**，当前暂定题目为：

**《面向长程交互智能体的多粒度信用分配方法研究》**

研究背景来自 RLSD-Terminal：把基于终局奖励的 GRPO 与 Hindsight Turn Credit、RLSD Token reweighting 组合，研究多轮 Terminal Agent 的 Episode–Turn–Token 多粒度信用分配。

学校开题时间紧，目标节点为 2026-11-01 左右。用户偏好逻辑清楚、语言朴素但学术严谨；每页一个结论；严格区分已验证、未验证、假设和边界，不夸大。

### 导师反馈的实质要求

- 开题报告最重要的是把“要解决的问题是什么”讲清楚。
- 前期实验应当用于引出问题，而不是堆砌工作量。
- 分析失败原因，区分工程疏忽/实现问题、模型自身能力问题，以及现有方法难以解决的方法局限。
- 说明问题是否有通用性、价值和证据支撑。
- 不必假装已经有最终方法；可以继续探索，但研究问题必须清楚、真实、有依据。

因此顺序必须是：

**真实实验现象 → 上游根因分析 → 判断是工程/能力/方法哪一层 → 形成可证伪的科学问题 → 再确定候选算法与验证方案。**

## 2. 当前最相关的训练运行

项目：RLSD-Terminal，多轮 Terminal Agent。当前核心运行是 Task117 v12。

- Run ID：**task117-rebuild-c-v12-seed17-five-updates**
- 执行源码 commit：**bfd37407f2a6e9772f55cb83cb52cbdb6796e357**
- 配置 SHA256：**06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b**
- Manifest SHA256：**cc7dc45f1d4dc6577f4e5c958766fd05d9d549ec2534023f97ccf2bd42824d10**
- 初始化模型是重建的 M2_POSTHOC_CANDIDATE；与历史 Task117 merged artifact 的字节级身份**未证明**。
- 预算上限 5 次 optimizer update / 80 rollouts。
- 实际完成 64 条 Episode、3 次真实 optimizer update；U4 尝试后被信号门禁终止。
- 原 closeout 状态：**TRAINING_FAILED / ONE_SHOT_CONSUMED**。
- 原运行不得 retry/resume；closeout 未授权新 Claim、v13 或 DEV40 评估。

关键报告：
- [Task117 v12 GPU Training Closeout](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/evidence/task117/TASK117_V12_GPU_TRAINING_CLOSEOUT.md)
- [Task35 Credit Signal Audit](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/evidence/task35/C3_CREDIT_SIGNAL_AUDIT.md)
- [Task35 Evidence Index](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/evidence/task35/EVIDENCE_INDEX.md)

证据口径提醒：Task117 原始 closeout 当时将 U4 Critic 评分/credit 数量标为 NOT_VERIFIED；后续 Task35 冻结诊断快照中分析出 U4 的 101 个 score。引用这些数值时要同时引用 Task35 诊断快照和证据索引，不要说它们已经在原 closeout 中逐条确认。

## 3. 关键训练事实与数字

每批 16 条 Episode，每个同任务组 G=4，共 4 组/批。1 代表最终 Verifier reward=1，0 代表 reward=0。

| 批次 | 组内奖励模式 | Reward 成功 | 混合奖励组 | 非零 Episode Advantage | 非零 Turn Advantage | optimizer update |
|---|---|---:|---:|---:|---:|---:|
| U1 | 1111 / 0000 / 1111 / 1101 | 11/16 | 1/4 | 4/16 | 25/101 | 1 |
| U2 | 1111 / 1111 / 1001 / 0001 | 11/16 | 2/4 | 8/16 | 28/89 | 1 |
| U3 | 1111 / 0101 / 0001 / 0101 | 9/16 | 3/4 | 12/16 | 65/82 | 1 |
| U4 尝试 | 16 条 reward 的批次聚合值为 0；逐 Episode reward 行未保存 | 0/16（聚合证据） | 0/4（从聚合证据推得，真实任务组身份未知） | 0/16 | 0/101 | **0** |

来源：[Task35 更新与任务组统计 CSV](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/evidence/task35/C3_UPDATE_GROUP_METRICS.csv)、[Task40 A：信号退化分析](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/A_SIGNAL_COLLAPSE_ANALYSIS.md)。

可确认的汇总：

- U1–U3 共 48 条 TRAIN rollout，成功 31/48（64.58%）。
- 只有 24/48 个 Episode 有非零 GRPO Advantage。
- 272 个 Turn 中 118 个 Turn Advantage 非零（43.38%）。
- 430,085 个 Action token 中 199,929 个对应非零 Turn Advantage（46.49%）。
- 四批合计 16 个 G=4 任务组：6 组有混合奖励，10 组奖励全同；其中 5 组全成功、5 组全失败。U4 的“4 组全同”由全零批次聚合证据推得，**不是已恢复了 U4 的四个真实 task IDs**。
- U1–U3 的 12 个组涉及 8 个不同任务；部分任务跨更新重复，不能把 12 组当作 12 个独立任务。
- U1 与 U2 的批次成功率都为 11/16，但组内奖励有差异的任务组数分别是 1 和 2。批次整体 reward 有方差，不代表每个任务组都有相对优势。

### U4 的直接证据

- Trainer log 记录 U4 的 avg_raw_rewards=0.0，覆盖 16 条序列。
- Task35 冻结 Turn-credit 诊断快照中，U4 有 101 个 numeric Critic scores：-1 有 81 个、0 有 19 个、0.5 有 1 个；Critic 16/16 valid、fallback=0。
- U4 Episode Advantage 全零、101 个 Turn Advantage 全零。
- 门禁错误为：Task159-P2 rollout group has no nonzero GRPO advantage signal。
- 没有第四次 backward/optimizer update，训练止于 3/5。
- Critic 能输出数字，不等于它正确识别了动作贡献；不能把 81 个 -1 直接说成“81 个动作确实错误”。
- U4 的真实四个任务 ID、逐 Episode reward、完整 action/observation/finish reason、环境身份及 Verifier receipt，是 Task43 必须尝试查明的关键缺口。不得从 U1–U3 的任务窗口猜 U4 身份。

## 4. 已经查明的数学机制（不是完整根因）

### 4.1 Episode-level outcome GRPO

同任务组内使用终局二元奖励的 outcome-normalized GRPO。概念公式：

$$
A_i^E = \frac{R_i-\bar R}{\sigma_R+\epsilon}
$$

如果组内奖励全部相同，例如全失败：

$$
R_1=R_2=\cdots=R_G=0
$$

中心化分子为 0，因此在有零方差保护的实现中组相对优势为 0。全成功组也一样：若组内奖励全部为 1，同样没有相对差异。

这是**组相对奖励机制的局限，不是多轮任务独有**。多轮任务成功率低、探索成本高，可能更容易出现全失败组，但是否如此需用任务级采样数据验证。

边界：Task40 复核了 U1–U3 的优势与记录一致，但没有独立冻结并完整审计父级 SkyRL 的所有实现细节，不要声称已经完成上游框架的完整代码审计。

### 4.2 Episode → Turn

当前生产 Hindsight 为：

$$
A_{i,t}^{T}=A_i^E(1+0.5z_{i,t}), \qquad z_{i,t}\in[-1,1]
$$

乘数范围 [0.5, 1.5]，只调整已有 Episode Advantage 的幅度/分配，不生成独立学习方向。若 Episode Advantage 为 0，无论 Critic score 怎样变化，Turn Advantage 仍为 0。

### 4.3 Turn → Token

RLSD 根据 Teacher/Student 对同一采样 Action token 的 log-prob 差计算有界权重：

$$
\Delta_{i,t,k}=\operatorname{stopgrad}(\log p_T-\log p_S)
$$

$$
w=0.5+0.5\operatorname{clip}
\left(\exp(\operatorname{sign}(A_{i,t}^{T})\Delta),0.8,1.2\right)
$$

因此 $w\in[0.9,1.1]$，并且：

$$
A_{i,t,k}^{K}=A_{i,t}^{T}w
$$

所以：

$$
A_i^E=0\Rightarrow A_{i,t}^{T}=0\Rightarrow A_{i,t,k}^{K}=0
$$

**已证实的算法结构限制：当前 Hindsight + RLSD 乘法链不能从零 Episode Advantage 恢复非零 Actor Advantage。**

但配置中还有 KL loss；U4 是在优化前被门禁拦下。准确表述是“策略优势项没有有效方向，门禁阻止了第四次更新”，而不是“总 loss 数学上必定为零”或“所有可能的梯度必定为零”。

## 5. 目前真正未知的根因：Task43 必须回答

### Layer 0：为什么同组奖励全同？（尚未查明）

至少要区分：

1. **任务难度/任务分布**：同组任务是否本来很容易或很难？U4 是否采样到不同或更难的任务？
2. **采样规模**：每个任务只采样 4 条，是否不足以在当前成功概率下获得混合结果？
3. **模型/采样行为变化**：U1–U3 更新是否可能影响 U4？U4 实际 checkpoint、temperature、top-p、max tokens、seed、finish reason 是否可追踪？
4. **环境/执行链路**：reset、任务容器/SIF、工具执行、解析和终止协议是否正常？
5. **Verifier/Reward pipeline**：reward=0 是否真实表示任务未完成，还是执行/判分/奖励映射链路有共同故障？
6. **混杂因素**：任务身份、随机采样、模型更新和环境变化可能同时存在，不能凭前后批次趋势归因。

每项假设应列出支持证据、反证、缺失观测与结论等级：CONFIRMED / SUPPORTED / NOT_SUPPORTED / UNKNOWN。

### Layer 1：奖励相对优势退化（已证实）

全成功/全失败的二元奖励组缺乏组内区分度，组相对 Advantage 退化。它解释“为何优势为零”，不解释“为何任务成功或失败”。

### Layer 2：乘法链与门禁（已证实）

Hindsight 和 RLSD 只对已有 Advantage 做乘法调整；U4 因全零优势门禁未执行 optimizer。门禁是训练保护策略，不等于 Critic 失败。

### Layer 3：中间交互是否含有可靠学习信息（尚未证实）

即使 101 个 Turn Credit 是有效数值，也不能证明它们对应真实、可核验的动作价值。当前记录缺少逐 Turn 可审计的评分理由/证据 span，也没有独立标签校准。不能因为一个信号非零，就假定它值得用于策略更新。

## 6. Task40 已完成与未完成的边界

Task40 状态：**TASK40_PARTIAL_EVIDENCE_GAPS**。

入口：[Task40 README](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/README.md)。

已完成：
- 生产乘法链与 373 条 Turn 记录的公式复核。
- U1–U3 的 48 条 Episode Advantage 重建与对照。
- 16 个任务组的奖励同质性汇总，但 U4 逐组身份缺失。
- Task102 整理了 240 个 DEV40 模型槽位中的 104 个失败；45 个槽位有 parser event，59 个没有 parser event。

Task40 自报 11 项 CPU 测试通过；新账号若未独立运行，不要声称自己重跑过。

仍未完成：
- U4 实际四个 task IDs 与逐 Episode reward 的绑定。
- U4 每条 Episode 的完整动作、可见反馈、finish reason、执行和 Verifier receipt。
- 环境与 reward mapping 是否正常的独立证据。
- 真实失败行为是由策略、任务难度、工具限制还是环境故障造成。
- Task117 TRAIN U4 与 DEV40 失败之间的因果链。
- 候选算法的创新性和效果验证。

DEV40 边界：
- 六模型 × 40 槽 = 240 个槽位，104 个失败；根因仍为 UNKNOWN。
- 45 条有 parser event、59 条没有 parser event，只是日志字段分组，不是根因归类。
- 部分槽位缺少模型当时可见的 stdout/stderr/observation、终态文件和逐轨迹 Verifier receipt。
- DEV40 被反复观察，不是全新 blind/外部泛化测试。
- **不能把 DEV40 失败直接当作 U4 的行为证据，也不能声称 U4 零优势导致 DEV40 失败。**

模型身份边界：
- Task117 v12 初始化是 reconstructed M2 candidate，历史模型字节级身份未证明。
- U4 没有第四次 optimizer update。
- 不要把别的历史 Step3/DEV40 结果自动归属于 v12 failed run；先核对 checkpoint、模型身份、Claim 和评估 manifest。

## 7. 相关方法边界：不要把已知思想误当创新

[Task40 相关工作边界](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/PRIOR_WORK_BOUNDARY.md) 是公式级初步对照，不是完整官方代码复现或穷尽式文献综述。

- **Outcome GRPO**：依赖同组终局奖励差异；全同组没有相对方向。
- **RLSD**：对已有 Episode/Token 优势进行有界重加权，不能仅靠乘法突破零点。
- **本地 Hindsight Turn Credit**：生产式为 Episode Advantage 乘有界 Turn 系数；不要把它说成 HCAPO 论文的完整方法。
- **HCAPO**：有加性 hindsight 项，但若相关回报本身全零，不会自动为全失败组创造有效信号。
- **FACTOR**：研究动作级 credit/value 分配；需考虑中间价值估计是否可靠。
- **ECPO**：利用可比较的 anchor/状态反馈做局部 credit；依赖 anchor 构造和支持度。
- **OPSD / SIPO**：在特定的特权参考答案或正负上下文条件下能提供额外 Teacher 信号；不能直接推断它们在没有逐步参考解、只有不完整工具反馈的 Terminal 环境中同样可靠。

“加一个独立非零项”“多粒度”“全失败仍更新”本身都不足以构成创新。潜在差异只能作为待验证方向：

> 在缺乏可用逐步参考答案、局部工具反馈可能不完整或有歧义的长程交互任务中，哪些可核验的中间反馈足以支持独立学习方向？怎样估计其可靠性，并在证据不足时弃权？

这仍是候选科学问题，不是已经证明的原创贡献。

## 8. Task43 当前任务单与验收要求

- [Issue #43](https://github.com/Back2p/RLSD-Terminal/issues/43)
- [Task43 完整 Codex 指令](https://github.com/Back2p/RLSD-Terminal/blob/supervisor/task43-u4-reward-collapse-rootcause-20261027/codex/TASK43_U4_REWARD_COLLAPSE_RCA.md)
- 指令分支：**supervisor/task43-u4-reward-collapse-rootcause-20261027**
- 指令 commit：**28030a9e6627c36074dd6b41a09381b1a7303aa8**

要求交付：
1. **ROOT_CAUSE_VERDICT.md**：开头直接回答“为什么信号消失、U4 全失败是否查明”。
2. **U1_U4_TASK_GROUP_TIMELINE.csv**：真实 task IDs、每组 G=4、奖励模式、重复任务、优势统计；未知写 NA，不造数据。
3. **U4_UPSTREAM_RCA.md**：任务分布、模型/采样、环境、Verifier/Reward、任务行为/能力候选假设矩阵。
4. **SAMPLING_AND_SIGNAL_MECHANISM.md**：G=4、二元奖励、全同组的统计和数学分析。
5. **THESIS_ROOT_CAUSE_2PAGES.md**：给导师的两页中文原因分析，Obsidian 兼容公式，区分事实和假设。
6. **EVIDENCE_INDEX.md**、CPU 分析脚本/测试（若数据支持），记录证据访问范围、缺失字段与未来最小验证协议。
7. 独立分支 commit，并在 Issue #43 回帖；状态为 **RCA_COMPLETE_WITH_BOUNDARIES** 或 **RCA_PARTIAL_UPSTREAM_UNKNOWN**。

硬限制：
- 只读现有 Task86/Task117 v12 历史 TRAIN 资产和已冻结 GitHub 证据。
- 不启 GPU/模型/Teacher/Critic API/环境/Verifier，不做 replay、新 rollout、训练或新评估。
- 不修改旧 Claim，不 resume/retry，不碰 Task39 的 heldout/盲测任务、答案、隐藏测试、SIF、权重或日志。
- 不访问隐藏 solution、task.json.truth 或未公开 Verifier 断言。
- 不修改 main 或历史证据；证据不足时标 UNKNOWN。

## 9. Task43 完成后如何继续

### 9.1 先验收证据，不先接受结论

优先回答：

1. U4 四个真实 task IDs 是否由冻结 schedule 与实际 rollout log 双重绑定？
2. 16 条 reward 是否有逐 Episode 原始记录，还是只有 batch mean=0？
3. U4 任务是否在 U1–U3 出现过？若出现，之前成功率如何？是否考虑采样随机性和 checkpoint 差异？
4. 有没有证据验证环境/SIF、reset、tool execution、Verifier 和 reward mapping 没有共同故障？
5. 能否看到 U4 实际动作和模型当时可见反馈？如果只有 hash/score，不能断言具体策略错误。
6. 哪些结论 CONFIRMED，哪些 UNKNOWN？有没有错误地把 DEV40 线索拼到 U4 上？

### 9.2 如果证据缺失，要求 Codex 补充只读文档

如果 Task43 仅写“历史日志缺失”，应要求以下补充交付：

- **TASK43_SUPPLEMENTAL_EVIDENCE_GAPS.md**：逐项列出尝试过的具体只读文件/路径、manifest/hash、日志行号或字段、找到/未找到的证据；禁止全盘扫描。
- **U4_EPISODE_BINDING_AUDIT.csv**：只记录能够被 schedule + 原始运行日志绑定的 Episode/task/seed/slot/reward/stop reason/env identity；未知必须 NA。若无逐 Episode 行，就明确报告“无可恢复的逐 Episode 绑定”，不要伪造 16 行。
- **REWARD_PIPELINE_BOUNDARY.md**：列出 reward 来源、聚合路径、现有 Verifier receipt、缺失环节和能/不能排除的故障。
- **MINIMAL_FALSIFIABLE_FOLLOWUP.md**：只提出未来可证伪的最小实验/记录协议，不执行；说明怎样区分任务难度、采样随机性、环境/Verifier 故障和模型策略变化。

只有主任务没有覆盖这些证据链时才要求补充，不要为多交文件而重复写报告。历史资产缺失时，保留可复现的缺失证据记录，不能用新模型运行填补。

### 9.3 根因结论再转成开题论证

在上游原因调查完成前，题目暂时保持原题，内部科学问题只是候选：

**“在缺乏可用逐步参考答案、终局奖励缺乏组内区分度的长程交互任务中，如何从可核验的局部反馈中估计动作贡献及其不确定性，并在证据不足时约束或拒绝 Turn–Token 级策略更新？”**

它成立仍依赖三项论证：
- 真实任务里奖励同质化是否普遍且确实限制有效训练信号；
- 可见中间反馈是否包含终局奖励以外、可靠且可识别的任务信息；
- 候选方法是否比简单过程奖励和已有强基线更可靠，而不只是制造非零 Advantage。

开题时把“已确证的乘法保零点”与“待验证的独立局部信号是否可靠”分开写。

## 10. 可直接发给新账号的首条指令

请先完整阅读这份交接文档及其中的 Task40、Task35、Task102、Task117、Task43 链接。不要从头重复解释 Episode Advantage 为零如何传导到 Turn/Token；这一点已有证据。当前 P0 是继续完成 Task43 上游根因审计，确认 U4 实际任务身份、逐 Episode reward、采样/环境/Verifier/Reward 证据链，解释为什么任务组奖励同质化，并严格区分确定事实与 UNKNOWN。先检查 Issue #43 是否已有 Codex 新交付，再逐项验收；缺少证据时要求只读补充文档，不得猜测或启动任何新实验。完成原因分析后，再协助我将结论整理成给汪老师讨论的两页问题论证，并据此完善硕士开题报告。
