# Task103｜TRAIN 数据与观测能力准入审查

**结论：`BLOCKED_FOR_NEW_SCIENTIFIC_TRAINING_AND_INDEPENDENT_EVALUATION`。**

本包是 2026-10-20 的只读审查。没有启动容器、模型、GPU、API、训练或评估；没有消费 claim；没有修改、删除或迁移服务器资产。Task101 磁盘清理仍封存，本包没有触碰其 staging 候选。

## 结论摘要

- Task86 冻结的 10 个 TRAIN 任务与 10 个 DEV 任务按 task ID、source-tree SHA256、独立 verifier 文件 SHA256 不重叠；10 个 TRAIN SIF 的现场 SHA256 均与冻结 manifest 一致。该 DEV40 已反复观察，不能再称为 blind。
- Task97 有一份已通过 model-free 数据预检的扩展 SFT 数据：48 条唯一认证成功轨迹、265 个 Action 样本、26,654 个 Action token，覆盖上述 10 个 TRAIN 任务；没有由该数据预检产生模型调用或更新。它证明的是数据候选身份，不是训练效果。
- Task87 冻结了 58 个 runtime-qualified 角色任务（8 DEV / 40 TRAIN / 10 RESERVE）和 24 个 blind 候选（16 primary / 8 alternate）；当前记录的 82/82 个合格 SIF 路径都不存在。另有 3 个 qualification failure、1 个外部 verifier dependency 阻断记录。
- Task86 六组评估各留有 40 条 trajectory 和 40 个标量 reward 文件，但没有留存逐命令 stdout/stderr 文件。模型可见 observation、终态文件快照和 verifier 断言级 receipt 也不能从这些评估记录恢复。
- 服务器共享文件系统快照有约 730.2 GB 可用空间；这不是个人配额或独占资源保证。未来模型产物的最低规划量约 49.2 GB，checkpoint、临时导出和缓存峰值未知。

## 文件

- [TRAIN_DATA_PROVENANCE.md](TRAIN_DATA_PROVENANCE.md)：数据来源、冻结任务、身份去重和候选池状态。
- [OBSERVABILITY_GAP.md](OBSERVABILITY_GAP.md)：生产代码记录能力与历史评估实际留存的差别。
- [EXPERIMENT_READINESS.md](EXPERIMENT_READINESS.md)：准入判定、资源量级和仅供后续裁决的建议。
- [TASK86_FROZEN_20_TASK_IDENTITIES.csv](TASK86_FROZEN_20_TASK_IDENTITIES.csv)：20 个冻结任务的 source / SIF / verifier 哈希。
- [TASK87_CANDIDATE_POOL_INDEX.csv](TASK87_CANDIDATE_POOL_INDEX.csv)：Task87 冻结候选池 82 条角色与历史身份哈希；现场记录路径均缺 SIF。
- [EVIDENCE_INDEX.md](EVIDENCE_INDEX.md)：服务器路径、GitHub commit、源码位置与本报告计算口径。
- [SHA256SUMS.txt](SHA256SUMS.txt)：本交付文件哈希。

**准入边界：**Task86 TRAIN10 的历史认证轨迹可作为受限的 TRAIN-only 数据候选；但目前没有足够独立、可运行的新任务级盲测池，也没有能完整保存训练交互失败证据的已验收生产链路。因此，本结论不放行新的模型训练、采集或 DEV 评估。
