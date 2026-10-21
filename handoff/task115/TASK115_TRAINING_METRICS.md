# Task115 训练指标

## 训练合同与数据

- 初始化：冻结的 M0（Task83 merged-SFT 模型），不是原始 Qwen3-8B。
- 数据：48 条认证轨迹、265 个真实 Action 样本、7 条零权重 padding；覆盖 10 个 TRAIN 任务。
- 训练：8 ranks、seed 17、1 epoch、Action-only loss、BF16、LoRA r=8 / alpha=16、AdamW、学习率 `5e-5`、FSDP v1。
- 计划：34 个 Trainer global step。

## 实际观察

| 指标 | 观测值 |
|---|---:|
| Trainer global step | 34 |
| Epoch | 1.0 |
| 汇总训练 loss | 0.0811995024628499 |
| 训练运行时间 | 120.8521 秒 |
| 样本/秒 | 2.251 |
| Trainer steps/秒 | 0.281 |
| torchrun 退出码 | 1 |
| 完成回执 | 未生成 |
| 最终状态 | `FAILED / ONE_SHOT_CONSUMED` |

训练代码为每个 rank 注册 optimizer post-step 计数 hook，执行 8-rank 计数汇总，并在任何 Adapter 保存前拒绝计数不等于 34 的情况。运行随后进入 Adapter 保存和 SFT-only completion validator，因此 34 次/rank 有运行时控制流证据；但 validator 失败导致最终 rank 计数没有写入完成回执。不要将 8×34 解释为 272 个全局更新：全局 Trainer 更新数仍为 34。

Trainer 日志中逐步 loss 有限；汇总训练 loss 不能用作 DEV 成功率或能力提升结论。本次没有 Merge、GRPO、Verifier 评估或 DEV40。

完整逐 rank stdout/stderr 与聚合 torchrun 日志在 `evidence/torchrun_logs/` 和 `evidence/torchrun.stdout_stderr.log`。
