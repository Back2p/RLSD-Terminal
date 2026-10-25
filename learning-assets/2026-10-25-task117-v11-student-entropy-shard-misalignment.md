# 故障资产：sequence-parallel 本地 logits 被当成全局序列

- 项目：RLSD-Terminal / Task117 v11→v12
- 分类：张量形状 / 跨组件接口合同（不是算法或模型质量问题）
- 影响：Student entropy 诊断在 backward 前因长度不匹配抛错；v11 已封存为 `TRAINING_FAILED / ONE_SHOT_CONSUMED`，没有 backward、optimizer update 或模型效果结果。

## 可复用的根因模型

sequence-parallel Actor 的 `output["logits"]` 是 rank-local 时间分片。Action log-probs 和 entropy 则经过 gather/unpad 并恢复到完整输入序列。若对本地 logits 复用全局 Action 负索引区间，张量长度和语义位置都会错。

本次两个复现：

- Prompt 648 + Action 1447，完整长度 2095，SP=2：本地 logits 宽 1048；旧切片得到 1047，mask 长 1447。
- Prompt 872 + Action 1136，完整长度 2008，SP=2：本地 logits 宽 1004；旧切片得到 1003，mask 长 1136。

修复是使用模型已经 gather 回完整序列的 `output["entropy"]`。如果它不存在，只能从完整序列 logits 精确计算；局部分片时将该诊断标记不可用，不能 pad/crop/mask 截短。

Task117 v12 最终 CPU/Gloo 定向套件为 18/18 PASS。新增的生产 Worker 测试从当前 Trainer 源码提取真实 `training_step`、`_task86_turnwise_training_step`、`ppo_train` 方法，以 CPU Actor/strategy/optimizer 桩执行两个异质 Turn：Teacher no-grad 2 次、Student backward 2 次、toy optimizer step 1 次；生产更新门禁写出并回读 `UPDATE_SIGNAL_PASS`。这证明 CPU 路径越过熵诊断并完成合同回执，不证明真实 GPU/FSDP 或模型训练。

## 排障资产

1. 先确认每个输出 tensor 的语义 shape（本地 shard / 全局序列）、padding 和 gather 阶段，不要只看到相似字段名就共用切片。
2. 保留可精确复现的负控，验证 Action score/mask 仍硬失败；不要把诊断 metric 修复扩展成训练 mask 修复。
3. 证明该指标只用于日志监控后，允许“诊断不可用、训练目标继续”的明示路径；不可用不能伪装成 0。
4. CPU/Gloo 能验证 shape 和数学路径，但不能代替真实 FSDP/NCCL/GPU 行为。

## 30 秒复盘

v11 有真实 rollout、有效 Critic 和 Turn Credit，但在 Student backward 前计算 entropy 时失败。根因不是 Action mask 错，而是 sequence-parallel Actor 返回的 logits 仍是本地分片，entropy 才是 gather 后的完整序列。修复只改诊断取值路径，不改 loss 或梯度；服务器 CPU/Gloo 定向测试 18/18 通过，并以 toy Worker 路径跑通 backward 与更新回执。真实 GPU/FSDP 仍未运行，因此不能说 v12 已完成真实 optimizer update。
