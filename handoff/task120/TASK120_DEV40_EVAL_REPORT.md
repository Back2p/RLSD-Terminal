# Task120 固定 DEV40 评估结案

## 终态

正式执行终态：`FAILED / ONE_SHOT_CONSUMED`。Task120 的唯一 Claim 已消费；不得恢复、重试或补跑。

评估器实际完成了 40/40 个槽位，并写入 summary、轨迹和事件账本；summary 记录 28/40（70%）。但 runner 在最终轨迹身份校验时因 list/tuple 类型错配抛错，没有生成完成回执或配对 CSV。因此，28/40 是对封存的完整运行数据进行独立只读核验后的**事后重建值**，不是 runner 签发的 Task120 完成结果。候选模型不再是 `NOT EVALUATED`，但 Task120 不能标记为 `EVAL_COMPLETE`。

候选：`M2_POSTHOC_CANDIDATE`。范围仅为单次、反复观察过的 Task86 in-pool DEV40 诊断，不是独立泛化结果。

## 执行阶段

| 阶段 | 结果 |
|---|---|
| PCI 四字段规范化 CPU 回归 | PASS；domain、bus、device、function 均严格比较 |
| 真实 vLLM 0.9.2 设备探针 | PASS；一次执行，未加载模型、未生成、未创建 Claim |
| 新鲜 preflight 与 Claim 前资源门禁 | PASS；八卡 UUID/PCI 映射及空闲状态通过 |
| 唯一 DEV40 运行 | Claim 后执行；真实模型加载并完成 40 个槽位 |
| summary 与轨迹计数 | 事后核验 40 个唯一槽位，奖励与 summary 一致 |
| runner 最终验收 | FAIL；预期 key 为 list-of-lists，观测 key 为 tuples，直接比较误拒 |
| completion receipt / 正式 paired CSV | 未生成 |

## 封存 summary 字段

| 指标 | 值 |
|---|---:|
| 完成轨迹 | 40/40 |
| summary 成功数 | 28/40（70%） |
| 模型调用 | 172 |
| parser failure | 7 |
| runtime failure | 0 |
| timeout | 0 |
| 平均 turns | 4.3 |

以上数值来自已封存的 summary 和轨迹；不得把它们改写成 runner 正常通过的 Task120 完成收据。

## 事后配对核验（非正式 completion receipt）

使用封存的 40 条候选轨迹、冻结 DEV manifest 和 SHA 匹配的历史 M0/M2/M3 轨迹，只做离线计数，没有再次加载模型、调用生成器或运行 Verifier。

| 比较 | 两者成功 | 仅历史基线成功 | 仅候选成功 | 两者失败 |
|---|---:|---:|---:|---:|
| M0 20/40 | 16 | 4 | 12 | 8 |
| 原 M2 9/40 | 9 | 0 | 19 | 12 |
| M3 24/40 | 24 | 0 | 4 | 12 |

按任务的事后候选成功数：

| 任务短 ID | 候选成功 |
|---|---:|
| `952b8148` | 0/4 |
| `08d6deda` | 4/4 |
| `a01cdd99` | 0/4 |
| `1d4e5ca1` | 4/4 |
| `665388ba` | 4/4 |
| `3e3b1919` | 4/4 |
| `4b4baeb2` | 4/4 |
| `6943a3e3` | 4/4 |
| `a539b78a` | 0/4 |
| `bee558b4` | 4/4 |

这些配对值是对原始数据的事后重建，保留失败状态与证据边界；不要将其包装成正式的 Task120 completion receipt。

## 根因与后续边界

Task118 `_historical_baselines()` 将有序键序列序列化为 `list[list]`。Task120 把该值交给 `_load_historical_trajectories()`；后者从轨迹中构造 `list[tuple]` 并直接比较。值相同但容器类型不同，导致确定性误拒。离线将 manifest 和观测身份规范化为 tuple 后，40 个 key 数量、唯一性和顺序均匹配。

该问题发生在全部生成完成后的数据验收阶段，不改变本次生成结果，也不解除 one-shot 规则。不得改写原 Claim、failure receipt 或运行文件。任何未来代码修复和评估都必须使用新的独立任务与授权。

## 证据索引

服务器原始证据的只读副本位于 [`evidence/final_run/`](evidence/final_run/)；其中不包含 `assistant_outputs.jsonl`。关键摘要：

- Claim SHA256：`0f9e24ed407d63adc5137d5241aa918efebd281f37031e0864e34be3f44f5c4d`
- `RUN_STARTED.json` SHA256：`2a04510072c4c1551befa86143dabe7cc70140fac32c1b7dbf1a86604804461b`
- summary SHA256：`3df59334316ab3397569a388a06cc0f6350955741a1717972d62d374b18e2e91`
- trajectories SHA256：`4ef9b5f54ee1d889ca9b0b6b8126a8daec3726de78e3c8c148cfc3c382084e56`
- events SHA256：`c5fd477434d7ef8c1156926d3874676325ef4c7b3e6a2646b1698c202a11c164`
- failure receipt SHA256：`70de8e06c15558857443d81da5e17e5efaa62b5ab92a6809cbca52397bcd4ca8`

文件完整性清单见 [`SHA256SUMS.txt`](SHA256SUMS.txt)。
