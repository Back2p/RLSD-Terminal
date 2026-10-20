# Task109｜生产准入状态

## 判定：组件级实现已交付；生产训练仍 `BLOCKED / NOT AUTHORIZED`

### 已实现并经 CPU 验证

- Task98 SFT worker 与 Merge worker 模块可从固定服务器 Python 环境导入，运行时 SHA 已核验。
- SFT 预检绑定冻结 Task97 数据、M0、Task86 parent config、Task98 科学配置和 Task109 两阶段配置。
- SFT 生产路径复用 Action-only Dataset/Collator/Loss；真实 Transformers Trainer + tiny CPU 模型测试表明零权重 padding 不产生额外梯度，并完成一次合成 optimizer step。
- SFT receipt 合约绑定 34 个更新、每 rank optimizer apply 计数、数据/M0/config/claim/run-start 与 adapter tree；Merge 合约拒绝错误父模型、adapter 路径、LoRA config 和伪造 receipt。
- 合成 merge backend 验证了拒绝覆盖、失败保留 staging、成功时独占发布及 receipt 生成。
- 生产 runner 清单已区分 `PRESENT_UNPINNED` 与 `MISSING`；dispatch 硬关闭。

### 未验证，不能外推

- 没有加载 Qwen3-8B，没有真实 8 卡 torchrun/FSDP/NCCL 训练，没有真实 34 次 optimizer update。
- 没有对 M0 加载真实 adapter 并执行 PEFT merge；没有生成 M2′ 权重。
- 没有 GRPO executor、GRPO 配置接线或 Evaluation executor；没有 DEV40。
- 目前是可调用的 worker API 与 model-free preflight，不是可派发的端到端生产 runner。执行器虽已被发现，仍标记为 `PRESENT_UNPINNED`；GRPO/Evaluation 为 `MISSING`；`PRODUCTION_DISPATCH_ENABLED=False`。
- 当前 Task98 的 atomic claim schema 明确覆盖 `SFT → M2′ merge → GRPO`。若下一步授权只执行 SFT 和 Merge，必须先对阶段范围/claim 生命周期做明确裁定；不得把 GRPO 包入默示授权，也不得直接改冻结 claim 合同后运行。

### 真实 SFT 前必须重新完成的独立门禁

1. Supervisor 明确授权的阶段范围、one-shot claim schema、失败停止和是否允许 Merge。
2. 绑定最终完整 commit、SFT/Merge runtime/config SHA、训练数据与 M0 身份的不可变执行计划；将 worker SHA 从 `PRESENT_UNPINNED` 提升为经批准的 pinned identity。
3. 实时复核数据/M0 文件身份、目标磁盘/内存/GPU 资源和独占使用条件；确认输出路径唯一且不存在。
4. 在真实分布式运行前确认固定 Python/依赖、八卡 FSDP/NCCL、Trainer 对 272 行真实分片的 34-update 解析；本轮没有启动此类进程。
5. 对模型产物、checkpoint 策略、最终 adapter receipt 和后续 Merge/GRPO 的输入输出权限形成新的阶段合同。

### 当前资产与禁止动作核验

Task109 的服务器测试/预检目录为 `/mnt/data/ywj/task109_sft_merge_cpu_20261021`。最新只读检查显示 `nonprod_preflight/TASK98_TRAINING_CLAIM.json` 与 `nonprod_preflight/run` 均不存在。没有创建或消费 claim，没有生产模型加载、GPU、训练、真实 merge、生成、评估或容器启动；Task83/Task86 及其他历史资产未被改动。

**结论：** Task109 可交 Supervisor 进行代码和证据验收；不可据此启动真实 SFT。只有新的独立准入裁定及实时资源门禁通过后，才可进入下一阶段。
