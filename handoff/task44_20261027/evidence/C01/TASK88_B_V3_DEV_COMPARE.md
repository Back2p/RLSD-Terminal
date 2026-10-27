# Task88 B-v3 U20 固定 DEV 评估结案

**状态：完成（40/40）；不再启动任何训练、评估或重试。**

## 结论

B-v3（从冻结 M0 直接进行 20 次 GRPO 更新）在冻结的 Task86 40-slot DEV 上得到 **15/40（37.5%）**。同一评估清单上已有结果为 M0 **20/40（50.0%）**、M2 **9/40（22.5%）**、M3 **24/40（60.0%）**。因此本次 B-v3 比 M0 低 5 条（−12.5 个百分点），比 M3 低 9 条（−22.5 个百分点）；比 M2 高 6 条（+15 个百分点）。

这是单次、单种子、已检查过的任务池内 DEV 结果。不是 blind、外部泛化或显著性证据。B-v3 与 M3 的初始化及 GRPO 预算不同，不能据此单独归因 SFT 的因果作用。

## 训练与导出背景

- B-v3：20/20 optimizer updates、320/320 unique training rollouts；训练 U20 的 mean raw reward 为 0.6875、pass@4 为 1.0。这些是训练批次指标，不是 endpoint 成功率。
- U20 导出：7 个权重 shard；CPU 结构加载通过；399 个 tensor 中 334 个相对 M0 有变化，BF16-aligned changed elements 为 510,370,055 / 8,190,735,360。
- U20 export tree SHA256：`b71b53739fcd86e24e1543f76e69666798866274bcc90b5e0a4cdf68dc70811a`。
- 训练 closeout：commit `664854798e303c197497f02a0baaff580a3557fd`，blob `5014ca788ad6e406d7110c09f7c988ef3006ed47`。

## 本次评估完整性

- 固定 Task86 manifest：40 entries、10 个 task；SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`。
- 四种模型的 40 个 canonical result 均按 `completed=1..40` 对齐清单顺序，task_id 与 slot 匹配。结果事件没有单独记录 seed；seed 身份通过完成序号映射回冻结 manifest。
- 本次唯一 evaluation claim SHA256：`9e4516444045a9b0bf2ba88ad6663dd2fd256f09e439ec0f830e57ee1bd03934`；没有 retry/resume。
- B-v3 evaluator adapter SHA256：`e5161b5e1d8fbebd37a966528f4a890b635bd823efe8bc7499f9939e8f137267`。
- 完成 40/40；generation requests 258/320；evaluation optimizer updates=0、critic=0、teacher=0、blind=0；runtime failures=0、timeouts=0。summary 的 parser_failure_count=29 是事件计数，不应直接解释为 29 个互斥失败槽位。
- 总体平均 turns：6.45。

## 同槽位配对结果

“仅 B-v3 成功”与“仅对照成功”按冻结清单中的同一 task/seed/slot 顺序逐项比较。

| 配对 | 两者成功 | 仅 B-v3 成功 | 仅对照成功 | 两者失败 | 净差 |
|---|---:|---:|---:|---:|---:|
| B-v3 vs M0 | 11 | 4 | 9 | 16 | −5 |
| B-v3 vs M2 | 8 | 7 | 1 | 24 | +6 |
| B-v3 vs M3 | 15 | 0 | 9 | 16 | −9 |

### 每任务成功槽位数（每任务 4 个冻结槽位）

| Task ID | M0 | M2 | M3 | B-v3 |
|---|---:|---:|---:|---:|
| task_000000_952b8148 | 4/4 | 0/4 | 0/4 | 0/4 |
| task_000000_08d6deda | 0/4 | 0/4 | 4/4 | 0/4 |
| task_000000_a01cdd99 | 0/4 | 0/4 | 0/4 | 0/4 |
| task_000000_1d4e5ca1 | 4/4 | 4/4 | 4/4 | 4/4 |
| task_000000_665388ba | 4/4 | 4/4 | 4/4 | 4/4 |
| task_000000_3e3b1919 | 4/4 | 0/4 | 4/4 | 3/4 |
| task_000000_4b4baeb2 | 4/4 | 1/4 | 4/4 | 0/4 |
| task_000000_6943a3e3 | 0/4 | 0/4 | 4/4 | 4/4 |
| task_000000_a539b78a | 0/4 | 0/4 | 0/4 | 0/4 |
| task_000000_bee558b4 | 0/4 | 0/4 | 0/4 | 0/4 |

## 结果文件与身份

远端 run root：`/mnt/data/ywj/task88_grpo_20261018/runs/task88_b_v3_u20_dev_eval_v1/B_V3_U20`

| 文件 | SHA256 |
|---|---|
| summary.json | `0c393070cd6934f6c03e2c41fc66f660d834cf72c687abd6fc8952f09d088c2b` |
| events.jsonl | `57a85722a99ec7a7b70efef89394896005348e0ef033627d21ea3f37f441865d` |
| assistant_outputs.jsonl | `a1814a15b02dd5e17ec0dbe95d039c5577ff23a6d4bdcbfeaaae02bb36fae112` |
| trajectories.jsonl | `3ca23edfae879697e79a67f1cfca77aceded6c09454bb6608dbafedd9c447541` |
| RUN_STARTED.json | `13254f3b1d5e1811b20979522ef4e71617c36d27eb4c55d8fbd2c44bb9f12aac` |
| frozen manifest | `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` |
| one-shot claim | `9e4516444045a9b0bf2ba88ad6663dd2fd256f09e439ec0f830e57ee1bd03934` |

评估结束后 runner 已退出、8 张 GPU 均回到 0 MiB；`/mnt/data/ywj` 可用空间约 846.2 GB。未触碰其他用户容器或进程。

## 边界与后续

B-v3 的结果不支持“把 GRPO 从 5 次延长到 20 次即可超过 M0/M3”这一预期；它仍是单次任务池内观察，不能外推到 blind。没有任何后续训练或评估授权被本次结案消耗。保留所有结果与失败轨迹，不挑选 checkpoint、不重试。
