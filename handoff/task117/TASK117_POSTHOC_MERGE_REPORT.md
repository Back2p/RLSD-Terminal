# Task117 Post-hoc CPU Merge 报告

## 结论

`POSTHOC_CPU_MERGE_COMPLETE`。Task115 Adapter 候选已按独立来源合同完成一次 CPU-only LoRA 合并，保存后的 Qwen3 模型通过 safetensors 完整性检查和 CPU 重载检查。Task115 仍保持 `FAILED / ONE_SHOT_CONSUMED`；本次没有补造其 SFT completion receipt，也没有把候选命名为标准 M2′。

Task117 没有执行 forward、generation、GRPO、DEV40 或其他评估。CPU 重载只证明序列化产物可被当前固定 Transformers 环境加载，不代表模型能力已验证。

## 执行与来源

- Task117 runner commit：`57738d48a290540a554e7a05f4c20dcfa82a91b6`
- Task116 来源：`7bf46d18334622368b4ad6c6cc7a5335989f9f04`，verdict 为 `ARTIFACT_CANDIDATE_VERIFIED`
- Task115：`FAILED / ONE_SHOT_CONSUMED`；原始 completion receipt 不存在；最终各 rank optimizer apply 数没有独立持久化回执
- 唯一 Task117 claim：`TASK117-POSTHOC-MERGE-c1268d3faf0b48498b973b6905c5f48a`
- Claim SHA256：`225a8e03e68173dfebdbfa25054ee1ee732e1163687aa0e58a7326bc127f5671`
- Merge receipt SHA256：`09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9`
- 合并时间：2026-10-21 12:40:27–12:41:45 UTC

第一次只读预检发现 runner 对文件树摘要使用了与冻结 receipt 不同的序列化方式。逐文件比对显示 M0 的 14 个文件都匹配；问题在于 runner 用制表符串接，而冻结身份使用排序后的规范 JSON。该算法在 claim 创建前修正并加入回归测试。最终运行的是上述 `57738d48` 提交，未消费第一次预检，也未创建 claim。

## 执行证据

- 最终服务器固定环境 CPU 测试：4/4 PASS，包含小型 Qwen3 + PEFT `safe_merge=True`、保存、safetensors 检查及 CPU 重载；没有 forward。
- 最终生产输入预检：`PRECLAIM_PASS`。M0、Adapter、Task115 原始状态、Task116 verdict、Tokenizer、依赖版本、CPU 可见性、输出路径与资源门槛均通过。
- 预检期间模型加载数、Adapter 加载数、merge 数及 forward/generation 均为 0。
- 执行 Claim 后：M0 CPU 加载 1 次，Adapter 加载 1 次，安全合并 1 次，输出模型 CPU 重载 1 次；CUDA 不可用且未初始化。
- 最终 receipt 与文件树独立复核一致；Task115 的 Claim、consumed marker、run-start、failure 和 Adapter 未变化，completion receipt 仍缺失。
- Task117 failure receipt 不存在，staging 目录已通过原子发布消失；未发现仍在运行的 Task117 merge 进程。

详细 claim、preflight、事件日志、测试记录和 receipt 见 `evidence/` 与 `TASK117_MERGE_RECEIPT.json`。

## 结果摘要

| 项目 | 结果 |
|---|---|
| 结果名称 | `M2_POSTHOC_CANDIDATE` |
| 状态 | `POSTHOC_CPU_MERGE_COMPLETE` |
| 服务器模型目录 | `/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE` |
| 输出文件 | 14 个，16,397,433,728 bytes |
| 输出树 SHA256 | `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` |
| safetensors | 4 个文件、399 个张量、8,190,735,360 个元素，均为 BF16 且有限、非空 |
| 目标权重变化 | q/k/v/o 共检查 144 个张量，144 个发生变化；变化元素 302,085,263 |
| Tokenizer | 保存前及 CPU 重载后均通过：词表、special tokens、PAD/EOS 一致，词表大小 151,669 |
| CUDA / forward / generation | CUDA 不可用且未初始化；forward=0，generation=0 |
| GRPO / Evaluation | 0 updates，0 evaluations |

执行前可用磁盘 729,215,442,944 bytes、可用内存 525,533,593,600 bytes；执行后 `/mnt/data/ywj` 可用空间快照为 712,817,905,664 bytes。上述是服务器瞬时快照，不是长期配额承诺。

## 解释边界与后续

Task117 证明的是一个可追溯的 CPU 合并产物，不证明 Task115 原始训练流程验收成功，也不证明合并模型在任务上有效。由于 Task115 缺少原始 completion receipt 和独立持久化的最终 per-rank apply 计数，Task117 receipt 保留了该来源限制。

后续若要评估此模型，必须由 Supervisor 对 `M2_POSTHOC_CANDIDATE`、Task117 receipt、固定评估集、评估器身份、资源及新的一次性 claim 另行授权。当前 Task117 不包含也不默示任何模型评估授权。
