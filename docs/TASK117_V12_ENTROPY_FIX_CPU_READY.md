# Task117 v12：Student Entropy 位置对齐修复（CPU-only）

## 裁定

`V12_READY_FOR_GPU_REVIEW / GPU_NOT_RUN / NO_CLAIM`。v11 保持 `TRAINING_FAILED / ONE_SHOT_CONSUMED` 且未被修改。v12 完成生产接口形状修复、CPU/Gloo 定向验证、实际 Worker 方法的 CPU 端到端桩测试和无模型 Trainer startup-check；没有启动 Ray、CUDA、真实模型或训练。

## 冻结身份与产物

- v11 生产基线：`b3b1c8c5b9afab6204fe7ffa10879eb0cf02bbf5`
- v12 执行提交：`bfd37407f2a6e9772f55cb83cb52cbdb6796e357`
- 分支：`codex/task117-v12-entropy-alignment`
- 独立 run ID：`task117-rebuild-c-v12-seed17-five-updates`
- resolved config：`/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/artifacts/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json`
- resolved config SHA256：`06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b`
- manifest SHA256：`cc7dc45f1d4dc6577f4e5c958766fd05d9d549ec2534023f97ccf2bd42824d10`
- v11 日志仍只读：`/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/run/gatefix/TASK117_V11_GPU_TRAINING.log`

## 已证实根因

v11 日志中的真实错误为：

| 输入 | 生产配置/回执长度 | sequence-parallel 本地 logits | 旧熵切片长度 | Action mask 长度 |
| --- | ---: | ---: | ---: | ---: |
| Turn A | Prompt 648、Action 1447、合计 2095；SP=2 | 1048（2095 pad 到 2096 后分片） | 1047 | 1447 |
| Turn B | Prompt 872、Action 1136、合计 2008；SP=2 | 1004 | 1003 | 1136 |

服务器固定 SkyRL `skyrl_train/models.py`（SHA256 `9b8d7dceb28813f7cbc1825ded95bc6708c3cada7a3fa471411d8d40f0b202f7`）的 `Actor.forward` 在 sample-packing/sequence-parallel 路径中：

1. `output["logits"]` 保留 sequence-parallel 的本地时间分片；
2. `action_log_probs` 则先 gather/unpad，再恢复为完整输入序列的位置；
3. `compute_entropy=True` 时，熵同样先在本地分片计算，再 gather/unpad、恢复到原始完整序列并放入 `output["entropy"]`。

固定 SkyRL `workers/worker.py` 的生产 entropy 指标也使用 `output["entropy"]`，再按 `[-num_actions-1:-1]` 取 Action 位置。Task117 v11 却把同一个全局 Action 切片直接用于本地分片 `output["logits"]`。这既造成长度错误，也会选择错误的位置；不能通过裁剪或填充 mask 修复。

v11 只保存了位置哈希/长度和错误日志，没有完整的原始 TurnRecord token 数组。上表的错误长度由原始运行日志、Prompt/Action 长度回执、sequence-parallel 配置和固定 SkyRL 张量变换共同复现；没有伪造或补造 token 内容。

## 修复边界

`_task86_aligned_action_entropy()` 现在：

- 优先使用 SkyRL 返回、已恢复到完整输入序列的 `output["entropy"]`，按与 Actor log-prob 相同的位置区间取值；
- 仅在 `output["logits"]` 确实覆盖完整输入序列时，才从其精确 Action 区间计算熵；
- 若只拿到不完整 sequence shard，则把熵标为诊断不可用并记录原因；不裁剪、不 pad、不近似，也不触发额外模型 forward；
- `student_scores` 与 Action mask 的原有形状不匹配仍是硬错误。

Entropy 在生产路径中只用于 `policy_entropy` 监控指标，不进入 PolicyLoss、KL、RLSD 权重、梯度或 optimizer。熵诊断不可用时，日志记录 `task86/policy_entropy_available=0` 和不可用 chunk 数，不将缺失值冒充 0，也不阻断真实训练目标。PolicyLoss、KL、mask、归一化、反向传播和更新逻辑均未改。

## 验证结果

测试在授权服务器 venv（Python 3.12.14、PyTorch 2.7.0+cu128）中运行；设置 `CUDA_VISIBLE_DEVICES=`，所有 fixture/model 运算在 CPU，分布式覆盖使用 Gloo：

- v12 新定向测试：**9/9 PASS**。覆盖两组真实长度、sequence-parallel rank 0/1、精确 full-sequence entropy Action 切片、完整 logits fallback、熵不可用但训练继续、异质 Turn、Action score/mask 错配硬失败、mask 错配硬失败。
- 新增生产 Worker 路径测试：**1/1 PASS**。从源码 AST 装载当前 `TurnCreditPolicyWorker` 的真实 `training_step()`、`_task86_turnwise_training_step()` 和 `ppo_train()` 方法；使用两条不同 Prompt/Action 长度的 CPU TurnRecord、CPU 序列并行 Actor 桩及最小 SkyRL base/strategy 替身。实际经过 Teacher no-grad 前向、两个 Student chunk 的 backward、一次 toy optimizer 参数变化、真实 Worker 状态指标、Task160 更新进度验证和 `UPDATE_SIGNAL_PASS` 回执写入/回读。该测试不是模型训练或 FSDP/NCCL 证据。
- v11 Student 分块回归：**8/8 PASS**。包含完整 batch 与分块 loss/梯度等价、RLSD 指标与 Action-only 梯度、以及双 rank Gloo 调度。
- 合计：**18/18 PASS**（v12 10 项 + v11 8 项）。服务器 pytest 输出：`18 passed, 3 warnings in 45.19s`；警告为 protobuf 类型弃用和 pytest cache 目录权限，不影响测试结果。
- 静态 `py_compile` 和 `git diff --check`：PASS。

生产 Worker CPU 桩测试观察到 Teacher 2 次 no-grad 调用、Student 2 次梯度前向、2 次 backward、1 次 toy optimizer step，且参数确实变化；熵状态和非零 RLSD 指标进入 Worker status。生产 `ppo_train()` 随后通过更新计数/RLSD 信号校验并写出回执；故障注入使 no-grad 计数不一致时，该门禁拒绝且没有第二次 optimizer step 或覆盖回执。另有原有分块 loss、RLSD metrics 和 toy 梯度与整体 batch 基线一致性测试；未改变 Actor objective。

## 生产 startup-check

v12 独立 launcher 使用生产 venv、SkyRL cwd、完整 PYTHONPATH，并调用生产 Trainer `--startup-check`：

```text
TASK117_TRAINER_STARTUP_CHECK.status = PASS
task86_production_process_configured = true
task160_training_contract.status = PASS
run_id = task117-rebuild-c-v12-seed17-five-updates
cuda_initialized = false
ray_initialized = false
model_loaded = false
trainer_instantiated = false
claim_created = false
gpu_used = false
```

resolved config 报告模型上下文 40,960 tokens；Student/Teacher prompt+Action 预算为 40,704，Critic prompt+JSON 为 37,632。该边界沿用冻结 v11 配置，本任务未改训练或生成预算；剩余 256 tokens 的 Student/Teacher margin 是后续真实运行时仍需观察的既有风险。

startup-check 只创建了 UID 1002、模式 `0700` 的独立空 runtime/IPC/TMP 目录；目录中没有 Claim、`RUN_STARTED` 或消费标记。Task117 v11 的运行身份、目录、日志和消费记录未改。

## 未验证范围

- 真实 FSDP/NCCL sequence-parallel collectives、4090 上的 `output["entropy"]` 张量和显存：`NOT_RUN`。
- 真实模型、真实 rollout、真实 Critic、真实 Teacher、真实 CUDA backward/optimizer、checkpoint/export：`NOT_RUN`。CPU 测试的模型、Teacher 输出和 optimizer 都是桩/玩具参数。
- v12 不是 GPU 执行许可；需 Supervisor 单独复审。

## 唯一 CPU startup-check 命令

```bash
cd /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/code_bfd3740 && \
  /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
  scripts/task117_rebuild_c_v12_launch.py \
  --startup-check \
  --resolved-config /mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/artifacts/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json
```
