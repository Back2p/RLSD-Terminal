# 交付核验记录

本轮核验为已有文件的一致性检查，不是训练、模型效果测试或新研究实验。

- `python3 scripts/verify_alignment.py`：34/34通过；详见`evidence/FACT_CHECKS.json`。包含48个归档来源hash、26问题覆盖及字段、原始输入不变、40个槽位键、历史分数、配对计数、v12组/Turn/Action-token加总、既有训练收据与本轮实时元数据的一致性。
- 原始`ALIGNMENT_FACT_BASELINE.md`、`ALIGNMENT_QUESTIONS.md`逐字节匹配输入commit156f608b75fa4af92f697b81dc65cff0c691306e。
- 仅新增本对齐目录中的报告、索引、证据副本和只读脚本；不修改其他worktree、历史报告、模型、Claim、Task39协议或执行资产。
- 新写的说明文档/脚本进行Git whitespace核验；原样归档的历史Markdown含原有行尾双空格及末尾空行，保留原字节以维持来源hash，不为格式检查改写档案。
- `SHA256SUMS.txt`覆盖本交付目录所有其他文件，供下载后检查；重跑生成型核验脚本会更新收据时间戳，因此需重新生成该目录的hash清单。

L01/L02/L03是本轮之前已有的本地训练/代码审查收据，本轮只登记并读取。Task40所报11项CPU测试、Task121历史63项检查以及L03负向探针均没有在本轮重跑。34/34也不认证模型可加载、梯度正确、方法收益或泛化。

ChatGPT已交叉审查，Codex已落实16:30GPU/compute-app超时状态修正，见`STATUS_EVIDENCE_CLARIFICATION.md`。ChatGPT没有独立重跑上述34项，本次状态修订也未重跑，原回执保持不变。仍待明确：导师原始对话/IRSD标识、旧v12启动R0字节身份、U4因果与中间反馈可学性、Task39最终模型验收及正式新池评估。Issue46开题工作流与Issue44实验项目分别管理。
