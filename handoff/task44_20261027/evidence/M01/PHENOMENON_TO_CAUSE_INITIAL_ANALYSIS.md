# 硕士开题 P0｜历史现象与原因分析的初步研究备忘录

日期：2026-10-27。性质：ChatGPT 基于已归档历史证据的**初步独立综合**，非 Codex 新实验交付，非最终根因裁决。研究问题和方法创新均未定稿。
项目事实基线：commit 301d49c2ce5c1d298b689249ae351a39e3ab5e55；Task44 Issue #45 已获用户恢复指令，本备忘录不替代其综合交付；阿里实验项目 Issue #44 单独管理。

## 1. 应该准确描述的现象是什么

在 Task117 v12 的 outcome-GRPO 训练中，每批4个不同任务组、每组4条Episode轨迹，二元终局奖励对相当一部分同任务组未产生组内区分度，造成该组各Episode相对优势为0；当前乘法式 Hindsight Turn 和 RLSD Action-token 重权不能从这些0构造独立的非零策略优势。U4还因全零优势门禁未完成第4次更新。

| 批次 | reward=1 /16 | 组内奖励混合组 /4 | 全成功组 /4 | 全失败组 /4 | 非零Episode Advantage /16 | 实际optimizer更新 |
|---|---:|---:|---:|---:|---:|---:|
| U1 | 11 | 1 | 2 | 1 | 4 | 1 |
| U2 | 11 | 2 | 2 | 0 | 8 | 1 |
| U3 | 9 | 3 | 1 | 0 | 12 | 1 |
| U4 | 0 | 0 | 0 | 4 | 0 | 0 |
| 合计 | 31/64（其中前三批31/48） | 6/16 | 5/16 | 5/16 | 24/64 | 3 |

该表中的16组是任务×批次组，涉及10道不同任务；不是16个独立任务。U1–U3已完成更新的Episode非零优势为24/48。U4虽有101个合法数值Turn Credit，却没有非零Turn Advantage；这是数值格式与Actor策略学习方向分离的真实案例。全同组既可能是全部成功，也可能是全部失败。

**重要纠错：不能称训练信号在U1→U4单调减少。** 混合组1→2→3→0，是非单调的任务/批次混合观察；U4是极端失败批次，不足以直接推断训练参数更新使整个策略能力发生单调崩溃。

来源：Task43 [两页证据](https://github.com/Back2p/RLSD-Terminal/blob/90dddff0a0a93fd66952ee8e36c60da0e4a37e9c/handoff/task43_20261027/THESIS_ROOT_CAUSE_2PAGES.md)、[根因裁决](https://github.com/Back2p/RLSD-Terminal/blob/90dddff0a0a93fd66952ee8e36c60da0e4a37e9c/handoff/task43_20261027/ROOT_CAUSE_VERDICT.md)、Task35/40信号审计及对齐基线。

## 2. 根因分析：必须区分上游结果和下游保零机制

| 层次 / 竞争解释 | 当前支持事实 | 反证与限制 | 当前裁决与最省成本的后续区分证据 |
|---|---|---|---|
| 任务难度与轮转 | 固定schedule每批前进2题，U4有2个首次出现任务 | 另2题已在U3出现且分别由1/4、2/4降至0/4 | 轮转事实CONFIRMED，难度贡献UNKNOWN；只读核对冻结任务族/历史相同任务表现，不能用新任务解释整个U4 |
| 采样方差、G=4与轨迹相关性 | 二元结果、小组每任务4轨迹，极端成功率下全同组具有可观概率 | 当前相同任务跨批样本少；独立同分布与独立seed未逐请求验证 | UNKNOWN；按同一任务重复批次、采样seed/生成参数和已有指纹做有限分析；将统计示意与经验概率分开 |
| 参数更新导致策略退化 | U3→U4部分重复题结果下降，U4发生在3次更新之后 | U1–U3也有重复题改善，且缺同task、同seed、同环境的更新前后反事实 | UNKNOWN；原始已有日志可补的先查；新的受控前后对照只能未来独立授权 |
| 解析/长度/动作协议 | U4两样本无journal；Step3 DEV R4存在18次长度/解析生成事件 | U4的14条有命令journal，缺journal≠parser失败；DEV事件不能用于证明TRAIN U4根因 | UNKNOWN；逐Episode生成finish/parser与工具执行绑定若未持久化则不可追补 |
| 环境reset/SIF/Verifier判分异常 | 16个reward.txt均有可读数值0，环境链路可能产生失败判分 | wrapper缺reward会raise，聚合与逐文件数值吻合；未找回终态和verifier receipt | 聚合错读/缺值默认0这一具体解释不支持；Verifier逻辑异常仍UNKNOWN。查合法历史receipt，不读取隐藏答案 |
| GRPO组内相对优势 | 终局奖励全同则分子0；保存的优势与该条件一致 | 这是任何outcome组相对方法的结构条件，不是多轮特有的上游原因 | CONDITIONAL_MECHANISM_CONFIRMED，不能拿它回答为何奖励本身全失败 |
| 当前Hindsight/RLSD的乘法传播 | Turn=Episode×[0.5,1.5]；Token再乘[0.9,1.1]；局部评分非零也不能填补Episode优势零点 | 除政策梯度项，真实目标还可有KL；这不是所有RL方法的边界 | 本地实现零点结构CONFIRMED，不能写成“总gradient必为0” |
| 局部反馈是否存在可靠独立方向 | 有Critic数值、命令身份与部分元数据 | 缺模型可见Observation/stdout/stderr、最终状态、独立Verifier receipt、贡献标签 | UNKNOWN；不能把exit0、score非零或有评分理由视为任务进展真值 |

来源：[Task43 U4上游排查树](https://github.com/Back2p/RLSD-Terminal/blob/90dddff0a0a93fd66952ee8e36c60da0e4a37e9c/handoff/task43_20261027/U4_UPSTREAM_RCA.md)、[Task40因果证据矩阵](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/CAUSAL_EVIDENCE_MATRIX.md)。

## 3. DEV40模型失败差异：是第二条证据线，不是U4的因果续篇

项目已记录同一反复观察的DEV40池：M0 20/40、M2 9/40、M3 24/40、扩展SFT 28/40、Step3 28/40、Flash31/40、V4Pro36/40；Task96 Hindsight-only仅8/40。Step3与扩展SFT总分相同而互有8槽仅自身成功，说明模型行为分布有差异；不能归因于Hindsight+RLSD净增益，旧v12 R0严格同一性未证。历史Formal v1中直接RLSD未支持正收益、Task16小pilot组合仅比Hindsight多2/48，也要求我们重视不稳定性与池差异。

Task102报告240个六模型×40槽位中104条失败，含parser事件45条、其余reward0记录59条；这些是记录分组，不是104个因果诊断。10道DEV任务多为文件、配置、日志、精确输出合同的操作，不能因任务含多轮就直接宣布代表一般长程智能体。例：yq→sed的恢复链、Markdown尾随空白的原文/文件名/行号保留、CSV日期与manifest输出顺序等提供候选行为差异，但缺完整观察/终态/Verifier失败断言，无从断定Credit分配是原因。

来源：[Task102补充任务与失败机制分析](https://github.com/Back2p/RLSD-Terminal/blob/65b33de67336c3e21f1975cc3f12689558966fb8/handoff/task102/TASK102_FAILURE_MECHANISM_ANALYSIS.md)、10/26十五页HTML汇报来源归档、[历史实验身份目录](https://github.com/Back2p/RLSD-Terminal/blob/12618360d0d486ba5592cfd85b71f9891513fd83/handoff/chatgpt_codex_alignment_20261027/EXPERIMENT_REGISTER.md)。

## 4. 开题研究问题是否真实、重要、一般：当前裁决

| 论证标准 | 已有可陈述证据 | 不能提前声称 |
|---|---|---|
| 真实存在 | 此次v12发生10/16奖励全同组，U4逐行零奖励、局部乘法信号零点已证 | 不是首次发现GRPO全同奖励结构性局限 |
| 有研究价值 | U4门禁前没有第4次更新，现有信用评分未救回该批Actor优势；多轮任务完成依赖多步动作/终局验证 | 尚未证明增加局部信号一定有用，或该瓶颈是DEV低分主要原因 |
| 通用性与可迁移 | 条件性数学机制适用于相同组比较结构；任务间结果存在明显异质性 | 尚未有跨环境、采样G、训练seed、任务难度的同口径统计；没有数学vsTerminal匹配对照 |

可用于讨论、尚未定稿的核心问题：**在终局二元奖励且组内采样缺少相对区分度的多轮交互任务中，信号不足的上游条件是什么，有限且合法的交互反馈是否足以提供可靠、可验证的额外学习方向？** 其中后半句是研究假设，不能当现有结论。

数学任务与Terminal的差异，应先分析是否有标准答案、合法特权输入、过程可验证性、动作副作用与多轮延迟；当前没有匹配条件的直接跨域实验。“数学不消失”不是事实前提。RLSD乘法重权/OPSD独立分布蒸馏/SFT示范目标等信号来源不同，但相关工作不等于本地实现可直接复现或有益。文献补审见Task40 PRIOR_WORK_BOUNDARY，当前不确定最终创新点。

## 5. 截止11月1日前最小交付与研究停止线

优先完成：①跨模型/训练历史数据表及身份可比性；②上游竞争原因表（事实、反证、缺口）；③机制零点与工程门禁的独立解释；④给导师的2–3页“观测→原因候选→尚待证据→研究问题”论证。原开题V1不因这份备忘录自动更改；不启动新的模型/Verifier/训练/评估。

如果某个根因必要字段历史未保存，标UNKNOWN并写出未来需要的独立观测，不用猜测或反复做公式审计。任何未来GPU/模型/新环境实验必须另行明确授权，并保护Task39的评估隔离与当前阿里项目独立工作流。

本稿为Supervisor初步综合，可被Codex用原始收据纠错、补充、否证，不构成最终科研裁决。