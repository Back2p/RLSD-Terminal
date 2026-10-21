# Task120 封存运行数据事后核验

状态：`POSTHOC_DATA_RECONCILED / RUNNER_FAILED / CLAIM_CONSUMED`。

本核验只读取 Task120 已封存的 claim、summary、trajectory、event、failure 文件和冻结比较数据。没有启动模型、生成请求、Verifier、评估器重跑或修改服务器原始现场。

## 核验结果

- 候选 trajectory 文件含 40 条轨迹记录；每条 reward 都是二值整数。
- 40 个 `(task_id, eval_seed, eval_slot)` 唯一，按冻结 DEV manifest 顺序完全匹配。
- 奖励求和为 28；与 summary 的 `success_count=28`、`success_rate=0.7` 一致。
- summary 状态字段为 `TASK120_POSTHOC_DEV40_EVAL_COMPLETE`，`completed_trajectories=40`，`model_calls=172`。
- event ledger 中 `target_model_generation_request_attempt` 为 172，与 summary 一致。
- M0、原 M2、M3 历史轨迹 SHA 分别匹配冻结常量，40 个比较槽位均对齐。
- Task120 completion receipt 和正式 transition CSV 不存在；failure receipt 保持 `FAILED / ONE_SHOT_CONSUMED`。

## 失败原因

运行器在 `_load_historical_trajectories()` 的最终校验失败。冻结 adapter 的 `_historical_baselines()` 将 `ordered_slot_keys` 返回为 `list[list]`；校验器从候选轨迹解析出 `list[tuple]`。运行器直接以 `observed_keys != expected_keys` 比较两种不同容器类型，因此即使 40 个三元组的值与顺序一致，也会判为不匹配。

诊断实验只是在本地/服务器只读数据上将双方键规范化为 `(str(task_id), int(seed), int(slot))` 后比较，不改动原件。建议未来修复在生产入口统一键类型，并添加由 `_historical_baselines()` 实际输出驱动的 CPU 回归；不得据此恢复 Task120。

## 事后重建的配对数

| 比较 | both success | baseline only | candidate only | both fail |
|---|---:|---:|---:|---:|
| M0 | 16 | 4 | 12 | 8 |
| 原 M2 | 9 | 0 | 19 | 12 |
| M3 | 24 | 0 | 4 | 12 |

以上只作为封存数据的事后审计结果。正式任务状态仍为失败；不可用本表伪造 Task120 完成回执。

## 关键文件哈希

| 文件 | SHA256 |
|---|---|
| Claim | `0f9e24ed407d63adc5137d5241aa918efebd281f37031e0864e34be3f44f5c4d` |
| Summary | `3df59334316ab3397569a388a06cc0f6350955741a1717972d62d374b18e2e91` |
| Trajectories | `4ef9b5f54ee1d889ca9b0b6b8126a8daec3726de78e3c8c148cfc3c382084e56` |
| Events | `c5fd477434d7ef8c1156926d3874676325ef4c7b3e6a2646b1698c202a11c164` |
| Failure receipt | `70de8e06c15558857443d81da5e17e5efaa62b5ab92a6809cbca52397bcd4ca8` |

完整只读证据副本和校验清单位于本目录的 `evidence/final_run/` 与 `SHA256SUMS.txt`。
