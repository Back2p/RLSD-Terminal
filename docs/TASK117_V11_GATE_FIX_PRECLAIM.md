# Task117 v11 Teacher 计数合同修复

## 结果

`V11_PRECLAIM_GATE_FIX_READY`。本次仅完成计数合同修复、定向 CPU 回归和新配置绑定；没有 GPU/CUDA、Ray、FSDP/NCCL、模型加载、Claim 或训练更新。

- 执行代码 commit：`b3b1c8c5b9afab6204fe7ffa10879eb0cf02bbf5`
- 逻辑 run ID：`task117-rebuild-c-v11-seed17-five-updates`（旧配置从未 Claim/启动；本次用新配置、manifest 和 runtime 路径，不覆盖旧文件）
- 新 resolved config：`/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/artifacts_gatefix/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V11_GATE_FIX.json`
- config SHA256：`a60194e56d3ec85909faadb772d3026c03e712f295b9770dd6b11ca4285dd85f`
- 新 manifest：`/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/artifacts_gatefix/TASK117_REBUILD_C_V11_GATE_FIX_CONFIG_MANIFEST.json`
- manifest SHA256：`94d1bf0f1d8c48fc4e173ef6c1d26f71cc5f571559ba213360d590c1bc0a0f8b`

## 根因与修复

v11 Teacher 按 TurnRecord 分块；一个逻辑训练 microbatch 可执行多个 no-grad 模型 forward。分布式 rank 为对齐 FSDP 调用轮数，还可能执行 dummy forward。旧验收却要求 `teacher_no_grad_forwards == training_microbatches`，把“模型调用次数”和“完成评分的训练批次数”当成同一单位。

生产 Worker 现在分别记录：

- `training_microbatches`：进入的逻辑训练 microbatch 数；
- `teacher_scored_training_microbatches`：成功返回完整 Teacher Action 分数的逻辑批次数；
- `teacher_real_forward_calls`、`teacher_dummy_forward_calls`：Teacher 分块中的真实与 rank 对齐调用数；
- `teacher_no_grad_forwards`：生产模型 forward hook 实际观察到的 no-grad 调用数。

每个计分批次必须至少含一个真实 Turn 和真实 Teacher forward；update gate 要求计分批次数与训练 microbatch 数相等、真实调用足以覆盖计分批次，且 hook 观察数等于真实调用数加 dummy 调用数。错误计数仍 fail-closed。Task159 旧 smoke 计数合同未更改。

新配置从原 v11 配置继承冻结的外部数据/模型身份，只重算新 checkout 内的源码绑定；使用 `artifacts_gatefix/`、`run/gatefix/runtime` 和独立 IPC/TMP 路径，旧 config 与 manifest 保持原哈希。

## 验证

授权服务器 `lh4090-node031`，Python 3.12.14，CPU-only：

- 定向回归：`28 passed`，包含 Task160 更新门禁与 v11 Student/Teacher chunk 回归。
- 新 Worker 计数回归用两 rank Gloo：每 rank 8 个逻辑 microbatch；rank 0 每批 8 个 Turn，rank 1 每批 3 个 Turn。最终两 rank 都有 8 个完成评分批次及 64 个 no-grad forward；真实调用分别为 64/24，dummy 分别为 0/40。生产计数 wrapper 与 update validator 均通过。
- 负控：7/8 计分批次、真实调用少于计分批次、hook 总数不等于 real+dummy 均被拒绝。
- 这是计数路径/CPU Gloo 合同验证，不是 optimizer 更新；测试给 gate 的 `completed_optimizer_steps=1` 是合同输入，未执行优化器。
- 生产 launcher `--startup-check`：`PASS`；`cuda_initialized=false`、`ray_initialized=false`、`model_loaded=false`、`trainer_instantiated=false`。
- 新 runtime/IPC/TMP 目录属 UID 1002、权限 `0700`。新运行根下未发现文件型 Claim、`RUN_STARTED` 或消费标记。
- 旧 v11 config / manifest SHA 仍为 `27a4036c…ebd5e` / `cc5128dd…b0ea0`。

## 边界

未验证真实 FSDP/NCCL、CUDA、8B 模型、真实 optimizer step 或 checkpoint。v11 GPU 仍需 Supervisor 独立授权；本交付不是训练许可。
