# ChatGPT—Codex 项目认知对齐：问题清单与回复模板

配套文档：ALIGNMENT_FACT_BASELINE.md  
用途：Codex 对项目事实、研究目标、状态和证据边界进行逐项确认。  
本任务只读，不授权任何模型调用、训练或评估。

## A. 项目事实与权威记录

1. 当前 canonical branch、权威项目地图和最近接受的科学决策是什么？哪些报告被更新/取代，哪些仅为补充？
2. 对事实基线第2–5节逐项更正：哪些错误、过时、遗漏或需要限定？请列差异，不要只给总评。
3. Task16、18/19、22/102、35/36/37/39/40/41/43/44 的权威交付入口、commit 和当前状态分别是什么？
4. 哪些服务器进程、训练 Claim、评估 Claim 当前仍在运行/已消费/已封存/NOT RUN/NOT EVALUATED？给出当前状态的时间戳。区分 GitHub 历史记录与实时服务器核验；不能访问服务器就明确 UNKNOWN。
5. 10/26 的 15 页组会 PPT 和逐页讲稿是否已入库？若有，提供精确路径、commit、hash；若无，说明仅为 ChatGPT 会话附件。
6. Task39 当前的 A/C 训练、SIF 构建、资源状态、Claim 状态和下一条已授权动作分别是什么？只读核对状态，不要执行或干扰 Task39。

## B. 论文目标与科学问题

7. 从历史材料看，用户最初的科学问题是什么？引用保存的导师讨论、周会稿或任务指令来源，并区分用户明确目标与 Codex 推断。
8. “多轮 Terminal Agent 的终局奖励同质化/有效学习信号退化”有哪些直接证据？发生率统计的分母是什么？跨任务、跨训练阶段证据分别是什么？当前最多能作出什么强度的结论？
9. 数学/单轮任务与多轮 Terminal Agent 的差异，现有哪些直接比较证据？哪些只是动机或假设？
10. RLSD、OPSD、SFT、GRPO、Hindsight、过程/局部反馈各自的信号来源与当前实现边界是什么？区分本项目代码/报告与论文概念。
11. “信号消失”在本项目中具体指哪些不同层次：全同 reward group、Episode Advantage 全零、Turn Advantage 全零、Token loss contribution 归零、gradient/optimizer 未更新、能力指标下降？哪些已经观察到，哪些没有？
12. 当前可稳妥陈述的研究目标是什么？哪些创新点/解法现在不能提前承诺？

## C. 历史实验与奖励/信用系数

13. 请提供完整实验目录，至少覆盖 M0/M2/M3、扩展 SFT 70%、Step3 70%、Flash 77.5%、Pro 90%、Qwen 16/40、Task16 pilot、Task88/89/90/96、Task98、v12 U1–U4。
14. 两个 70% 的初始化、数据、训练预算、评估 manifest、任务/slot 顺序、环境、Verifier、模型树 SHA 分别是什么？哪些完全相同，哪些仅同分，哪些仍 UNKNOWN？
15. 请解释本项目中“奖励系数”这一说法涉及的不同参数/公式：终局 reward、GRPO group normalization、Hindsight beta、RLSD lambda/clip、KL、loss mask、奖励映射/Verifier。列明精确配置与代码路径，不要把不同层混成一个参数。
16. U1–U4 的原始 reward、任务身份、group variance、Episode/Turn/Action-token 信号覆盖、optimizer update 证据，哪些来自原始记录，哪些是聚合派生值？
17. 哪些模型结果来自相同 40-slot DEV40，哪些来自 Task16 pilot 或新 Task39 heldout pool？各自是否被反复观察、是否盲、能否配对？不得跨池直接排名。
18. Task102 的任务级动作案例，哪些具有题面、实际 Action、环境反馈、最终文件、Verifier 断言的完整证据？哪些只能标 PARTIAL/UNKNOWN？

## D. 10/26 组会 PPT 和当前对齐材料

19. 请核查 10/26 15 页 PPT 中每个关键数字和案例的原始来源。尤其是 Step3 与 Expanded SFT 的 20/8/8/4 配对、Step3 vs Flash 的 6/9 配对、Step3 vs Pro 的额外 8 槽、18 次 length/parser events、U4 的 101 Turn Credit 与全零优势。
20. PPT 的代表 Action 中，哪些确实能证明动作文本偏差，哪些还缺环境返回/最终产物/Verifier 失败断言，不能作为已证实根因？
21. 10/20 三页 PPT 与 10/26 十五页 PPT 的范围、目的和证据版本分别是什么？不要混为同一份材料。
22. 如果 10/26 PPT 未在仓库，如何将用户提供的逐字稿和联系表作为会话来源登记，而不伪称已从 GitHub 读取？

## E. Codex 对 ChatGPT 的具体反馈

23. ChatGPT 目前最重要的三项误解是什么？
24. ChatGPT 目前漏掉的三个最重要的项目资产、实验或研究决策是什么？
25. 哪些事实你有强证据，哪些你只有用户口述/历史摘要，哪些当前完全无法核验？
26. 对齐后，ChatGPT 在继续 Task44 前必须知道的最小关键事实有哪些？

## 回复格式

请创建一份完整回复文档，例如：
handoff/chatgpt_codex_alignment_20261027/CODEX_ALIGNMENT_RESPONSE.md

每项使用以下格式：

- 问题编号：
- 答案：
- 状态：CONFIRMED / PARTIAL / OUTDATED / UNKNOWN
- 证据：精确路径、commit、Issue 评论链接或可引用的只读收据
- 置信度：HIGH / MEDIUM / LOW
- 未解决项：
- 对 ChatGPT 现有理解的修正：

如果多个问题由同一份证据支持，可以交叉引用，但不要省略问题编号。对无法访问的服务器状态请明确 UNKNOWN，不要用历史状态冒充实时状态。对不存在的文件/路径请明确说明，不要编造。

## 完成标准

- 有一份逐项回答上述问题的回复；
- 有一份修订后的共同事实基线；
- 明确当前任务运行状态、论文目标、实验历史和证据边界；
- 列出仍未知的内容与需要用户补充的最小信息；
- 本轮没有启动任何实验或修改历史科研资产；
- 在 GitHub Issue #46 回帖，给出回复文档链接和 commit。
