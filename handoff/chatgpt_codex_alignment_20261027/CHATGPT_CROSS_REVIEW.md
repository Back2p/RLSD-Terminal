# ChatGPT 对 Codex 对齐交付的交叉审查

日期：2026-10-27  
审查对象：commit `12618360d0d486ba5592cfd85b71f9891513fd83` 中的 `CODEX_ALIGNMENT_RESPONSE.md`、`SHARED_FACT_BASELINE_REVISED.md`，并参照 `TASK_REGISTER.md`、`EXPERIMENT_REGISTER.md`、`EVIDENCE_INDEX.md`、`VALIDATION.md` 及 Issue #39/#43/#44/#46 的相关记录。  
审查分支：`codex/chatgpt-cross-review-20261027`  
结论：**SUBSTANTIALLY_ACCEPTED_WITH_STATUS_EVIDENCE_CLARIFICATION / ALIGNMENT_NOT_YET_FINAL**

## 1. 总体结论

Codex 的 26 项回复确实逐项回答了原问题，给出单一状态、证据入口、置信度、未知项和对旧基线的修正。修订后的事实基线显著改善了项目认知：它区分了历史报告、原始/派生统计、用户报告、本轮服务器只读收据和推断；没有把文件校验 34/34 夸大成算法正确性、模型效果或泛化证明。

我接受这两份文件作为**当前工作基线的主要候选版本**。但不把它们称为“双方已最终对齐”，原因是：一个较新的 Task39 资源状态摘要与其机器可读证据存在不一致，需在共享基线中明确修正；此外，若干重要事实仍有清晰标注的 UNKNOWN/PARTIAL，不能因总体审查通过而自动升级。

本次只是 GitHub 文档与历史收据交叉审查；没有运行训练、模型、API、GPU、环境、Verifier 或评估，也没有重新执行 Codex 报告的 34/34 验证脚本。

## 2. 已接受的核心事实

### 2.1 研究工作流边界正确

- Issue #46 是硕士论文/开题工作流的事实对齐。
- Issue #44 是阿里实验项目自身的目标、执行、资产和状态对齐。
- Issue #45 / Task44 是论文侧的历史实验综合，当前仍暂停等待本次交叉审查。
- 三者可共享实验报告和收据，但论文研究解释不能覆盖原实验项目目标，开题对齐也不等于授权任何实验动作。

依据：Issue #46 评论 6437056453、6437249008；Issue #44 评论 6437055829、6437427636；修订基线 §0、§8。

### 2.2 历史模型成绩的主要边界正确

- M0 20/40、M2 9/40、M3 24/40、Task88 15/40、Task89 17/40、Task90 与 M3 同为 24/40、Task96 Hindsight-only 8/40，均是固定 DEV40 历史结果；DEV40 已反复观察，不能当成独立盲测。
- 历史扩展 SFT 和 Step3 R4 都是 28/40，但不是已证明的同初始化因果对照；同槽配对是共同成功20、Step3-only8、SFT-only8、共同失败4。
- Flash 31/40、V4 Pro 36/40、标准 Qwen3 checkpoint 16/40 应与各自模型身份/端点版本限制一起引用；不能将标准 checkpoint 直接称为经完整身份验收的 raw pretrained base。
- Task98 是 NOT_EVALUATED，不是 0/40。
- Task16 是另一独立小型评估池，不能与 DEV40 混排。
- 10/20 的三页 PPT 与 10/26 的十五页本地 HTML 汇报是两份不同资产；当前未证明存在 10/26 的 PPTX，也未证明用户上传的联系表/讲稿与本地文件逐字节相同。

依据：`EXPERIMENT_REGISTER.md`、`TASK_REGISTER.md`、`SHARED_FACT_BASELINE_REVISED.md` §4、§6；Task102 版本及 Step3 R4 来源。

### 2.3 Step3 / v12 训练信号结论的边界正确

- U1–U4 的四批奖励成功数是 11/16、11/16、9/16、0/16；前三批完成3次更新，U4 的16条 reward 文件全部为0，没有第4次更新。
- 16个 task×batch 组中，6组混合、5组全成功、5组全失败，即10/16组缺少组内终局奖励区分度；这是本次运行的描述性统计，不是跨任务/跨训练种子的普遍发生率。
- U4 的101条数值 Turn Credit 不能生成独立 Actor 学习方向，因为当前 Turn/Token 机制乘以已有 Episode Advantage；当 Episode Advantage 为零时仍为零。
- 非零 Critic/Teacher 分数或重加权不证明语义正确、梯度有用或任务能力收益。
- 不能由 U4 全零直接断定模型能力崩溃、任务突然变难、环境/判分异常或局部信用分配错误中的任一种。Task43 状态仍为 `RCA_PARTIAL_UPSTREAM_UNKNOWN`。
- “组内优势之和为零”“每条 Episode Advantage 为零”“Turn Advantage 为零”“Actor policy 项为零”“总 gradient 为零”“optimizer 未更新”和“能力下降”是不同命题，不可互相替代。

依据：Task35 commit `28a1689...`；Task43 commits `90dddff...` / `b4ae36e...`；Issue #43 评论 6436695018；修订基线 §2–3。

### 2.4 Task115 / Task121 的区分修正正确

Task115 确实发生了 SFT 训练并保存 adapter；原执行合同的完成收据校验失败。Task120 的 one-shot 评估合同失败，Task121 只接受 posthoc 28/40 数据。必须分别陈述训练发生、原合同完成与事后数据接受，不能将它们合成同一种成功/失败状态。

### 2.5 Task39 的训练完成与正式评估状态区分正确

Task39 A/C 两臂各有3次更新、48个 TRAIN Episode、exit 0 和 7-shard/399-key HF 索引的证据。训练 reward（A 28/48、C 37/48）不是正式方法效果评估。导出路径中的 `global_step_4` 有源码/保存流程解释，但完整模型权重分片的字节级/逐参数验收仍是 PARTIAL。正式新池配对评估仍为 `NOT_EVALUATED`，没有评估 Claim。

原 Task37 的 SIF 字节不可恢复、旧协议 NOT_RUN，不可用重建 SIF 冒充旧协议；当前 replacement16 与旧 primary16 不能混称。

依据：Issue #39 评论 6431151415、6431705375、6435124386；Issue #44 评论 6437427636；`evidence/SERVER_READ_ONLY_METADATA.json`。

## 3. 必须在共享基线中修正的状态证据矛盾

### 问题：较新的 Task39 实时资源快照不能证明 GPU 当前空闲

Codex 的 Issue #46 答复记录了一份 2026-10-27 16:06:44 +08:00 的快照，称该时点 GPU compute-app 查询为空。这个结论仅对该时点及其查询范围有效。

随后 Issue #44 对齐交付引用的 `evidence/SERVER_READ_ONLY_METADATA.json`，观测时间为 **2026-10-27 08:30:19 UTC（16:30:19 +08:00）**。该 JSON 中：
- `gpu.unknown = "TimeoutExpired"`
- `compute_apps.unknown = "TimeoutExpired"`

但 Issue #44 评论 6437427636 的摘要文字称“八卡0MiB、无 compute apps”。这与其机器可读 JSON 中的 timeout 状态不一致。按证据优先级，不能用摘要文字覆盖 JSON 的 UNKNOWN。

**修正要求：**
1. 保留 16:06:44 的快照为历史时点事实。
2. 对 16:30:19 的 GPU 利用率/显存/compute-app 状态标为 UNKNOWN（查询超时），除非存在同一时间戳、可验证的独立原始回执。
3. 不据此推断 Task39 仍在运行；训练 Claim exit0、匹配用户进程/tmux 为空，与 GPU 全局状态是不同观测范围。
4. 不据旧资源快照作新的训练或评估授权；未来任何实验都须按既有协议重新经过实时门禁和用户授权。
5. 在 `SHARED_FACT_BASELINE_REVISED.md` 或后续权威状态文件中登记该差异，避免“GPU空闲”成为不受证据支持的当前结论。

证据：Issue #44 评论 [6437427636](https://github.com/Back2p/RLSD-Terminal/issues/44#issuecomment-6437427636)；同提交的 [SERVER_READ_ONLY_METADATA.json](https://github.com/Back2p/RLSD-Terminal/blob/2b5ad759a9d845077d90d748ddc0731b8e022777/handoff/alibaba_project_alignment_20261027/evidence/SERVER_READ_ONLY_METADATA.json)；Issue #46 答复 §A4/§A6。

这是一个**状态证据口径修正**，不推翻 Task39 两臂已完成训练的证据，也不改变正式评估尚无结果的结论。

## 4. 其他保留项（不是本轮对齐失败，但不能被抹平）

1. **34/34 文件一致性检查：** 这是 Codex 报告的仓库内部验证结果。本审查没有在原服务器/本地代码环境重跑该脚本；它支持文件、引用、计数的内部一致性，不证明所有历史模型/运行事实已独立复现。
2. **Task39 最终模型验收：** 更新计数和 exit0 有证据；完整权重分片 hash/逐参数 checkpoint-export 对应、正式 closeout 仍 PARTIAL。
3. **Task39 新池：** 当前可见证据为5个成功 SIF receipt；#6 的失败日志有8处503、0处502；其余10项无成功 receipt。没有本轮 snapshot 健康探测，服务现在是否恢复 UNKNOWN。正式评估没有开始。
4. **U4 根因：** 16个奖励、四个任务和14份 journal 已恢复；完整模型可见 feedback、stdout/stderr、终态、reset/SIF绑定和 Verifier receipt 仍缺。
5. **局部信用信号的可靠性：** 当前没有独立证据证明局部评分准确判断真实动作贡献，也没有证明某种新方法带来独立策略收益。
6. **数学/单轮 vs 多轮 Terminal 的直接比较：** 当前没有控制模型、奖励、G、采样、预算和 Teacher 信息后的匹配比较；不能把“数学任务不消失”当作前提。
7. **导师原话与 IRSD：** 没有完整原始师生聊天逐字记录；“IRSD”论文身份尚未明确。不得用记忆或猜测补成引用。
8. **两条工作流：** Issue #44 的阿里实验项目对齐与 Issue #46 的硕士开题对齐分别管理。Issue #44 的项目主包尚有独立交付范围；它不是论文 Task44 / Issue #45。

## 5. 对齐状态建议

- `CODEX_RESPONSE_REVIEW`: PASS — 26项回复结构完整，主要结论和证据边界合理。
- `SHARED_BASELINE`: ACCEPTED_WITH_ONE_STATUS_CLARIFICATION — 可作为工作基线，但须修正较新 GPU 资源状态的 UNKNOWN。
- `THESIS_EXPERIMENTAL_CAUSALITY`: STILL_PARTIAL — Task43 根因、局部信号可靠性、方法收益与泛化仍未知。
- `TASK44_ISSUE45`: PAUSED — 本次交叉审查不恢复实质综合。
- `NEW_EXPERIMENTS`: NONE — 本轮没有任何新实验授权或执行。

**不应为了形式而要求 Codex 重写全部26项。** 只需在共享基线/状态记录中补上第3节的状态证据口径，并在 Issue #46 回帖确认接受本审查和剩余 UNKNOWN，双方即可将“项目事实基线”标记为工作层面对齐。研究问题最终定稿、Task44 恢复与实验方案仍须另行决定。