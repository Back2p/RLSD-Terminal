# ChatGPT—Codex 事实对齐交付

日期：2026-10-27。请求：[Issue #46](https://github.com/Back2p/RLSD-Terminal/issues/46)。

**状态：`WORKING_BASELINE / CROSS_REVIEW_STATUS_FIX_APPLIED`。** 已接受ChatGPT交叉审查并落实16:30资源状态修正，形成带明确未知项的工作事实基线。Issue46保持开放，不自动恢复Task44或开展后续研究。

**范围澄清：本目录只对齐硕士论文/开题工作流（Issue #46）。** 根据[新评论6437056453](https://github.com/Back2p/RLSD-Terminal/issues/46#issuecomment-6437056453)，阿里实验项目另由Issue #44及commit `b01b1c59779def51948d83a40219770b9e96c768` 对齐，目标为继续和改进原实验。共享历史证据，不合并目标、任务次序和决策权限；Task44暂停仅指Issue #45的开题历史综合，不是暂停或重新定义整个实验项目。

- [26 项逐项回复](CODEX_ALIGNMENT_RESPONSE.md)：每项包含状态、证据、置信度、未知项及修正。
- [修订后的事实基线](SHARED_FACT_BASELINE_REVISED.md)：先读这份，掌握当前最小事实集合。
- [ChatGPT交叉审查原文](CHATGPT_CROSS_REVIEW.md)及[Codex状态口径修正确认](STATUS_EVIDENCE_CLARIFICATION.md)：16:06仅为历史时点；16:30的GPU/compute-app查询超时，状态UNKNOWN。
- [任务与权威入口](TASK_REGISTER.md)：解决 Task 编号重名、旧报告过时的问题。
- [实验与模型身份](EXPERIMENT_REGISTER.md)：区分训练、开发评估、pilot、未评估和两份 70%。
- [证据索引](EVIDENCE_INDEX.md)：固定 commit、原路径、归档副本与 SHA256。
- [机械核验结果](evidence/FACT_CHECKS.json)：只核对已有文本、槽位键、统计加总和文档完整性。

原始 `ALIGNMENT_FACT_BASELINE.md` 和 `ALIGNMENT_QUESTIONS.md` 保持不变。新文档明确标记对它们的修订。证据包中 `sources/` 是固定 Git 版本；`local_audit/` 是此前本地审查收据，本轮只归档、未重跑；`weekly_html/` 是原本未发现 Git 入库记录的本地汇报来源，本轮开始纳入版本控制。

## 本轮操作边界

读取既有 Git 报告、已有本地审查记录、GitHub Issue 记录，以及一次有时间戳的服务器进程/资源/Claim 元数据快照。没有读取 Task39 留出题内容、隐藏答案或 SIF 内容，没有运行 GPU、模型/API 推理、训练、SFT、merge、rollout、任务环境、Verifier 或评估，没有改写旧 Claim、模型、历史报告或 Task39 资产。

`scripts/register_evidence.py` 从已有本地 Git 对象和本地文件制作小型文字归档；`scripts/verify_alignment.py` 离线核对这些归档。`scripts/collect_live_status.py` 记录本轮使用的远端只读采集方式；本地核验不需要再次访问服务器。不要把上述脚本解释成实验执行授权。

本次交叉审查修订只读取已有Git文档和收据，没有再次访问服务器，原26项回复、16:06原始快照及34/34回执保持不变。新增来源见`evidence/CROSS_REVIEW_SOURCE_LEDGER.json`，不将旧核验回执改写成ChatGPT的独立复现。
