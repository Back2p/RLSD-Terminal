# Task115 真实 SFT 执行报告

**最终状态：`FAILED / ONE_SHOT_CONSUMED`。不得重试、恢复或复用本次 Claim。**

## 结论

Task115 在指定的 Task114 提交上完成了真实 8×RTX 4090 Qwen3-8B SFT 执行。8 个 rank 均通过首次 forward 前的 Trainer/FSDP 包装诊断；训练器报告完成 34 个 global step，并输出有限的训练 loss。Adapter 文件树已写入服务器。

本次未能生成并验证 `TASK98_SFT_ONLY_COMPLETION` 回执：rank 0 构造完成回执时漏写必需字段 `grpo: 0`，校验器因此拒绝。rank 0 随后退出，其他 rank 等待最终 NCCL collective 并超时。外层写入 `SFT_ONLY_FAILED`，torchrun 返回码为 1。

因此，本次**不是 SFT-only 合同意义上的有效完成**。服务器上的 Adapter 是未验收中间产物，不是可供 Merge/GRPO 使用的 M2′。本次结果也不是模型能力评估，不能据训练 loss 推断能力提升或退化。

## 身份与执行范围

- 授权基线：`18cd6b7a3053c699c9e78e38ddd374044324c696`
- 唯一 run：`/mnt/data/ywj/task115_sft_only_20261021/attempt_01/run`
- Claim：`TASK115-SFT-d39b5319aa864a0d8a348c5368c6aef4`
- Claim SHA256：`a1a58ff2c0b2c8c541ec21ebb51489a08a979a87fccaaf8a850fa17e7c35954b`
- 消费标记 SHA256：`7b0f3b0a7286f63fa91ede64fb01066383889ffeddde2b4faa0893f5bff3780b`
- Completion receipt：不存在；Failure receipt：存在，`SFT_ONLY_FAILED`
- Merge、GRPO、DEV40：均未执行

Claim 前的冻结身份核验通过：Task97 数据集 SHA256 `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`，manifest SHA256 `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`；M0 模型树 SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`。预检解析出 48 条轨迹、265 个 Action 样本、26,654 个 Action token、10 个 TRAIN 任务和 7 条零权重 padding，预计 34 个更新；预检阶段未加载生产模型，forward 数为 0。

八张获准 GPU 的 UUID 与运行时资源清单匹配。权限来源如实记录为用户在本对话中的使用确认，不是管理员签批。训练结束后，本任务进程已退出，GPU 已释放。

## 实际训练结果

| 指标 | 结果 | 证据边界 |
|---|---:|---|
| Trainer global step | 34/34 | rank 0 Transformers Trainer 结束日志 |
| 实际 optimizer `step()` | 8 个 rank 各 34 次（控制流证据） | 每 rank 安装 post-step hook；all-gather 后断言所有 rank 为 34；代码随后到达 Adapter 保存和完成回执校验。由于回执失败，没有持久化最终 rank 计数表 |
| Epoch | 1.0 | Trainer 日志 |
| 最终聚合 `train_loss` | 0.0811995024628499 | 训练指标，不是能力分数 |
| `train_runtime` | 120.8521 秒 | Trainer 日志 |
| `train_samples_per_second` | 2.251 | Trainer 日志 |
| `train_steps_per_second` | 0.281 | Trainer 日志 |
| Adapter 权重变化 | 训练代码执行了前后参数摘要比较且未触发“无变化”异常 | 仅为执行路径证据；因 completion receipt 缺失，产物仍未验收 |

逐步 loss、grad norm 和 rank 日志保存在 `evidence/`。这些是训练过程诊断值，不代表独立验证性能。

## 失败位置

失败发生在训练与 Adapter 写出之后的完成回执构造/校验阶段，不是模型加载、首次 forward、FSDP 包装或 SFT loss 阶段。精确异常为：

```text
ValueError: Task98 SFT-only completion receipt mismatch: grpo
```

详见 [Task115 失败分析](TASK115_FAILURE_ANALYSIS.md) 和原始 torchrun/rank 日志。8-rank 首次 forward 诊断及 FSDP 证据见 [运行时证据](TASK115_FSDP_RUNTIME_EVIDENCE.md)。

## 封存决定

保留 Claim、消费标记、run-start、失败回执、事件账本、全部 rank 日志与诊断文件。不得在原目录补写成功回执，不得把 Adapter 提升为有效模型，也不得重新 dispatch。本报告只封存事实，不授权后续修复或训练。
