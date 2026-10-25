# Task117 v11 Teacher 计数单位冲突复盘

- 日期：2026-10-25（Asia/Shanghai）
- 项目：RLSD-Terminal / Task117-Rebuild-C v11
- 状态：已修复并通过定向 CPU 合同；真实 GPU 未运行
- 故障层：训练 Worker 观测与 update gate 合同
- 影响：可能在真实 optimizer step 后因计数口径不一致而错误阻断后续训练

## 现象与根因

v11 将 Teacher 按 TurnRecord 分块，并为不同 rank 的 FSDP 调用轮数插入 dummy forward。一个逻辑 training microbatch 因而对应多个模型 forward。旧 gate 却检查 `teacher_no_grad_forwards == training_microbatches`，把批次数误当成 forward 调用数。真实 Teacher 的执行没有少；验收合同的计数单位过时了。

## 修复与证据

- `scripts/turn_credit_pilot_train.py`：生产 Worker 分开记录完成 Teacher 评分的逻辑批次、实际 no-grad forward、真实 Teacher chunk 和分布式 dummy chunk。
- `src/terminal_rlsd/task160_training.py`：update gate 要求每个训练 microbatch 有一次完整 Teacher 评分；同时核对真实调用充足及 `observed == real + dummy`，不再要求 forward 数等于 batch 数。
- `tests/test_task117_rebuild_v11_student_microbatch.py`：使用生产 Teacher chunk helper、Worker 计数 wrapper 与 gate，在两 rank Gloo 下验证 8-turn 对 3-turn 的 chunk/dummy 差异。
- `tests/test_task160_training_contract.py`：错误逻辑计数、漏调用和不一致 hook 计数均被拒绝。
- 最终服务器回归：28 passed；生产 `--startup-check` PASS，CUDA/Ray/模型均未初始化。测试没有执行真实 optimizer。
- 新配置与 manifest 独立落在 `artifacts_gatefix/`；旧 v11 文件 SHA 不变，Claim/消费标记不存在。

首次运行的定向测试有一项失败，原因是测试 fixture 只定义了三个 Turn Advantage 值，却构造八个 Turn。修复 fixture 为循环取值后，最终同一组测试 28 项全通过；这不是生产计数实现故障。

## 可迁移原则

1. 计数器必须有明确单位：逻辑批次、真实模型调用、分布式补齐调用不能共用一个相等关系。
2. 分块与并行化改变调用数量后，应同步更新结案合同，而不是放宽或删除执行证明。
3. 用 rank 间输入不均衡的正控验证 real/dummy 分布，并为每个计数加入错误值负控。
4. CPU/Gloo 与 startup-check 只证明合同和进程边界，不证明 FSDP/NCCL、CUDA 或真实训练成功。

## 面试表达

### 30 秒版

大模型训练把 Teacher 前向改成逐 Turn 分块后，旧 update gate 仍假设每个训练 microbatch 只调用 Teacher 一次。多 Turn 和多 rank dummy forward 让调用数天然大于批次数，可能在 optimizer step 后误报失败。我增加独立的 Teacher-scored batch、真实调用、dummy 调用计数，并让生产 hook 与分布式诊断相互核对。两 rank Gloo 定向回归和服务器 startup-check 通过；真实 GPU/FSDP 仍未验证。

### STAR 提纲

- Situation：v11 为降低 Student 显存而分块前向，计数 gate 沿用旧的一批一次前向假设。
- Task：避免首次真实更新后被确定性的计数合同错误阻断，同时保留 Teacher 确实执行的要求。
- Action：按逻辑批次与实际模型调用拆分计数，区分 real/dummy，增加生产 Worker CPU Gloo 正反控，并以新 commit/config/manifest 重新绑定。
- Result：服务器 28 项定向回归通过，startup-check PASS；没有启动 GPU 或 Claim。
- Reflection：代码重构改变了调用基数，验收协议必须同步表达新的单位，但不可降低真实执行门槛。

### 可能追问

1. 为什么不能直接删除 Teacher forward 数校验？因为那会失去“模型真的执行过 Teacher”的证据；修复应拆分批次数和调用次数并做交叉核验。
2. dummy forward 算不算 Teacher 评分？不算有效评分，但它是分布式执行所需的真实模型调用，单独记录且不增加已评分批次数。
3. Gloo 测试能证明 FSDP/NCCL 正常吗？不能；它验证 rank 间调用计数合同和 CPU 调度，不覆盖 CUDA collective 或 8B 模型行为。
