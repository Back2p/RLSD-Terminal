# Task115 失败分析

## 已确认根因：完成回执 builder 漏写必需字段

训练已走到 `task98_sft_executor.py::_save_sft_artifact_and_receipt()`。SFT-only receipt 的 builder 写入 `generation_requests: 0`、`merge: 0`、`evaluation: 0`，但没有写 `grpo` 字段。随后 `validate_sft_only_completion_receipt()` 对 `grpo` 要求严格等于 `0`，取值使用 `receipt.get("grpo")`；字段缺失得到 `None`，因此拒绝回执：

```text
ValueError: Task98 SFT-only completion receipt mismatch: grpo
```

源码定位（授权提交 `18cd6b7a3053c699c9e78e38ddd374044324c696`）：

- `handoff/task98r/runtime/task98_sft_executor.py`：完成 receipt 初始字典约第 583–638 行；SFT-only 扩展及校验约第 639–660 行。
- `handoff/task98r/runtime/task98_sft_only_claim.py`：禁止 `grpo` 非零的合同约第 351–363 行。

这是确定的工程合同/生产接线错误，证据等级 `VERIFIED`。Task115 中没有发生 GRPO；失败是“未声明 `grpo=0`”而非“GRPO 被执行”。

## 后续 NCCL 超时是次生现象

completion validator 只在 rank 0 的保存分支执行。rank 0 抛出异常后没有抵达最终分布式 barrier；其余 ranks 等待相同流程，约 600 秒后在 NCCL all-reduce watchdog 超时并退出。torchrun failure receipt 记录 `TorchrunNonZeroExit`、return code 1、`retry=false`、`resume=false`。

因此应把主根因归于 rank 0 的 receipt 校验失败；collective 超时是失败传播/清理不完整造成的次生终止。它并不推翻此前训练 step 和 FSDP 诊断已经完成的证据。

## 最小修复方向（未在 Task115 中实施）

在新的、独立授权的代码变更中，让 SFT-only receipt builder 显式写入 `"grpo": 0`，并增加真实 builder → validator round-trip 回归，确保 schema 必需字段与阶段计数合同一致。还应考虑让 rank 0 receipt 写入失败能通过受控的分布式错误传播路径通知其他 ranks，避免 10 分钟 NCCL 等待。

这些是后续修复建议，不构成 Task115 恢复授权。Task115 Claim 已消费；不得补写历史成功回执，不得 resume/retry。
