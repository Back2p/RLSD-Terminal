# Task43｜RLSD-Terminal 激励/奖励同质化真实根因分析（READ ONLY）

**本任务只解决一个问题**：为什么 Task117 v12 同任务采样组频繁无奖励区分度，尤其 U4 16/16 final reward=0？明确各解释是实现、采样、环境、真实策略能力还是未知；不能以“因乘法所以优势为零”的下游数学解释代替上游原因分析。

## 0. 本轮已知事实、优先级和边界
导师要求“已有实验引出真正存在且具有普遍性的研究问题；区分工程疏忽和方法解决不了的问题”。这是对 Task40 的**上游根因延伸**，不要再重复写一份泛泛开题报告。

冻结证据及只读入口：
- [Task40 A](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/A_SIGNAL_COLLAPSE_ANALYSIS.md), [SIGNAL_COVERAGE.csv](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/SIGNAL_COVERAGE.csv), [evidence索引](https://github.com/Back2p/RLSD-Terminal/blob/e0ad2a1/handoff/task40_20261027/EVIDENCE_INDEX.md)。
- [Task35 Credit 审计](https://github.com/Back2p/RLSD-Terminal/blob/codex/task35-r0-credit-a3-20261026/handoff/task35_20261026/C3_CREDIT_SIGNAL_AUDIT.md)。
- [Task117 v12 closeout](https://github.com/Back2p/RLSD-Terminal/blob/codex/task117-v12-gpu-closeout-20261025/docs/TASK117_V12_GPU_TRAINING_CLOSEOUT.md)。
- [Task39 独立且正在进行的镜像/模型/评估协议](https://github.com/Back2p/RLSD-Terminal/issues/39)，与本任务完全隔离。

已核事实：16个G=4任务组，6组混合、5组全成功、5组全失败；U1/U2/U3 组奖励模式分别 `1111 0000 1111 1101` / `1111 1111 1001 0001` / `1111 0101 0001 0101`；U4 16条聚合终局 reward=0，但缺逐Episode reward原始行、明确任务组身份；U4 Critic 16/16 valid、101个numeric scores (其中-1:81,0:19,0.5:1)、Turn Advantage全0、0次optimizer；此前三次真实optimizer完成。四批任务组并非16独立任务。
当前本地公式乘法保零点已证实，但**这不能解释U4为什么全失败**。证明“组相对优势退化”不等于证明“多轮导致失败/训练收益不足”。不要把同组全成功直接归类为训练失败；当成功是唯一合法目标时，弃权可能合理。

**授权**：只读 GitHub 历史及已授权的 Task86/Task117 v12 旧 TRAIN 运行日志、冻结任务 schedule/manifest、reward/Verifier *现成结果元数据*、已保存 Episode / Action / Observation / parser/timeout diagnostics；少量用户态CPU数据整理/检验及独立 GitHub branch/Issue回帖。只修复新建分析代码。

**硬性禁止**：任何 GPU/模型/Teacher/Critic API/环境或 Verifier 运行、终端任务回放/测试、训练更新、新rollout、创造或修改reward、修改门禁、resume/retry旧Claim、重新评估DEV40、访问Task39的任一当前/隔离任务/真值/隐藏测试/SIF/训练权重或日志、服务器大范围扫描/高I/O、接触他人进程、修改main/历史记录。不要打开隐藏 solution、task.json.truth 或发布未公开 verifier 断言。若服务器缺连接，仅用已冻结证据把可完成部分做完并说明最小缺证项；不允许为“完成任务”篡改实验或结果。

## 1. A：先解释“为什么组内奖励全同”——任务与采样因素
1. 按Task40完整准确重建U1-U3每组 `task_id/group_id`、4条reward、动作/总Turn长度/停止原因（保存记录能支持多少报多少）、是否重复任务、实际执行成功/最终成功的区别；**全成功/全失败分开计**，仅分析当前已观察Task86 TRAIN，没有task内容、隐藏判题或DEV学习。
2. 查冻结的 `TASK86_GRPO_SCHEDULE_RECOVERY03.json`（SHA256 `85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94`）与运行时trainer/rollout原始日志：确认**U4按方案应抽中、实际抽中的4个task ID**及每组4个episode的绑定、seed、slot、env/SIF身份。TASK40 U4当前缺组身份；不可从前面批次“看起来滑动窗口”推测成 VERIFIED。若原始行没保存，记录证据缺口并继续。
3. 比较U1-U3相同task在不同update之间的 reward变化；若U4有同task，可做按任务前后描述性对比。标明同任务不同随机采样、模型更新、顺序/难度和环境变更等混杂，不能直接声称三步参数更新导致退化。
4. 对所有 (G=4) 组，给出适当的统计：成功率/方差、全同组比例与既有训练数据；使用 `p^G+(1-p)^G` 仅作IID示意，展示p接近0/1时自然容易全同，不能把模型拟合当实际根因。比较“全成功5组”和“全失败5组”的**不同信息缺口**。若理论上完全相同任务无可比较的新合法价值信号，不要求它一定更新。

## 2. B：U4 全失败的上游原因——必须做一个可审计排查树
沿 `schedule → sampling/action protocol → env/reset/SIF → Verifier/Reward mapping → outcome aggregation → GRPO` 顺序检查现有资产。优先用只读meta，不额外触碰所有历史大日志。
- **Task distribution**：U4是否遇到较难/首次出现任务？4组是否因预定任务顺序分布变化？先对任务ID与分层历史成功率，再判断。
- **模型/采样变化**：R0→U1→U2→U3 的 checkpoint/optimizer更新身份，U4实际用到哪些权重；temperature、top-p、max response、finish reason、parser failure、repeated action/错误恢复的真实记录。若只有哈希没有动作文本，停止在 metadata，标UNKNOWN。
- **环境/Verifier技术问题**：task/env版本、任务Reset、SIF可读、工具返回、Verifier/Reward输出身份一致性、批量全0是否由共同环境或奖励映射故障造成；别以Critic VALID证明Verifier或环境也有效。若缺 per-Episode Verifier receipt，明确无法判定是任务真实失败还是reward pipeline error。
- **任务行为与能力**：在现有已允许的TRAIN动作/可见反馈里选择2–4个代表轨迹（若有）；区分命令不适配/路径/协议/终止/长程反馈运用，与纯工程限制。不得把 Task102 DEV40 行为片段和 U4 不匹配轨迹直接拼成同一因果样本。
- **Critic语义**：U4 101 scores的数值分布与前三批可比较，但评分不是可验证动作贡献，不得把score=-1计为“真正错误的81轮”。
每个假设必须给 `evidence_for` / `evidence_against` / `unobserved_required` / `verdict: CONFIRMED | SUPPORTED | NOT_SUPPORTED | UNKNOWN`。不要因为缺关键记录就强行选一个“主因”。

## 3. C：根因层级与开题意义裁决
将结论严格分为四层：
- **Layer0：组内同质发生的上游因素**：任务难度、组大小、策略采样、非独立性、运行故障，分别量化支持与证据空白。
- **Layer1：奖励/相对优势退化**：同组全0或全1 `A^E=0` 属标准Outcome GRPO数学机制。
- **Layer2：Credit 乘法/门禁放大局限**：Turn/Token不能从0产生新学习方向；U4硬门阻止update另属工程策略，不能误称Critic失败或数学上“所有梯度都为零”。
- **Layer3：是否真的有可学的局部信息**：受控证据尚缺，不能以101条Critic评分或returncode0证明有可靠的独立方向；提出最小**未来**记录与测试协议，无本轮新实验。
开题要求：最终交给导师的**问题陈述要能体现“已确证局限”+“尚需验证的研究假设”**；不要提前把方法新颖性、泛化或性能提升写成既成事实。

## 4. 交付与验收
新独立分支 `codex/task43-u4-reward-homogeneity-rca-20261027`（或唯一等价），仅写 `handoff/task43_20261027/`：
1. **`ROOT_CAUSE_VERDICT.md`**：首段100-200字直接回答“为什么信号消失、为什么U4 16/16失败是否查明”、区分确定/未定；有明确证据路径。
2. `U1_U4_TASK_GROUP_TIMELINE.csv`：每update×task_id×G、success pattern、非零优势、任务重复关系、status；U4未核实字段写NA，不合成4个虚假组。
3. `U4_UPSTREAM_RCA.md`：上述五类上游候选假设对照表、源码/日志/manifest的精确指针与相反证据、逐Episode能否链接与故障排除结果。
4. `SAMPLING_AND_SIGNAL_MECHANISM.md`：G4/二元终局/全同组的数学结果及任务异质性分析；强调不是多轮独有。
5. `THESIS_ROOT_CAUSE_2PAGES.md`：**给汪老师的两页中文根因分析**，第1页真实批次差异+到底发生了什么，第2页上游原因层级+哪些具有通用性+尚缺什么；每页结论句标题，Obsidian兼容$ / $$，不把猜测写成事实。
6. `EVIDENCE_INDEX.md`、纯CPU分析代码/测试（如果数据支持），描述已有日志访问范围、所缺字段和最小新实验协议建议；不能把附加实验当交付前置。
7. GitHub独立commit与本Issue回帖。**只读 / 无GPU / 无模型 / 无Verifier / 不碰Task39**，不因历史资产缺失停止其他可交付分析。记录 `RCA_COMPLETE_WITH_BOUNDARIES` 或 `RCA_PARTIAL_UPSTREAM_UNKNOWN`，不要伪称已定根因。

验收重点：不能只给乘法公式/Task40同一结论；**必须明确U4的四个任务是否已识别、是否新难题、奖励流水线是否能独立核验、模型行为/环境失效是否能区分**。如果缺证，交出不可判断的最小证据链及后续最小可证伪验证设计。报告可以得到UNKNOWN，不得为满足“根因已查明”而猜测。
