# Task117-Rebuild-C v11: Student 分块反向传播准备结果

## 裁定

`V11_READY_FOR_GPU_REVIEW / GPU_NOT_READY`。本说明记录代码、CPU 合同和生产启动检查，不是 GPU 训练授权或成功证据。Task117 v10 仍为 `TRAINING_FAILED / ONE_SHOT_CONSUMED`。v11 没有 Claim、`RUN_STARTED`、消费标记或训练进程；生产 startup-check 只创建了独立的 0700 runtime/IPC/TMP 空目录。

- 执行 checkout：`691253f93c84a144f4bb782d8389b7091f492aa3`
- 独立 run ID：`task117-rebuild-c-v11-seed17-five-updates`
- resolved config：`/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/artifacts/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V11.json`
- resolved config SHA256：`27a4036cb6f137a18028ae458c47614a107dec7f40b8bb994aaf4421bfbebd5e`
- config manifest SHA256：`cc5128dd386a0ce4aa8b52a33ff5431a152ddc6cfc1b3bdfbe3f7729c91b0ea0`
- v11 Student microbatch：每块 1 个 TurnRecord；Teacher microbatch 仍为 1。

## 改动

- Student 按原始 TurnRecord 顺序分块；每块单独重建 prompt/action padding，保留采样时的 prompt IDs、原始 Action IDs、Action mask、Episode owner 和 Teacher/Reference 分数。任何完整 Turn 都不截断。
- 每块完成 Student forward、原有 RLSD/PolicyLoss、entropy 统计和 backward 后，立即释放该块 logits、输出与计算图引用。Teacher 仍先以 no-grad、BF16 autocast 分块评分；Student 生产路径也保留 BF16 autocast。
- 对冻结的 `token_mean` 目标，各块 PolicyLoss 按该块有效 Action token 数占 rank-local 总 Action token 数的比例加权；KL 按每个 Episode 的完整 Action-token 分母和原 Episode 数累计。梯度仍按原 accumulation_steps 缩放，既有 Worker 在全部分块 backward 后只执行一次既定 optimizer step。
- 分布式 rank 通过 MAX collective 对齐 forward/backward 轮数。Turn 较少的 rank 用零损失 dummy forward/backward 补齐；dummy 不进入训练目标或统计。CPU Gloo DDP 正控覆盖不同 rank 的 Turn 数。
- 成功和失败路径都记录逐块显存快照：forward 前、forward 后、backward 后、引用释放后；同时记录 Turn 数、有效 Action token、局部 chunk、prompt/action 长度、padding 比率、失败阶段及异常。每块重置 peak 计数，summary 再汇总本批各块的最大 peak，区分“哪一块、哪个阶段”触顶。该诊断不会宣称 CUDA 显存问题已经解决。

## 验证

在授权服务器 CPU 环境（Python 3.12.14、PyTorch 2.7.0+cu128）运行：

```text
24 passed
```

覆盖项包括：microbatch size 1/2、常规与 K3 KL 下完整 batch 对分块 loss/指标/参数梯度等价；Teacher score 与原 Action token 对齐；BF16 autocast 默认启用；前一块 logits 在下一块进入时已释放；成功 chunk 显存事件字段和 backward 失败事件；Gloo DDP rank 间调用轮数对齐及 dummy backward；既有 Task86 更新保护回归。

PolicyLoss 的 token-mean、clip 与 mask 语义按服务器固定 SkyRL `skyrl_train/workers/worker.py` 中的生产实现复现。CPU 等价不代表 CUDA kernel 的逐位等价。

生产 launcher 在服务器实际运行：

```text
TASK159_TRAINER_STARTUP_CHECK.status = PASS
task86_production_process_configured = true
cuda_initialized = false
ray_initialized = false
model_loaded = false
trainer_instantiated = false
```

检查使用生产 venv Python、SkyRL cwd、配置中的完整 PYTHONPATH，并通过 `_configure_task86_process()` 和实际 Task86 训练合同。v11 专属目录审计为 UID 1002、模式 0700；v11 `run/` 下没有 Claim、RUN_STARTED 或 consumed 文件。

## 未验证与边界

- 真实 FSDP/NCCL collective、真实 8B 模型的 CUDA forward/backward、峰值显存、optimizer step 和 checkpoint/export：`NOT_RUN`。
- 因而本次不能判断 v10 OOM 已被真实运行消除，也不能声称 RLSD 已完成一次参数更新或带来能力提升。
- 不改变 Hindsight、RLSD、GRPO、Token 预算、TRAIN10、seed 或优化器协议；v10 原日志和证据未改。

相关历史证据见 [v10 backward OOM 记录](TASK117_V10_BACKWARD_OOM_EVIDENCE.md)。
