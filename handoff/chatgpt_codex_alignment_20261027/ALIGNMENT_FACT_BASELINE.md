# ChatGPT—Codex 项目认知对齐：事实基线（待确认）

日期：2026-10-27  
项目：硕士论文 / RLSD-Terminal  
分支：codex/chatgpt-codex-alignment-20261027  
状态：ChatGPT 的当前理解，不是已确认的最终事实。

## 0. 对齐优先级

用户明确要求：先暂停新的论文方案、算法设计和实验分析，优先完成 ChatGPT 与 Codex 的项目认知对齐，再决定下一步。

请基于仓库、历史 Issue、已封存报告和可合法读取的已有实验状态，逐项确认/纠正本文。不要只给泛泛总结。明确哪些是原始证据、用户口述、历史报告或推断，哪些已被更新/推翻。

本文件**不授权** GPU、模型/API 调用、训练、SFT、merge、rollout、环境执行、Verifier 或任何新评估。不要修改历史 Claim、模型、轨迹、旧报告或 Task39 隔离资产。Task44（Issue #45）应在对齐后再推进。

## 1. ChatGPT 当前理解的论文目标（请纠正）

根据用户在当前聊天中的直接表述，当前主线是：从项目自身多轮 Terminal Agent 训练中观察到的激励/学习信号退化现象出发，先确认现象是否真实、发生范围、发生条件与可能原因；比较终局奖励、GRPO 组内相对优势、局部交互反馈、蒸馏监督和 SFT 等信号来源的区别；再根据原因分析判断真正值得解决的科学缺口。

当前不能预先认定最终方法一定是 Hindsight+RLSD、多粒度信用分配、OPSD、SFT 或混合算法。

核心问题候选（尚未定稿）：

> 在长程多轮交互任务中，当同组轨迹的终局奖励缺乏区分度时，有效策略学习信号在什么条件下退化？任务难度、采样、策略行为、环境/判分链路和监督来源分别起什么作用？现有交互反馈或蒸馏信号为何可能无法恢复可靠的学习方向？这个问题在多大范围的任务上成立？

用户特别关心数学/单轮任务与多轮 Agent 的差异，以及 RLSD、OPSD、密集蒸馏信号和 SFT 的信号来源与适用条件。不要把“多轮任务必然更容易信号消失”或“数学任务信号不会消失”当作前提。

必须区分：
- 同组奖励全相同，不等于“组内优势总和为零”；中心化混合奖励组也可优势和为零，但每条轨迹仍有正负信号。
- GRPO 同组 reward 全同可能导致每条 Episode 相对优势为零。
- 当前乘法式 Turn/Token 重加权不能仅靠乘法把零优势变成非零优势。
- 非零评分/权重 ≠ 非零 Actor 学习信号 ≠ 评分语义正确 ≠ 有效梯度方向 ≠ 最终能力收益。
- 真实实例、发生率、根因、普适性和方法有效性是不同证据层级。

## 2. 历史模型结果（需用原始证据复核）

| 模型/实验 | 当前记录结果 | 限制 |
|---|---:|---|
| 标准 Qwen3-8B checkpoint | 16/40=40%（Task102） | revision/身份需核对，不自动等同 Task20 raw Qwen3 |
| M0 | 20/40=50% | Task83 merged-SFT 初始化，不是原始预训练 Qwen3 |
| M2 | 9/40=22.5% | 在 M0 上追加 Terminal SFT |
| M3 | 24/40=60% | M2 后 GRPO 5U/80 rollouts |
| Task88 | 15/40=37.5% | M0 直接 GRPO 20U/320 rollouts，预算不匹配 |
| Task89 | 17/40=42.5% | 从 M3 低 LR 增训 5U；较 M3 少 7 槽 |
| Task96 Hindsight-only | 8/40=20% | 有效配置的真实负面结果，不是对所有 Hindsight 的普遍否定 |
| 历史扩展 SFT | 28/40=70% | 后处理候选；身份、manifest、协议需核实 |
| Task117 v12 Step3 R4 | 28/40=70% | 与扩展 SFT 同分，但同初始化身份未证明 |
| DeepSeek Flash | 31/40=77.5% | Task102 固定 DEV40 对照 |
| DeepSeek V4 Pro | 36/40=90% | Task102 固定 DEV40 对照 |
| Task98 expanded SFT→GRPO | 未评估 | 不能写成 0/40 或算法负结果 |

Task18/19 的 10/20 三页 PPT 是当周阶段汇报，重点为 M0/M2/M3、Task88/89/96 和 Task98；不是 10/26 的 15 页组会 PPT。

用户已在本聊天上传 10/26 的 15 页组会 PPT 联系表和逐页讲解逐字稿。该稿涉及 Step3/扩展 SFT/Flash/Pro 总分、逐任务差异、代表动作中的产物/格式偏差、v12 训练前三次更新及 U4 全零问题。**目前未确认这份 15 页 PPT 原件和逐字稿已入 GitHub**；请查证路径、commit、hash，不要虚构。

Task102（Issue #22，commit c9c0c8bc9d67476996a6c8938261ea0c62c42663）含固定 DEV40 多模型结果和任务级案例。但部分材料缺完整 prompt、terminal observation、stdout/stderr、最终文件和 Verifier failure assertion。代表 Action 是局部证据，不自动等于槽位失败根因。

## 3. Step3 / Task117 v12 当前理解（需核验）

- 计划 5 次更新，实际前三次；48 个 TRAIN episodes 中 31 个 reward 成功。
- U1/U2/U3/U4 每批成功数 11/16、11/16、9/16、0/16。
- Task43 找回 U4 的 16 个逐 Episode reward 文件，全部为 0；U4 无第 4 次 optimizer update。
- Task35 汇总前三批：24/48 Episode advantage 非零；118/272 Turn advantage 非零；199,929/430,085 Action tokens 处于非零 Turn advantage（46.49%）。
- 64/64 Critic 输出 parse-valid、无 fallback，只证明格式有效，不证明语义正确。
- U4 虽有 101 条数值 Turn Credit，但 Episode Advantage 全零，当前乘法式 Turn Advantage 仍全零。
- RLSD 有非恒等变化记录，但缺逐 Token 权重与一致全局分子/分母。U2 effective-change ratio 32.49% 与 Turn-level active-token share 29.97% 不一致，原因未知。
- Task43 找回四个真实任务与 16 条 reward；两道重复任务从 U3 的 1/4、2/4 变为 U4 的 0/4、0/4。缺完整工具反馈、终态和 Verifier receipt，根因仍为 RCA_PARTIAL_UPSTREAM_UNKNOWN。
- Step3 R4 固定 DEV40 为 28/40，153 次 model calls，18 次在 4096-token ceiling 触发 length/parser failure。18 是生成事件，不是 18 个失败槽；部分 Episode 后续恢复。
- Step3 与历史扩展 SFT 的逐槽统计：共同成功20、Step3-only 8、Expanded-SFT-only 8、共同失败4。两者 R0 字节级同一性未证明，不能声称 Hindsight+RLSD 净收益。
- Task36 保存的当前 R0 快照 tree SHA：56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e；不能反向证明 v12 启动时读取的字节一致。Task115 不能未经证据称为已完成的标准 SFT。

## 4. 最近可读记录中的任务状态（不是实时服务器状态）

- Task35（Issue #35）：已结案，诊断 commit 28a168928d43ac1016c4a8906942a50810c0ed04。
- Task36（Issue #36）：已结案，保存 R0 快照；证明当前快照身份，不证明旧 v12 启动字节。
- 原 Task37：旧 SIF 无法恢复，NOT_RUN/NO CLAIM；不是 0/64，不能用重建 SIF 冒充原 SIF。
- Task39（Issue #39）：新协议，A=GRPO 与 C=Hindsight+RLSD 从同一保存 R0 出发，目标为新的 16-task×4-slot 环境池配对评估，不等同旧 DEV40/Task37。Issue #41 最后可读结案记录称 A 臂完成 3/3 updates、48 episodes、7-shard HF export；C Claim 已消费并启动，但当时只观察到初始 generate，尚无 optimizer update 证据。之后 Issue #39 记录服务器/SSH 中断与 SIF 构建问题。当前状态必须刷新。
- Task39 有独立池、SIF 身份、one-shot Claim、资源和盲性约束。对齐和 Task44 不得干扰其隔离资产或拿旧 DEV40 代替主评估。
- Task40 为磁盘审计；Task41 报告删除 Task03 已结束 run 的 28 个 FSDP optimizer-state 文件，净释放约 196.6GB，保留 HF exports 与必要证据；之后记录显示 Task39 C 开始。旧资源快照不代表当前可用空间。
- Task43（Issue #43）：根因报告 commit b4ae36ed62f7cc44e759355f45d5a93a9dcec1ec，状态 RCA_PARTIAL_UPSTREAM_UNKNOWN；Issue 曾 open 且未正式回帖。
- Task44（Issue #45）：ChatGPT 于 10/27 创建的只读历史实验综合任务，不能把 Issue 创建当作分析完成。

以上来自最近可读 GitHub 评论，不是服务器实时核验。请给出当前可信状态和时间戳；不能访问服务器就写 UNKNOWN。

## 5. 主要来源索引

- Task18 周会统计：commit 0491576503d16cf1c929a5d9245fc7c4d0cf6ea5
- Task19 10/20 三页 PPT：commit 69248480c515e71373aebf2ede214ce194b76c18
- Task102 模型能力差距：commit c9c0c8bc9d67476996a6c8938261ea0c62c42663，Issue #22
- Step3 R4：docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md，commit f694c604f30d70866f85400df57b33d5e3a2528e
- Task35：commit 28a168928d43ac1016c4a8906942a50810c0ed04
- Task36：commit e2b62e0fdcd17e08cd74c589264f90cf2a87b035
- Task40 开题证据包：commit e0ad2a1
- Task43 根因分析：commit b4ae36ed62f7cc44e759355f45d5a93a9dcec1ec
- Task39：Issue #39 和分支 codex/task39-paired-eval-20261027
- Task44：Issue #45

## 6. 对齐完成标准

Codex 请逐项回答配套的 ALIGNMENT_QUESTIONS.md。每项必须给：答案、状态（CONFIRMED/PARTIAL/OUTDATED/UNKNOWN）、证据路径+commit/Issue 评论、置信度、仍缺信息。不要只回复“整体正确”。

交付应是纠错后的共同事实基线和明确未知项清单。不要在这一步给最终创新点、最终算法方案或新实验授权建议。