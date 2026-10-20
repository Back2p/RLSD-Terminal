# 本周 Terminal SFT / GRPO 实验统计

**周会初稿｜2026-10-20｜只读统计**

## 一句话结论

同一组已反复观察的 40 个 DEV 槽位上，当前最好结果是 **M3（M2→GRPO 5 次更新）24/40=60%**。单独增加 Terminal SFT 的 M2 为 9/40；直接从 M0 做 20 次 GRPO 的 Task88 为 15/40；M3 上再做 5 次低学习率 GRPO 的 Task89 为 17/40；Hindsight-only 的 Task96 为 8/40。Task98 扩展数据链只完成了部分 SFT / merge，未完成 GRPO 和 DEV40，**没有新成功率结果**。

## 主要结果

| 模型 / 实验臂 | 起点与训练 | 训练量 | 固定 DEV40 | 相对 M0 | 状态 |
|---|---|---:|---:|---:|---|
| M0（Task86 冻结初始化） | Task83 merged-SFT 初始化；不是 raw Qwen3 | Task86 新增更新 0 | **20/40（50.0%）** | 0 pp | 完成 |
| M2（Terminal SFT） | M0→成功轨迹 SFT | 17 次 SFT 更新；24 条成功轨迹、135 个 Action 样本 | **9/40（22.5%）** | −27.5 pp | 完成 |
| M3（SFT+GRPO） | M2→纯 GRPO | 5 次更新 / 80 条新 rollout | **24/40（60.0%）** | +10.0 pp | 完成；当前最佳 |
| Task88 B-v3（直接 GRPO） | M0→纯 GRPO | 20 次更新 / 320 条 rollout | **15/40（37.5%）** | −12.5 pp | 完成 |
| Task89（低 LR 增量） | M3→纯 GRPO，LR=3e-7 | 5 次更新 / 80 条 rollout | **17/40（42.5%）** | −7.5 pp | 完成 |
| Task96（Hindsight-only） | M2→Hindsight | 5 次更新 / 80 条 rollout | **8/40（20.0%）** | −30.0 pp | 完成；有效 Hindsight 配置 |
| Task98（扩大 SFT 数据链） | M0→48 条认证轨迹 SFT→merge→GRPO 计划 | Attempt-02、03 各 SFT 34/34；仅 Attempt-02 merge 完成；GRPO 0 | **未评估（—）** | — | 三个 claim 已耗尽；链路未完成 |

**口径：**已完成评估均使用冻结 DEV manifest SHA `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`，10 个任务×每题 4 个槽位。2026-10-20 只读核查 manifest：`eval_seed=311/313`，各配 `eval_slot=0/1`，评估温度为 0。历史训练 seed17 与评估槽位 seed 不是同一字段；本 PPT 不使用“40 次单 seed 测试”表述。这是已反复观察的 in-pool DEV，不是 blind、外部泛化或统计显著性结论。M0 指 Task86 冻结初始化模型，不是未经训练的原始 Qwen3。不同实验的初始化、方法和更新预算并不完全相同，表中差值是描述性比较，不是单因素因果效应。

## 两条最有数据支持的观察

### 1. GRPO 在本轮 M2 路线上恢复了 SFT 的分数下降，但 SFT 的独立作用尚未隔离

M0→M2 配对结果是：两者成功 9 槽、仅 M0 成功 11 槽、仅 M2 成功 0 槽、两者失败 20 槽。M3 对 M2 则是两者成功 9、仅 M3 成功 15、仅 M2 成功 0、两者失败 16。M3 对 M0 是两者成功 16、仅 M3 成功 8、仅 M0 成功 4、两者失败 12。因此 M3 在这组固定槽位上比 M0 净多 4 个成功槽（+10 pp），并恢复了 M2 相对 M0 的下降。但缺少同样从 M0 初始化、同为 5 次更新的直接 GRPO 对照，不能据此证明 SFT 对增益是必要原因。

### 2. 更多更新或换成 Hindsight，并未在这批 DEV 上带来更高总分；不同模型仍有任务覆盖差异

Task88 的 M0→GRPO 20U 为 15/40；Task89 在 M3 上再做 5U 为 17/40；Task96 Hindsight 为 8/40，均低于 M3 的 24/40。Task88 相对 M3 有 9 个 M3-only 槽、0 个 B-v3-only 槽；这 9 槽集中在 3 个任务（4、4、1）。Task89 与 M3 同时成功 12 槽、仅 M3 成功 12 槽、仅 Task89 成功 5 槽、两者均失败 11 槽：Task89-only 的 5 槽集中在 `bee558b4`（4）和 `a01cdd99`（1），M3-only 的 12 槽集中在另外 3 个任务（各 4）。Task89 相对 M3 净少 7 槽（−17.5 pp），相对 M0 为 −7.5 pp。这说明总分之外存在任务覆盖变化，但不能据已看过的 task ID 建路由器。Task96 的 8 个成功槽全部与 M3 重合，M3 的成功覆盖 6/10 个任务，Hindsight 为 2/10 个任务。

## 开销与解析事件

每个已完成评估均为 40 条轨迹；读取封存的逐轨迹账本后，生成请求尝试数 / parser failure **事件数**分别为：M0 211/19、M2 170/5、M3 154/10、Task88 258/29、Task89 232/20、Task96 160/6。所有这些 closeout 的 runtime failure 与 timeout 均为 0。Parser failure 是事件计数，可能一条轨迹出现多次，不能当作互斥失败槽数，也不能单独说明它导致成功率变化。Task90 的 M3 parser-recovery 包装器为 24/40，与 M3 完全相同；恢复回调 0 次，parser 事件 11（M3 为 10），不构成方法提升。训练开销按各臂真实更新数和 rollout 数报告；由于可统一核对的 wall-clock 计时口径不齐，本报告不横向比较总训练时长。

## Task98 进度边界

扩大数据已通过认证：48 条唯一成功轨迹、265 个 Action 样本，覆盖 TRAIN10，共 26,654 个 Action token。Attempt-01 在训练开始前失败；Attempt-02 完成 SFT 34/34 并完成 M2′ merge，但 GRPO preflight 被空的 controller GPU 可见性拦截；Attempt-03 再完成 SFT 34/34，却在 merge staging 前因 controller 保留 GRPO 所需 GPU UUID、而 CPU merge 检查要求 `CUDA_VISIBLE_DEVICES` 为空而失败。三个 claim 均已消耗。Task98 没有 GRPO 更新或 DEV40，结论是**未评估**，不是 0/40，也不是扩展 SFT 假设的负结果。

## 周会后下一步

先保留 M3=24/40 为当前最佳已测结果，不再用这组反复观察的 DEV40 追分或调参。若继续研究，应在新授权下先解决 Task98 的 stage-scoped 环境隔离，再预注册同初始化、同 GRPO 预算的对照（M0→GRPO 与 M0→SFT→GRPO），使用独立任务池并尽量多 seed；这样才能分别回答 SFT 和 GRPO 的贡献。当前不启动任何新实验。

## 2–3 页汇报大纲（文字版）

1. **我们想提高简单 Terminal 任务的成功率：本周实际比较了哪些训练路线？** 展示 M0→M2→M3 流程、成功轨迹和 10×4 DEV 口径，区分训练 rollout 与独立 Verifier 结果。
2. **M3 当前最高，但更多 GRPO 更新没有自动带来更好分数。** 展示主结果表与 M3 对 M0/M2、Task88/89/96 的配对转移；把 parser failure 标为事件而非失败槽。
3. **结果是初步观察，不是因果或泛化结论；下一步要做预算匹配的独立对照。** 说明 Task98 未评估及其工程边界，给出周会后待授权的受控设计。

版式建议：16:9 白底、酒红色结论标题、浅灰表头；用可编辑表格和配对计数，不做数字墙、不加入装饰图标。

## 核验细节

逐轨迹原始账本的 40 个 `(task_id, eval_seed, eval_slot)` 键在 M0、M2、M3、Task88、Task89、Task96、Task90 之间逐项及顺序一致；每组均 40 个唯一键、10 个任务各 4 槽。配对 CSV 只保留任务键、成功标记和 parser-event 数，不包含 prompt、模型输出或环境内容。结果来源、commit、远端原始路径与 SHA256 见 [证据索引](WEEKLY_EVIDENCE_INDEX.md)。
