# Task102｜固定DEV40能力差距审计

Issue #22 交付包。范围为只读分析六模型已完成的相同40个槽位，不含任何新模型调用或评估。

文件说明：
- `TASK102_CAPABILITY_GAP_REPORT.md`：主报告、六模型总分/逐任务结果/精确配对、轨迹统计、6个优先案例、研究含义和证据等级。
- `TASK102_TASK_CASEBOOK.md`：10个任务的独立档案和重点样例。
- `TASK102_SCORE_MATRIX.csv`：逐任务成功数。
- `TASK102_PAIRED_SLOT_MATRIX.csv`：15组逐槽配对四格表。
- `TASK102_SLOT_MATRIX_40.csv`：完整40行逐槽矩阵，六模型各自的trajectory行号可回查。
- `TASK102_TASK_SPEC_ACCEPTANCE.csv`：冻结原题的任务目标、prompt公开验收契约及source/prompt/SIF身份哈希；不包含隐藏测试代码。
- `TASK102_FAILURE_TAXONOMY_104.csv`：104个失败模型槽位的结构化可观察字段和trajectory/journal证据指针；所有因果标签均为UNKNOWN。
- `TASK102_FAILURE_MECHANISM_ANALYSIS.md`：任务契约、关键差异案例、证据边界与机制假设。
- `TASK102_EVIDENCE_INDEX.md`：服务器运行路径、summary/trajectory哈希、身份边界和缺失字段。
- `TASK102_NEXT_RESEARCH_QUESTIONS.md`：可证伪假设和最小下一步证据。

固定DEV40已被反复观察，不是盲测。原始assistant输出、完整prompt、API凭据和大体量轨迹均未复制到该包。归因标记PARTIAL/UNKNOWN的内容不得表述成已确认根因。
