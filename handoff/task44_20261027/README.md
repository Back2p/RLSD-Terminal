# Task44 历史现象与原因分析

2026-10-27。Issue45；基于已接受事实基线301d49c及恢复评论6438155214。状态：`DELIVERED_FOR_REVIEW / RCA_PARTIAL_UPSTREAM_UNKNOWN`。

**确定的是学习信号覆盖缺口及当前乘法保零条件；U4的唯一上游根因尚未识别。** 本轮补入旧Formal v1多seed零优势代理记录与U4四题的N20历史成功参考；它们扩展现象范围，仍不能构成更新导致崩溃或方法收益的因果证明。

起点仍是v12的10/16奖励全同组、24/64非零Episode优势和实际3次更新。新增历史证据扩展了观测范围，监督信息核对也表明“无逐步最优标签”不能等同“无可用监督”。

优先阅读：

1. [现象与原因摘要](PHENOMENA_AND_ROOTCAUSE_BRIEF.md)：给导师阅读的主要结果与边界。
2. [竞争性根因表](ROOT_CAUSE_HYPOTHESIS_TABLE.md)：支持、反证、混杂、最小区分观测。
3. [三页开题证据讨论稿](THESIS_EVIDENCE_MAP.md)：哪些能陈述、哪些只能作为待验证问题。
4. [一页主要现象总览](PHENOMENA_OVERVIEW.md)、[训练信号分析](TRAIN_SIGNAL_AND_REWARD_ANALYSIS.md)、[失败与因果矩阵](FAILURE_AND_CAUSALITY_MATRIX.md)。
5. [周会逐页审查](WEEKLY_PPT_REVIEW.md)、[初步备忘录核验](PHENOMENON_MEMO_CROSSCHECK.md)、[监督信息对照](SUPERVISION_SOURCE_COMPARISON.md)。
6. [数据指南与来源冲突](DATA_GUIDE_AND_LIMITATIONS.md)、[论断账本](CITATION_AND_CLAIM_LEDGER.csv)、[核验记录](VALIDATION.md)。

可复算主表：[EXPERIMENT_CATALOG.csv](EXPERIMENT_CATALOG.csv)有50条不同层次登记；[MODEL_RESULT_MATRIX.csv](MODEL_RESULT_MATRIX.csv)有680行：DEV40的12种模型/包装器×40行、旧N20的5条件×40行。不跨池join，Task16/Formal v1另列聚合证据；50条不等于50个独立模型/实验。

其他表：MODEL_TASK_SUMMARY.csv（220行）、PAIRED_MODEL_COMPARISONS.csv（76组）、TRAIN_SIGNAL_COVERAGE.csv、FORMAL_V1_UPDATE_SIGNAL_PROXY.csv、FORMAL_V1_RUN_SUMMARY.csv、FORMAL_V1_TASK_RESULTS.csv、TASK16_TASK_SUMMARY.csv、U4_HISTORICAL_TASK_REFERENCE.csv、MODEL_FIELD_AVAILABILITY.csv。原Task102十五组配对均复核。

来源定义：VERIFIED是窄事实/记录；PARTIAL是有限支持；UNKNOWN是不可识别。Formal v1的322/800是原解析器定义的近零优势组代理，v12的10/16是直接reward全同；两者不合并为一个发生率。104条DEV失败的事件分类不是根因标签。缺失字段保留NOT_RECORDED，不填0。

对开题的新增限制：当前已有合法TRAIN guideline和认证SFT轨迹，不能把无逐步最优标签等同于无监督；当前有数学条件与多seed旁证，仍未量化能力损失或证明一般长程交互的普适程度。十五页汇报中6943逐题“4次parser”缺Step3来源支持，未填入数据表；主要分数和总18次事件仍成立。

本轮仅写本目录，旧基线/报告/PPT/开题V1保留原字节。不访问服务器、Task39隔离资产、隐藏答案或用户私人附件全文，不运行GPU、模型/API、训练、SFT/merge、rollout、环境、Verifier、新评估或Claim。Issue44独立管理；Task39只引用已接受非隔离汇总。

复算：`python3 scripts/analyze.py`（Python3.10+标准库，离线）。来源归档由`scripts/prepare_sources.py`准备；日常复算直接使用包内既有证据，不需联网或访问原服务器。

最终12项CPU数据合同/负控检查通过（P0里程碑为原10项）；原34/34及历史模型测试没有重跑。交付覆盖本任务要求的主要历史路线，不声称穷尽所有旧attempt或已找到唯一根因。Issue45保持开放等待审查；本交付不触发新实验或自动修改开题V1。
