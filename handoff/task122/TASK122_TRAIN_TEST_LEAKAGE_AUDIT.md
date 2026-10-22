# Task122 TRAIN/DEV 泄漏与候选池独立性审计

## 判定摘要

**按模型运行记录的 task ID：候选 24 与已审计训练、DEV 和模型选择集合交集为 0。**

**按研究者盲测标准：不通过。** Task87 资格审查曾检查候选任务源与参考解；Task122 又读取了全部 model-visible prompt 做词面相似性筛查，并意外显示 `b4502202` 的一小段 truth 字段。故该集合可以作为“对这些模型此前未评估的任务 ID”候选，不可称为未经研究者接触的 blind test。

**按当前可运行性：不通过。** 24 个冻结路径 SIF 全部缺失；candidate task source 与历史 verifier 存在，但完整输入态不能仅由 observation hash 重建。Task122 没有容器或 Verifier 运行。

## 核对对象和交集

| 数据/实验来源 | 已核对的任务范围 | 与 Task122 24 候选的 task-ID 交集 | 证据/限制 |
|---|---:|---:|---|
| Task83 V2、Task83 run02、Task36、Task53、Task86 M3 历史 positive provenance | Task87 审计归并为 10 个旧 TRAIN 任务 | 0 | Task87 `TASK87_DATA_SUPPLY_AUDIT.md`；轨迹来源跨多个策略版本，不能混成同一训练集 |
| Task86 TRAIN / heldout DEV | 10 TRAIN + 10 DEV | 0 | Task86 split/eval manifest；DEV40 为已反复观察集合 |
| Task97 扩展 SFT | 10 TRAIN 任务、48 条轨迹/265 Actions | 0 | 服务器 Task97 selected dataset manifest SHA `f7906b…bcd8` |
| Task106 / Task108 smoke | `1ae11682` 所在 TRAIN 任务 | 0 | 该任务在 Task86/Task97 TRAIN 集；不是本候选池成员 |
| Task115 SFT | Task97 数据 | 0 | 训练源为 Task97 扩展集；Task115 仍 FAILED / ONE_SHOT_CONSUMED |
| Task118–121 | Task86 原 40-slot DEV | 0 | Task121 接受的是 Task120 的事后 28/40 开发集数据 |
| Task98–117 其他组件/工程活动 | 未引入 Task122 候选 task ID 的已记录样本 | 0（已记录材料） | 不是对所有历史私有文件或模型预训练数据的完整取证 |

Task87 的 blind primary/alternate 24 个 ID 与旧 Task36/Task86 20-task pool 在 ID 上不重叠。Task86/Task97 及后续 SFT/M3 相关任务沿用旧 TRAIN/DEV 集；Task118–121 只复用 Task86 DEV40。Task122 候选详情及其身份哈希列在同目录 `TASK122_FROZEN_EVAL_MANIFEST.json`。

这个 0 交集结论限于可读取的 manifest、provenance、split 和报告。它不证明模型预训练语料中从未出现相似文本，也不证明语义上没有近重复。

## 语义相近与身份风险

- 24 个 source tree 均复核到 Task87 冻结 SHA；24 个 `model_visible_description_sha256` 不同。
- 全部候选只具有 `programming` 这一宽泛 task.toml 标签，无法据此宣称 24 个独立任务族。
- 固定词面筛查：将 prompt 转成 token set、使用固定通用停用词集合，计算 Jaccard。276 对中 55 对 ≥0.18，最大 0.268（`f592bd63` 与 `25f37b29`）。筛查仅是人工复核排序工具；本轮没有做逐对语义裁决，不从任务文本推断独立性结论。
- 历史 SIF SHA 有 24 个冻结值，但当前冻结路径 0/24 存在。没有逐镜像执行当前文件 SHA 核验，因为文件不存在；本轮也没有进行全用户目录全部 SIF 的内容哈希扫描。
- `initial_state` 可用证据是历史 observation SHA256，不是完整快照或可恢复状态；新的评估前仍需可靠 reset/clone 流程。
- 每个 task 的 verifier 相对路径与源码 SHA 可追溯到已复核的源树，但 Task122 未运行 Verifier，未验证当前依赖/接口仍匹配。

## 暴露与污染记录

1. Task87 qualification 为 model-free（无模型调用），但研究者看到任务源及 reference solution，并记录过 pristine/reference verifier reward。这消除了“模型通过该 qualification 已经看过题目”的担忧，却没有消除研究者掌握答案的风险。
2. Task122 读取了所有 model-visible prompt 文本以计算词面相似度。候选池并非 prompt-blind。
3. Task122 分析曾意外展示 `task_000000_b4502202` 的部分 `truth` 字段；该 ID 已在 manifest 中标注。没有运行模型、Verifier、训练或据结果替换任务。
4. Task87 有另两个非 blind TRAIN/DEV 新镜像 qualification 失败案例，reward=0；它们不在该 24 候选集中，不作为通过候选或替代任务。

## 结论与命名建议

当前可作的准确表述是：

> 24 个 Task87 预留任务在已审计 Task83/Task86/Task97–121 的模型运行中没有 task-ID 重叠或已记录模型评估；但任务和 reference 已被研究者接触，语义独立性未完全裁决，且 24/24 冻结路径 SIF 缺失。因此该集合是一个待恢复、非研究者盲的 model-held-out 候选池，尚不具备正式测试准入。

如果最终研究问题要求真正 blind 的独立泛化，建议找一批未被研究者看过 prompt/reference 的任务，由独立 custodian 在模型、数据和协议冻结后揭盲；不要把现有 Task87 pool 重新命名为 blind。
