# 阿里项目：实验主线认知对齐与 Codex 核验请求

- 日期：2026-10-27
- 当前工作流：阿里项目 / 原有实验的持续推进、完善与交接核验
- 技术仓库：Back2p/RLSD-Terminal
- 状态：ChatGPT 当前理解 + 给 Codex 的核验问题，不是最终裁决
- 本文不属于硕士论文开题工作流，不替代论文工作流的 Issue #46

---

## 0. 工作流边界：请先确认

用户明确指出两个工作流有关联，但不是同一个项目。

### 本工作流：阿里项目

重点是继续推进和完善此前开展的整个实验项目。需要掌握原始实验目标、代码和环境实现、训练/评估历史、真实模型与环境资产、失败原因、当前阻断和安全的下一步执行顺序。

本工作流主要回答：
- 原计划的实验实际完成了什么，哪些只通过了工程门禁？
- 训练和评估资产是否可核验、身份是否匹配？
- 哪些失败已查明，哪些只知道发生了什么但不知道原因？
- 哪些实验可在原冻结协议下继续，哪些已不可恢复或需另行授权？
- 如何安全地继续原有实验，而不是重新从头做项目？

### 另一个工作流：硕士论文开题

它利用此前项目积累形成论文问题、文献定位、研究论证和开题材料。它可以引用本项目的原始实验事实，但有独立目标、交付和决策流程。

不要将 Issue #46（硕士论文认知对齐）当作本工作流的权威对齐入口。不要因为论文叙事需要而改变本项目实验目标、把假设写成事实，或提前指定某种算法为最终方案。两个工作流可以引用相同原始证据，但须分别注明用途和证据时点。

---

## 1. ChatGPT 当前对本项目的理解（待 Codex 纠正）

### 1.1 原始技术目标

项目自 2026-09-14 左右开始，将 RLSD（Self-Distilled RLVR）从单轮 reasoning/response 迁移到多轮 Terminal Agent。初始假设是在相同终局 Verifier reward 下，使用特权 Teacher 与 Student 对同一批 Student sampled Action Tokens 的 log-prob 差异进行重加权，可能改善长程交互中的信用分配。

重要工程约束包括：
- 固定 SkyRL/Terminal substrate，明确采用 GRPO；
- Observation 保留在因果上下文中，但不作为 Actor action loss 目标；
- 仅对 Student 实际采样的 Action Tokens 计算 Actor Loss；
- Teacher 的特权 guideline 不进入 Student prompt；
- 区分 Episode outcome advantage、Turn credit 和 Token reweighting；
- CPU gate、环境构建、模型加载、rollout、optimizer update、checkpoint/export 和独立评估必须分别记账。

请 Codex 用初始迁移文档、方法实现报告、冻结配置和实际代码核对这些描述，不符合生产实现的地方请直接纠正。

### 1.2 历史路线与关键结果

历史路线大致包括：Endless/SkyRL 迁移审计；Formal v1；Hindsight Turn Credit 与 hierarchical pilot；Formal v2/v2.1/v2.2/v2.3 的环境、数据池、Verifier 和 source/SIF 身份重建；Task86–98 的 SFT、GRPO 与工程修复尝试；Task117 v12；Step3 R1–R4 与 DEV40；Task35–43 的 R0、信用信号、环境身份和 U4 根因审计；当前 Task39 的新环境 A/C 配对实验准备。

交接材料记录的关键结果：
- Formal v1：GRPO 35.31%，direct RLSD 30.94%；配对差 -4.375 percentage points，95% CI [-14.375, +3.438]，不支持 direct RLSD 已提升效果。
- Task16 小样本 pilot：GRPO 37.5%，Hindsight 43.75%，Hindsight+RLSD 47.92%；仅是 gating signal。
- Task86 固定 DEV40：M0 20/40，M2 9/40，M3 24/40；不能直接解释为外部泛化。
- Task117 v12：U1–U3 三次真实 optimizer update，48 Episode、31 个 reward success；U4 的 16 个 reward 全为 0，没有第四次 optimizer update。
- Step3 R4：旧 DEV40 为 28/40；153 次 model calls，18 次达到 4096-token 上限并触发 parser failure。DEV40 已被反复观察，不应再称为干净盲测。

这些数字必须分别追溯报告、commit、Claim/receipt、模型身份和评估协议，不应拼成算法持续变好的单一曲线。

### 1.3 Task35–43 与当前实验主线

- Task35：审计 R0 来源、Episode→Turn 信号与 A3 对照；区分真实训练记录和因果推断。
- Task36：保存 R0 快照，14 文件、16,397,433,728 bytes，tree SHA 为 56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e；它不证明历史 v12 启动时读到相同字节。
- Task37–38：原 primary16 SIF 不可恢复；不得伪造恢复或用新 SIF 冒充旧环境。
- Task39：明确的新协议，使用同一保存 R0 的 A=GRPO 与 C=Hindsight+RLSD，在新重建环境中进行匹配评估；不等同于旧 primary16、旧 DEV40 或旧 SIF 协议。
- Task40/Issue #42：开题证据材料已被接受用于讨论，但有明确证据限制；它属于论文工作流的产物，不代表本实验主线已完成。
- Task41：授权的定向清理删除 Task03 step5/10 的 28 个 FSDP optimizer-state 恢复文件，失去相应恢复训练能力；不构成全盘清理授权。
- Task43：阶段性根因分析已交付，状态 RCA_PARTIAL_UPSTREAM_UNKNOWN；不能当作已查明 U4 唯一根因。

---

## 2. 当前状态基线（须按时间与来源重新核对）

以下仅是交接文件和 GitHub 记录中的状态，不代表 ChatGPT 已实时登录服务器。

### Task39

最新可见 Issue #39 记录与交接材料表明：
- A/C 两臂均由用户报告完成 3/3 optimizer updates、48 Episode、退出码 0；
- A HF export 报告有 7 个权重分片；
- C trainer global_step_3 与 export 路径 global_step_4/policy 的对应关系需 receipt 证明，不能从目录名推断；
- replacement16 中 5 个 SIF 曾通过冻结 size/SHA 核验；
- 第 6 个 SIF 构建因冻结 Ubuntu snapshot 20261026T000000Z 返回 HTTP 502/503 失败，失败 attempt 证据应保留；
- 没有新的评估 Claim、模型推理、Verifier 或 DEV64 评估；状态是 NOT_STARTED/NOT_RUN，而非 0/64；
- 原 primary16 的答案暴露事件不自动证明当前 replacement16 暴露；已有 Supervisor 记录要求保留当前 replacement16；
- 不得触碰师兄的 verl 容器。

必须区分仓库 receipt、用户报告和实时服务器核验。当前会话没有 SSH 实时快照，不能声称已核验当前服务器进程、磁盘、GPU 或 SIF。

### Task43

可读的独立分支报告：
- commit b4ae36ed62f7cc44e759355f45d5a93a9dcec1ec 增补 U4 逐 Episode reward 和上游排查；
- commit 90dddff0a0a93fd66952ee8e36c60da0e4a37e9c 保存报告和发布状态；
- U4 实际四个任务与 16 个 reward 文件已找回，16/16 数值为 0；有 14 份 command journal；
- 两个重复任务在 U3 曾有成功，U4 变为 0/4，因此“全部只是首次出现的新难题”不足以解释结果；
- 工具输出、终态、Verifier receipt、逐请求 finish/parser 与运行时 SIF 绑定仍不足以唯一归因；
- 状态仍为 RCA_PARTIAL_UPSTREAM_UNKNOWN。

不要把 Task43 重新表述成“没有报告”，也不要把阶段性报告说成已完成根因裁决。

### Issue #44 / 项目级交接

Issue #44 要求全项目时间线、实验登记、证据索引、当前状态、安全规则和交接清单。它是本工作流应维护的项目级交接任务，不应与硕士论文工作流的 Issue #46 混为一谈。

---

## 3. 请 Codex 逐项回答的核心问题

每项请提供答案、状态标签、精确证据、置信度和未解决项。不要只给总体摘要。

### A. 项目边界与目标

1. 请用自己的话区分阿里项目的原有实验主线与硕士论文开题工作流。哪些资产和报告可共享引用，哪些任务/决策/交付必须分开？
2. 本项目原始工程与实验目标是什么？请以初始迁移文档、方法实现报告、冻结协议和实际代码为依据，而不是用后来的论文动机反向改写历史目标。
3. 哪些历史目标已完成、被替代、被阻断或仍未完成？每项给状态和来源。
4. 哪些分支或 Issue 是本项目当前执行与状态核验入口？请说明分支是任务快照，不自动代表所有文件的最新状态。

### B. 实验历史与身份

5. 核对 Formal v1、v2/v2.1/v2.2/v2.3、Task86–98、Task117 v12、Step3 R1–R4、Task35–43 的关键运行状态、更新数、rollout 数、评估结果和身份限制。
6. 哪些结果有真实 optimizer update 证据？哪些只是 CPU gate、环境构建、模型加载、rollout 或格式检查？
7. Step3 R4 的 28/40 与历史扩展 SFT 的 28/40 有哪些可比性、配对和初始化身份限制？
8. Task41 的清理删除了什么、不可逆地失去什么能力、哪些资产被明确保留？

### C. Task39

9. 区分旧 primary16、replacement16、旧 SIF 协议和新重建环境协议，给出 Task39 时间线。
10. A/C 两臂当前能由哪些原始 receipt 证明？缺哪些 export/checkpoint/hash/step correspondence/机制激活证据？
11. replacement16 的冻结身份、5 个已核验 SIF、第 6 个失败 attempt 和剩余 10 项分别有什么证据？哪些只是用户同步？
12. 当前评估 Claim、GPU 进程、磁盘/RAM 和师兄 verl 容器状态是什么？无实时服务器访问则标 UNKNOWN。
13. 下一条在既有授权下允许的动作是什么？哪些操作仍需新的明确授权？本轮只回答，不执行。

### D. Task43 与证据边界

14. Task43 确认了哪些上游事实，哪些原因仍不可区分？
15. 全同 reward group、Episode advantage、Turn advantage、Token loss contribution、optimizer update 和最终能力变化是哪些不同层次？各层有什么直接证据、什么没有？
16. 哪些结论可用于描述本项目历史，哪些仍只是研究假设？

### E. 接管建议

17. 不开展新实验的前提下，当前最重要的三个待验收事项是什么？
18. 哪些事实可从 GitHub 证明，哪些依赖服务器实时状态，哪些仅来自用户报告或历史摘要？
19. ChatGPT 对本项目的理解中最重要的三处错误或遗漏是什么？请直接指出并给证据。
20. 哪些问题需要用户决策，哪些可以在现有授权下由 Codex 自主补齐文档或只读证据？

---

## 4. 回复格式与验收

请在本分支新增：
- CODEX_ALIBABA_ALIGNMENT_RESPONSE.md：逐项回答以上 20 个问题；
- SHARED_EXPERIMENT_PROJECT_BASELINE.md：修订后的本项目共同事实基线，明确范围、目标、历史状态、当前状态、证据等级和未知项；
- 如有必要，增加小型来源索引或状态差异表。

每项使用：
- 问题编号；
- 答案；
- 状态：CONFIRMED / PARTIAL / OUTDATED / UNKNOWN；
- 证据：精确路径、commit、Issue 评论或 receipt；
- 置信度：HIGH / MEDIUM / LOW；
- 未解决项；
- 对 ChatGPT 理解的修正。

完成后请在 Issue #44 回帖，提供 commit 和文件链接。

本轮只授权认知对齐、只读证据核对和文档交付。不得启动 GPU、模型/API 调用、训练、SFT、merge、rollout、环境、Verifier、评估或 SIF 构建；不得消耗或重试 Claim；不得清理资产、改变冻结协议或触碰 Task39 隔离资产。无法核验的事实必须标 UNKNOWN。完成对齐后暂停，等待 Supervisor 审阅，不自动进入下一阶段。
