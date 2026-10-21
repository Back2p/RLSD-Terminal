# Task115 FSDP 与首次 Forward 运行时证据

## 运行时身份

Task114 隔离 Transformers overlay 的 Trainer 文件 SHA256 为：

`5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88`

8 个 `TASK114_PRE_FORWARD_IMPORT_RANK_{0..7}.json` 均记录：

- `status=READY`，world size 为 8；
- Trainer 路径位于本次 run 的 `.run.task114-transformers-overlay/transformers/trainer.py`；
- 实际 Trainer 文件 SHA256 与冻结 overlay SHA 相同；
- Accelerate 插件类型为 `FullyShardedDataParallelPlugin`，FSDP version 为 1；
- forward model 与 `model_wrapped` 均为 `FullyShardedDataParallel`；
- `trainer_model_is_model_wrapped`、`forward_model_is_model_wrapped`、Trainer 路径/SHA、rank 和 world size 检查均为 true。

8 份逐 rank JSON 原件随交付保存。这里的证据证明实际进程在首次训练 forward 前使用了预期 Trainer 与 FSDP 包装对象；它不单独证明训练最终成功。

## 训练与终止顺序

1. 8 个 rank 完成导入及模型包装诊断。
2. 模型加载、Trainer 训练和 34/34 global step 完成。
3. optimizer post-step hook 的 rank 计数经 all-gather，并通过 8 ranks 均为 34 的硬断言；控制流继续进入 Adapter 保存函数。
4. rank 0 保存 Adapter/tokenizer，检查参数摘要变化并构造 completion receipt。
5. rank 0 的 completion validator 因 `grpo` 字段缺失报错，未写入成功 receipt。
6. 其他 ranks 到达后续 NCCL collective 等待 rank 0；600,000 ms 后 collective watchdog 超时，torchrun 以非零状态退出。

第 5 步是首要故障；第 6 步是 rank 0 退出后的分布式收尾失败，不是导致 SFT 训练失败的原发原因。原始日志没有显示 Embedding `weight must be 2-D`，Task114 的 FSDP-v1 Trainer 引用修复也没有在本次首次 forward 门禁处失败。

## 证据文件

- `evidence/TASK114_PRE_FORWARD_IMPORT_RANK_0.json` 至 `_7.json`
- `evidence/torchrun.stdout_stderr.log`
- `evidence/torchrun_logs/<torchrun-run-id>/attempt_0/{0..7}/{stdout,stderr}.log`
- `evidence/TASK98_SFT_ONLY_FAILURE.json`
