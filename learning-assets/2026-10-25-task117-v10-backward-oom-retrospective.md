# Task117 v10 Student Backward OOM 复盘

- 日期：2026-10-25（Asia/Shanghai）
- 项目：RLSD-Terminal / Task117-Rebuild-C v10→v11
- 故障层：Student 梯度前向图与反向传播显存峰值
- 状态：v10 失败已封存；v11 仅 CPU 合同验证，GPU 未运行

## 现象与证据

v10 完成 16/16 Episode、11/16 Verifier-positive reward、16/16 Critic 有效响应和 101 条数值 Turn Credit；Teacher 有 58 次真实前向及 6 次分布式 dummy 前向。Student 进入 `loss.backward()` 后 CUDA OOM，optimizer 为 0/5。rank 2 记录 Student 8 个 Turn、最大 prompt 5630 token、padding ratio 0.38365、peak allocated 17.613 GiB；日志报告当时 GPU0 仅余 4.15 GiB，另有进程使用 1.79 GiB。

这些记录定位了直接失败点，但不足以把单一因素认定为唯一根因。整批 Student padding、反向期间 logits 引用及当时设备占用都是可见的风险条件；GPU 竞争与 allocator 状态也在证据中。

## 修复与验证

Student 被改为按 TurnRecord 顺序局部 padding、逐块 forward/backward。各块按有效 Action token 数加权，保持 token-mean PolicyLoss；KL 仍以完整 Episode Action-token 分母归一化。原始采样 Token、Teacher target、Action mask 和 Episode advantage 不变。分布式 ranks 对齐调用轮数，缺少数据的轮次用零损失 dummy 补齐。每块 backward 后释放 logits/计算图引用。

固定 SkyRL PolicyLoss 语义下的 CPU 正反向测试覆盖 chunk size 1/2、常规/K3 KL、指标与参数梯度；Gloo DDP 检查 rank 调用数与不同 Turn 数；服务器相关回归共 23 项通过。

## 结论边界

CPU 数学等价和分布式正控只支持代码路径的合同结论。它们没有验证真实 FSDP/NCCL、CUDA 峰值显存或 optimizer 更新。v10 继续保持 `TRAINING_FAILED / ONE_SHOT_CONSUMED`；v11 不能由此自动启动。

## 可复用教训

显存优化必须保持 loss 的分母与 Episode/Token 语义，而不仅是切小 tensor。应先用固定 PolicyLoss 做 loss/gradient 等价测试，再明确披露 GPU/FSDP 尚未验证；诊断日志中的相关性不能升级为唯一根因。
