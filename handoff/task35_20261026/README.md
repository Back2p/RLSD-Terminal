# Task35 研究诊断交付

**状态：`TASK35_RESEARCH_DIAGNOSTIC_COMPLETE`**
范围：只读证据提取与 CPU 离线分析；没有启动 GPU、模型推理、训练、DEV40、Verifier 或 Terminal 环境。

## 一句话结论

Step3 的真实起点可追溯到 **M0 + Task115 adapter 的 Task117 后处理重建候选**，但 v12 实际载入的 `/dev/shm` 副本没有运行时完整 tree hash，不能证明与历史扩展 SFT 的 28/40 模型字节相同。C3 的前三步确实有层级信号：48 条训练 Episode 中 24 条有非零 GRPO advantage；272 个 Turn 中 118 个 Turn advantage 非零，覆盖 199,929/430,085 个 Action token（46.49%）。但这只证明机制实际改写了 advantage，不证明效果优于 GRPO。更新 4 的 16 条 reward 全为 0，Hindsight 和 RLSD 的乘法形式不能从零 advantage 创造信号，因此没有第 4 次 optimizer update。

**决策：当前不批准“单独补跑一个 GRPO A3”作为因果比较。** 若能找回并可靠固定 v12 的同一 R0，且能准备未参与调参的新 held-out 任务，可继续预注册 A3 对 Step3 做匹配比较；若 R0 身份无法证明，改为从一个新近冻结、可访问且内容寻址的 R0 同时训练 A3 与 C3，不把旧 Step3 当成匹配 C3。若没有未使用评估任务，先解决评估池，DEV40 仅作已知开发集描述性结果。

## 交付内容

- [R0 身份溯源](R0_INITIALIZATION_PROVENANCE.md) 与 [机器可读身份台账](R0_IDENTITY_LEDGER.json)
- [C3 多粒度信用信号审计](C3_CREDIT_SIGNAL_AUDIT.md)、[逐更新表](derived/C3_UPDATE_GROUP_METRICS.csv)、[Turn 级证据](derived/C3_TOKEN_CREDIT_EVIDENCE.jsonl)、[Critic 数值案例与语义边界](C3_CRITIC_SEMANTIC_CASES.md)
- [证据覆盖与缺口](EVIDENCE_COVERAGE.md)
- [匹配 GRPO A3 预注册](A3_GRPO_MATCHED_PROTOCOL.md)、[等价性矩阵](A3_EQUIVALENCE_MATRIX.csv)
- [下一步决策](NEXT_EXPERIMENT_DECISION.md)
- [证据来源与哈希索引](EVIDENCE_INDEX.md)
- 可复跑只读统计脚本：[analyze_task35.py](scripts/analyze_task35.py)；CPU 正负测试：[test_analyze_task35.py](tests/test_analyze_task35.py)

## 复跑

在仓库根目录执行：

```bash
python3 -m unittest discover -s handoff/task35_20261026/tests -v
python3 handoff/task35_20261026/scripts/analyze_task35.py \
  --evidence-dir handoff/task35_20261026/evidence/raw \
  --output-dir handoff/task35_20261026/derived \
  --trainer-log /path/to/TASK117_V12_TRAINING.log
```

脚本只读输入快照与可选训练日志，输出派生 CSV/JSON/JSONL；不会连接服务器、载入模型、调用环境或改写原始证据。若没有原 trainer log，可省略该参数；对应逐更新运行时指标将标记 `NOT_SUPPLIED`。

## 核心指标的口径

`C3_UPDATE_GROUP_METRICS.csv` 的第 1–3 行是已提交的三次更新，第 4 行是已生成/计分但被零优势门禁阻止的尝试。`changed_vs_episode_advantage_action_token_fraction` 是 Hindsight 改变 Turn advantage 的 Action-token 质量比例；它不是 RLSD token 权重变化比例。RLSD 日志指标来自训练运行时；Task35 没有每 token 的 Teacher/Student log-prob 与权重数组，不能重建其语法 token、命令 token或具体 token 位置分布。
