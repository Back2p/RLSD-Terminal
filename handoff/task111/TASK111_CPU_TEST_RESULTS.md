# Task111 CPU 测试结果

## 固定服务器环境

- Python 3.12.14
- PyTorch 2.7.0+cu128
- Accelerate 1.8.1
- Transformers 4.53.0
- `CUDA_VISIBLE_DEVICES=""`
- Task111 修复源码：`8e37545fe84ec09e331b43011193a610d006914e`
- Task110 复现源码：`ba7e99a2765b010c44c2e09bd796e1525531067f`

## Task111 真实 torchrun 用例

| 用例 | 结果 | 关键证据 |
|---|---:|---|
| 原 Task110 worker 两 rank 复现未初始化组错误 | PASS | 两 rank 均 `is_initialized=false`，命中原错误，模型加载器未调用 |
| 修复后的两 rank Gloo 正常生命周期 | PASS | rank `{0,1}`、world size 2、`all_reduce=3`，正常退出销毁进程组 |
| 实际 SFT-only worker 初始化路径 | PASS | claim/run-start/输入绑定校验先于初始化；两 rank 均初始化 Gloo、通过原初始化门禁并完成 `all_reduce=3`；随后按 CPU-only 保护规则拒绝，异常路径销毁进程组，模型加载器未调用 |
| 意外预初始化的进程组 | PASS | worker 拒绝重复初始化，且不销毁非本 worker 拥有的进程组 |

完整日志：[Task111 torchrun CPU suite](evidence/TASK111_TORCHRUN_CPU_TESTS_FINAL.log)。对应 rank 输出：[原实现复现](evidence/TASK111_TORCHRUN_baseline_worker_1792552784579209657.log)、[修复后 worker](evidence/TASK111_TORCHRUN_current_worker_1792552780430120707.log)、[正常生命周期](evidence/TASK111_TORCHRUN_current_lifecycle_1792552800228080665.log)。最终为 **4/4 PASS**。

这里的“实际 worker”指真实 `torchrun` 启动的子进程调用生产 `execute_sft_only_worker()` 路径；输入/claim 验证器和模型加载器以合成夹具隔离，模型加载被 tripwire 禁止。测试证明真实生产入口能越过初始化门禁，不声称模型训练执行成功。

## 回归

| 测试套件 | 结果 | 原始日志 |
|---|---:|---|
| Task98 | 4/4 PASS | [日志](evidence/TASK111_REGRESSION_TASK98.log) |
| Task98-R | 37/37 PASS | [日志](evidence/TASK111_REGRESSION_TASK98R.log) |
| Task109 | 12/12 PASS | [日志](evidence/TASK111_REGRESSION_TASK109.log) |
| Task110 | 17/17 PASS | [日志](evidence/TASK111_REGRESSION_TASK110.log) |
| **Task111 + 全部回归** | **74/74 PASS** | 上述 5 份日志 |

报告和日志来自固定服务器 Python 环境。此前的测试夹具/环境变量准备错误及首次断言问题均保留在 `evidence/`，用于审计；它们不是最终测试结果。最终日志是本文件所列 `*_FINAL.log` 与 `TASK111_REGRESSION_*.log`。

## 明确未验证

- 8 rank NCCL 初始化、GPU UUID/独占使用权及每卡设备绑定的真实硬件行为。
- Qwen3-8B 加载、FSDP wrapping、真实 optimizer update、adapter 导出。
- 生产 claim 消费、训练 run root 创建以及任何 DEV 评估。

因此结论限于 **CPU/Gloo 多进程启动集成通过**；真实 SFT 仍需独立审核和授权。
