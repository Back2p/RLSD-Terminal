# Task44 历史现象与原因分析

2026-10-27。Issue45；基于已接受事实基线301d49c及恢复评论6438155214。状态：`P0_ANALYSIS_DELIVERED / HISTORICAL_SYNTHESIS_IN_PROGRESS`。

**确定的是学习信号覆盖缺口及当前乘法保零条件；U4的唯一上游根因尚未识别。** 本轮补入旧Formal v1多seed零优势代理记录与U4四题的N20历史成功参考；它们扩展现象范围，仍不能构成更新导致崩溃或方法收益的因果证明。

优先阅读：

1. [现象与原因摘要](PHENOMENA_AND_ROOTCAUSE_BRIEF.md)：给导师阅读的主要结果与边界。
2. [竞争性根因表](ROOT_CAUSE_HYPOTHESIS_TABLE.md)：支持、反证、混杂、最小区分观测。
3. [三页开题证据讨论稿](THESIS_EVIDENCE_MAP.md)：哪些能陈述、哪些只能作为待验证问题。

已生成的可复算表：EXPERIMENT_CATALOG.csv、MODEL_RESULT_MATRIX.csv、MODEL_TASK_SUMMARY.csv、PAIRED_MODEL_COMPARISONS.csv、TRAIN_SIGNAL_COVERAGE.csv、FORMAL_V1_UPDATE_SIGNAL_PROXY.csv、FORMAL_V1_RUN_SUMMARY.csv、FORMAL_V1_TASK_RESULTS.csv、U4_HISTORICAL_TASK_REFERENCE.csv。主矩阵680行：DEV40的12种模型/包装器×40行、旧N20的5条件×40行；不跨池join，Task16/Formal v1另列聚合证据。

来源定义：VERIFIED是窄事实/记录；PARTIAL是有限支持；UNKNOWN是不可识别。Formal v1的322/800是原解析器定义的近零优势组代理，v12的10/16是直接reward全同；两者不合并为一个发生率。104条DEV失败的事件分类不是根因标签。缺失字段保留NOT_RECORDED，不填0。

本轮仅写本目录，旧基线/报告/PPT/开题V1保留原字节。不访问服务器、Task39隔离资产、隐藏答案或用户私人附件全文，不运行GPU、模型/API、训练、SFT/merge、rollout、环境、Verifier、新评估或Claim。Issue44独立管理；Task39只引用已接受非隔离汇总。

复算：`python3 scripts/analyze.py`（Python3.10+标准库，离线）。来源归档由`scripts/prepare_sources.py`准备；日常复算直接使用包内既有证据，不需联网或访问原服务器。
