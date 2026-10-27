# Task40｜开题科学问题证据包

日期：2026-10-27（上海）。状态：**TASK40_PARTIAL_EVIDENCE_GAPS**。已交齐可完成材料；缺口是历史因果观测、部分父级实现/官方实现审计及未来验证，不能用报告补成实验结论。

先读[三页开题问题论证](THESIS_3PAGE_PROBLEM_BRIEF.md)，再读[A：信号退化](A_SIGNAL_COLLAPSE_ANALYSIS.md)、[B：失败分类](B_FAILURE_TAXONOMY.md)、[C：科学问题与验证协议](C_SCIENTIFIC_PROBLEM_ARGUMENT.md)。

三条事实：

1. 本地乘法链保留Episode优势零点；373条Turn公式复核一致。
2. U1–U3只有3次真实更新；U4有101个numeric Critic scores、0非零Turn优势、0 optimizer，不能称Critic未运行。
3. DEV40六模型240个模型槽位中104失败；其中45含parser事件、59为其他reward0记录，根因全部UNKNOWN。

三条不能宣称的因果：

1. TRAIN U4零优势导致这些DEV行为失败。
2. 低分证明信用分配是主因，或修parser即可解决全部失败。
3. 本地Hindsight/RLSD已提高泛化；历史28/40相同也不能证明无效。

核心问题是：**无参考答案、终局无区分度时，哪些可核验局部反馈足以支持可靠独立更新，何时应弃权？** 这是待验证问题，不是已证明创新。已有方法对照见[PRIOR_WORK_BOUNDARY.md](PRIOR_WORK_BOUNDARY.md)，因果链见[矩阵](CAUSAL_EVIDENCE_MATRIX.md)。

最小后续证据：合法TRAIN完整反馈与终态记录、独立credit评价、随机/错配反馈负控；身份和机制验收后再另行授权等预算未见任务实验。本轮无GPU、推理、API评分、环境、Verifier、训练或新评估，无服务器实验访问；未触碰Task39运行/隔离资产。

## 可复现输出

- [SIGNAL_COVERAGE.csv](SIGNAL_COVERAGE.csv)：12个可重建组+4个update汇总，scope不同不可相加；U4不伪造逐组reward行。
- [TASK_FAILURE_CASEBOOK.csv](TASK_FAILURE_CASEBOOK.csv)：240个模型槽位，含全部104失败；字段缺失显式UNKNOWN。
- [REPRESENTATIVE_CASES.csv](REPRESENTATIVE_CASES.csv)：5个优先失败线索+1个正控，代表动作未固定槽位，保留UNKNOWN。
- [FAILURE_CENSUS.csv](FAILURE_CENSUS.csv)、[ANALYSIS_SUMMARY.json](ANALYSIS_SUMMARY.json)、[证据索引](EVIDENCE_INDEX.md)、[验证记录](VALIDATION.md)。

`python3 handoff/task40_20261027/scripts/analyze.py`重算；`python3 -m unittest discover -s handoff/task40_20261027/tests -v`测试。均仅Python标准库。`evidence/`是按固定commit提取的只读历史输入/生产文本，不运行其中训练脚本；自己的分析只导入`scripts/analyze.py`。主文使用Obsidian兼容公式。历史来源快照原文可能引用旧目录结构，以本包索引和SOURCE_LEDGER为准。
