# Task96 Hindsight-only 固定 DEV40 Closeout

日期：2026-10-19（Asia/Shanghai）  
裁定状态：**EVALUATION COMPLETE / RESULT SEALED**

## 结论

从冻结 M2 初始化进行 5 次 Hindsight 训练更新后，固定 Task86 DEV40 评估为 **8/40 = 20.0%**。这是本轮同一已观察任务池内的单次结果，不是 blind、held-out 或泛化结果。

该结果低于同 manifest 上的 M0（20/40，50.0%）、M2（9/40，22.5%）和 M3（24/40，60.0%）。M3 仍是当前已完成模型中最佳结果。Task96 不支持“这次 Hindsight 训练提升了 DEV 能力”的结论，也不能据此判定 Hindsight 算法在其他配置或任务池上无效。

## 训练与模型身份

| 项目 | 记录 |
|---|---|
| 路线 | 冻结 M2 → Hindsight，seed17，5 updates |
| 训练完成 | 5/5 global updates，80/80 fresh rollouts |
| Critic 机制 | 80/80 输出有效，fallback=0；5 个 pre-optimizer gate 均报告 Hindsight 条件和非平凡 turn-credit variation |
| Teacher / evaluation side effects during training | teacher forward=0 |
| 训练批次 raw reward | U1 0.7500；U2 0.8750；U3 0.9375；U4 0.3750；U5 0.2500（训练统计，不是 endpoint 成绩） |
| 导出 | global_step_6/policy，7 个 safetensors shards、399 tensors |
| 导出树 SHA256 | e67c7750b33d38fcf5b6084b4818fc55de77ba002f9ffc1bae38b75130b52b61 |
| 相对 M2 权重变化 | BF16 对齐后 320/399 tensors、260,382,796/8,190,735,360 elements 改变（3.17899%）；这是参数变化证据，不是能力证据 |

训练 gate 事件中有一个历史遗留事件名包含 task95。其 payload、condition、Task96 provenance 和对应训练账本均指向本次 Task96 Hindsight；报告以这些字段和账本为准，不把旧事件名解释为训练配置。

## 固定 DEV40 结果

| 模型 | 路线 | 成功 |
|---|---|---:|
| M0 | 原始初始化 | 20/40（50.0%） |
| M2 | M0 + Terminal SFT | 9/40（22.5%） |
| M3 | M2 + GRPO U5 | 24/40（60.0%） |
| Task96 H | M2 + Hindsight U5 | **8/40（20.0%）** |

四组评估的 manifest SHA256 完全相同：abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4。

Task96 H 的 paired slot 对照：

| 配对 | 两者成功 | 仅 H 成功 | 仅对照成功 | 两者失败 |
|---|---:|---:|---:|---:|
| H vs M0 | 8 | 0 | 12 | 20 |
| H vs M2 | 5 | 3 | 4 | 28 |
| H vs M3 | 8 | 0 | 16 | 16 |

按 10 个任务聚合，每个任务有 4 个固定槽位：

| Task ID 后缀 | M0 | M2 | M3 | H |
|---|---:|---:|---:|---:|
| 08d6deda | 0/4 | 0/4 | 4/4 | 0/4 |
| 1d4e5ca1 | 4/4 | 4/4 | 4/4 | 4/4 |
| 3e3b1919 | 4/4 | 0/4 | 4/4 | 0/4 |
| 4b4baeb2 | 4/4 | 1/4 | 4/4 | 4/4 |
| 665388ba | 4/4 | 4/4 | 4/4 | 0/4 |
| 6943a3e3 | 0/4 | 0/4 | 4/4 | 0/4 |
| 952b8148 | 4/4 | 0/4 | 0/4 | 0/4 |
| a01cdd99 | 0/4 | 0/4 | 0/4 | 0/4 |
| a539b78a | 0/4 | 0/4 | 0/4 | 0/4 |
| bee558b4 | 0/4 | 0/4 | 0/4 | 0/4 |

H 的 8 个成功槽全部与 M3 成功槽重合；H 相对 M3 没有新增成功槽。按当前 DEV 槽位，Hindsight 本轮未恢复 M3 的 16 个独有成功槽。

## 执行完整性与资源

- canonical trajectory：40/40；精确比较 manifest 顺序中的 task_id、eval_seed、eval_slot：PASS；40 个键唯一，无重复或遗漏。
- generation requests：160/320 上限；160 条 request-attempt 事件与 summary 计数一致。
- parser failure：6（summary 计数）；runtime failure：0；timeout：0。
- 评估 optimizer updates=0、critic calls=0、teacher forwards=0；blind/Terminal-Bench trajectories=0。
- 唯一评估 claim 已消费；没有重试、恢复或第二次 dispatch。
- evaluator 正常退出，状态为 TASK96_H_HINDSIGHT_EVAL_COMPLETE。
- 评估完成后的服务器快照：8 张 GPU 均为 0 MiB、无 compute PID；磁盘可用 747,551,092,736 bytes。现存服务与容器未被操作。

## 证据与哈希

服务器根目录：/mnt/data/ywj/task96_hindsight_20261019_v1  
评估目录：eval40_hindsight_v1/run

| 文件 | SHA256 |
|---|---|
| 冻结 Task86 manifest | abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4 |
| Task96 evaluation claim | 234bf8a279de419a0d923fb01bf5b6f9c7227329c4916afbd3652728e6883978 |
| claim 前资源快照 | 4d3cdb342c56ea43fdccfa1e7db16d3541c72c4e37cc39ebf3748373441de4df |
| RUN_STARTED | d0d8a8d26d8d06b62ca5d872c2c7a2240f32ba5529962db2662ae676e1a0f6e4 |
| final summary | af6a6e0da4ee74b2286604c3d0620e5914d668ee79ff38c226cccc7ab366e843 |
| events.jsonl | 5e74a07458f2b70d32832e5134b31bed25dc5c33411e59afb89ffc78d30b5944 |
| trajectories.jsonl | cb5721adda1fc816b6e15d9295be3c1a4f952e6e78e250d5fb798317a1ef3988 |
| assistant_outputs.jsonl | 4cc3cac5227b926000035d7e1dbca5ecc2e2cf53f1ace7a5de64ed3d45933a75 |
| Task96 evaluator adapter | bca915c1ac42388702ad8788c0694d07426776c31ae93bddbff2b8abb97cb9d8 |
| pinned evaluator core | bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272 |

Adapter source was published on branch codex/task96-hindsight-dev40-20261019, commit 34b8dc8425fca3ed3f6df45d069ace6af73fc8dc. The report and result evidence are read-only summaries; model weights and raw traces remain on the server.

## 解释边界与最终状态

本轮证明的是：本次 Task96 Hindsight 配置真实完成 5 次更新、Critic 门禁通过，并在冻结 DEV40 上得到 8/40。它不证明所有 Hindsight 训练都会退化；DEV40 是已观察的 in-pool 单 seed 结果，且只代表本实验配置。

Task96 H-only evaluation 已完成并封存。不要复用 claim、恢复训练、重跑评估或添加新的结果臂。后续研究决定交由当前网页端 GPT/Supervisor。
