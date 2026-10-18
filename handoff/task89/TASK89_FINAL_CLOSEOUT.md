# Task89 最终 Closeout：M3 上低学习率 GRPO 增量

日期：2026-10-19（Asia/Shanghai）  
状态：**训练与固定 DEV 评估完成，结果封存；不再重试或追加训练。**

## 结论

Task89 从冻结的 M3 初始化，使用 fresh optimizer、学习率 `3e-7` 完成 5 次 GRPO 更新和 80 条训练 rollout；随后在与 Task86 M3 完全相同的 40 个冻结评估槽位上完成一次 DEV 评估。最终为 **17/40 = 42.5%**，未达到预设的 `≥25/40` 目标，且低于 M3 的 `24/40 = 60.0%`。相对 M3 净少 7 个成功槽，即 **−17.5 个百分点**。

这是同一已观察任务池、单 seed 的描述性结果；不是 blind、外部泛化或统计显著性结论。训练 reward 不等于 DEV 能力。

## 执行与门禁证据

- Task89 训练：5/5 updates，80/80 fresh rollouts，403 generation-request attempts；从封存 M3 权重 fresh-init optimizer，不是恢复旧 optimizer。
- U5 export：`/mnt/data/ywj/task89_m3_lr3e7_20261019/runs/grpo_m3_lr3e7_seed17_u5/exports/global_step_6/policy`；7 shards、399 tensors。CPU loadability 通过。与 M3 导出经 BF16 cast 比较，307/399 tensors、126,464,899/8,190,735,360 elements 不同；这是累计权重差异，不是逐 update 快照证明。
- DEV：固定 manifest SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`；40/40 完成，232 generation-request attempts；parser failure 计数 20，runtime failure 0，timeout 0；mean turns 5.8。
- 评估期 optimizer updates=0、critic=0、teacher=0；blind=0，Terminal-Bench=0。
- v2 preflight：`TASK89_EVAL_PREFLIGHT_PASS_NO_MODEL_CALL`；CUDA initialized=false，model loads=0。一次性 evaluation claim SHA256 `5544a22bfd60c89884b11a8e35c7db0dd9b18421b2422043c1fe956e4b149a9a`。v1 仅在 claim 前因 M3 metadata-view 的受控 symlink 被通用 inventory 拒绝，未创建 claim、未调用模型；v2 使用既有 attestation 和精确 symlink 目标后通过。没有第二次 launch。
- 运行结束后 Task89 evaluator 进程退出，8 卡显存恢复为 0 MiB；未触碰其他用户容器或进程。

## 固定 40 槽结果

| 模型 | 结果 | 与 M0 差值 |
|---|---:|---:|
| M0 原初始化 | 20/40（50.0%） | 基线 |
| M2 Terminal SFT | 9/40（22.5%） | −27.5 pp |
| M3：M2 + GRPO 5 updates | 24/40（60.0%） | +10.0 pp |
| Task88 B-v3：M0 + GRPO 20 updates | 15/40（37.5%） | −12.5 pp |
| **Task89：M3 + GRPO 5 updates，LR=3e-7** | **17/40（42.5%）** | **−7.5 pp** |

Task89 与 M3 的配对键 `(task_id, eval_seed, eval_slot)` 集合完全相同，40/40 唯一匹配：两者都成功 12 槽；仅 Task89 成功 5 槽；仅 M3 成功 12 槽；两者都失败 11 槽。

| Task ID 后缀 | M3 成功槽 | Task89 成功槽 |
|---|---:|---:|
| `08d6deda` | 4/4 | 0/4 |
| `1d4e5ca1` | 4/4 | 4/4 |
| `3e3b1919` | 4/4 | 4/4 |
| `4b4baeb2` | 4/4 | 4/4 |
| `665388ba` | 4/4 | 0/4 |
| `6943a3e3` | 4/4 | 0/4 |
| `952b8148` | 0/4 | 0/4 |
| `a01cdd99` | 0/4 | 1/4 |
| `a539b78a` | 0/4 | 0/4 |
| `bee558b4` | 0/4 | 4/4 |

任务级差异集中：Task89 在 `bee558b4` 上增加 4 个成功槽、在 `a01cdd99` 增加 1 个；M3 在 `08d6deda`、`665388ba`、`6943a3e3` 各多 4 个成功槽。不能把 17 个成功与 24 个成功当作独立样本，也不能从这些关联直接归因于学习率。

## 诊断性观察与边界

Task89 相比 M3 的 generation requests 为 232 vs 154、parser-failure 计数为 20 vs 10、mean turns 为 5.8 vs 3.85。它们提示动作轨迹/解析值得后续只读比较，但本次数据本身不能证明它们导致成功率差异。当前没有足够证据把负结果归因于 `3e-7` 学习率、策略漂移、parser 或某个任务机制。

## 关键封存哈希

| 证据 | SHA256 |
|---|---|
| Task89 execution plan | `62509af8f8d25d75be5c35b6bf990545c515e56658babe0dc05c6c73feca587d` |
| resolved training config | `eeb5fc173500daff35e1fec73f4f91e7e3096c632d61ce6dd0266bc7f0bb9f6f` |
| training schedule | `731221f6c9b92e351361ea47db343b78a1d0653bfe903303be6380564ae90baf` |
| training parquet | `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c` |
| evaluation adapter v2 | `56917486f1b2dad75a99881244522a39605e24631715a7b802db0555480fb0e8` |
| evaluation preflight | `380bb54a9d123eab8ba1de62d50ac5ae31278947cefcd6be1d5da10c1f04f76c` |
| preflight resource snapshot | `8ef6beb5d4a0d545fad844f07cd726f5be8a8a8ca4d98d9548da1fecc3aa3658` |
| eval claim | `5544a22bfd60c89884b11a8e35c7db0dd9b18421b2422043c1fe956e4b149a9a` |
| final summary.json | `3b1d66ad4fa15805dbef704b9eaadec25835192b348309308639fdf3176e24f4` |
| final trajectories.jsonl | `8318352ea946ae984d68aeda1495283492cf5a293205683a206862ec3f92babe` |
| final events.jsonl | `b033f656f22d0a851116250d727804269dcac95a3c98c54c3396e0dc12479897` |
| final assistant_outputs.jsonl | `5d2e7b2ccf25fe33280ea7e71f51ccc13a727b1253e70706a2d513385163caee` |

服务器原始产物位于：`/mnt/data/ywj/task89_m3_lr3e7_20261019/runs/task89_lr3e7_dev40_v2/`。原始模型、轨迹、事件日志与 claim 均保留；本 closeout 不替代原始证据。
