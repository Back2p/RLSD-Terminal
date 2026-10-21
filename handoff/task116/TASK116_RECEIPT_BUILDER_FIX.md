# Task116 — SFT-only 回执 builder 修复

## 修复

未来执行器的最小修复位于 `handoff/task98r/runtime/task98_sft_executor.py::_save_sft_artifact_and_receipt()`：在 SFT-only receipt builder 中显式写入 `"grpo": 0`。这是合同必需字段，代表 SFT-only 阶段没有运行 GRPO。Task115 已封存源码和其 Claim 不变；本提交只影响未来代码。

修改前的文件 SHA256（Task114 冻结基线）：`099ddb5b6c7c6d5ba057b724e24c9ab7643c1707e3f84468820dbd2c0a5955a3`。修改后的文件摘要列在 [`SHA256SUMS.txt`](SHA256SUMS.txt) 中。

## 回归验证

新增 `tests/test_task116_receipt_builder.py`，在临时目录里调用真实 `_save_sft_artifact_and_receipt()`，然后调用真实 `validate_sft_only_completion_receipt()`。测试使用合成 CPU model/trainer/tokenizer 和合成绑定，不访问 Task115 运行目录、不创建生产 claim、不加载生产模型。它验证：

- builder 产出的 receipt 包含 `grpo: 0`、`merge: 0`、`evaluation: 0`、`generation_requests: 0`；
- 更新数及测试用 rank 记录符合合成 fixture；
- builder → validator round-trip 通过，且明确不授权 Merge 或 GRPO；
- 删除 `grpo` 后，validator 以 `completion receipt mismatch: grpo` 拒绝。

单项回归为 1/1 PASS。独立的固定服务器 Python CPU 回归还通过 71/71 项核心测试、4/4 项 Task111 torchrun/Gloo 测试、10/10 项 Task114 测试和 3/3 项 Task86 Trainer-loop 测试，共 88 项通过。分套原始日志及初次测试夹具诊断均保存在 `evidence/`；初次夹具问题不计入最终通过数，最终回归在隔离运行环境中通过。

## Rank 0 发布错误的 fail-fast 建议

Task115 中 rank 0 的 artifact/receipt 发布或 validator 若抛异常，其他 rank 会继续等待后续 collective，最终触发 NCCL watchdog。此处只给后续实现建议，本提交没有改变分布式发布逻辑：让 rank 0 将发布阶段包装为结构化成功/失败结果；无论成功或捕获普通异常，都进入约定的分布式状态广播；所有 rank 收到同一结果后同步决定返回或抛错，再进入任何成功终态屏障。若 rank 0 被强制杀死、节点失联或 collective 本身失败，广播仍无法完成，仍需保留进程组 watchdog 作为兜底。不要只在 rank 0 加 `try/except` 后让其提前退出，否则其余 rank 仍会挂在 collective。

## 验收边界

以上测试证明的是合成 CPU 接口中的回执字段和校验器合同，以及已有组件回归。它不重新验证真实 Qwen3-8B、NCCL/FSDP 训练、真实 Adapter 导出，也不改变 Task115 的终态。没有创建 Claim，没有运行训练、Merge、GRPO 或评估。
