Task43 已交付：**RCA_PARTIAL_UPSTREAM_UNKNOWN**。

独立commit `b4ae36e`，分支 `codex/task43-u4-reward-homogeneity-rca-20261027`，仅新增 `handoff/task43_20261027/`。

[根因裁决](https://github.com/Back2p/RLSD-Terminal/blob/b4ae36e/handoff/task43_20261027/ROOT_CAUSE_VERDICT.md)；[导师两页稿](https://github.com/Back2p/RLSD-Terminal/blob/b4ae36e/handoff/task43_20261027/THESIS_ROOT_CAUSE_2PAGES.md)。

本轮实际SSH只读历史TRAIN资产，取得相对Task40的新证据：
- U4四任务已由冻结schedule与runtime sample/episode交叉识别：4ad2b6d1、99eebca3、ed4f1aa3、cc48ff40。
- 16个历史reward.txt全部找回，逐文件数值均0，补上原U4只有聚合的缺口；前三批48条与provenance逐键一致。
- 前两任务在U3分别1/4、2/4，到U4都0/4；后两任务在本次运行首次出现。因此“只是全部换成新难题”不成立，但参数更新、随机和环境混杂仍不可分。
- U4有14/16份执行前命令journal。另两份缺日志仍有episode/reward，不自动归因parser。没有stdout/stderr、终态及Verifier receipt，仍不能独立排除判分/执行异常。
- 负Critic分数占比U1为79.21%、U4为80.20%，并非U4特有突变；评分不等于已验证错误动作。

结论：任务组成变化、重复题表现下降和逐条零奖励已确认；上游唯一主因及各因素份额UNKNOWN，局部信息是否可可靠学习也UNKNOWN。不以乘法公式替代RCA，不宣称能力崩溃或正常稀疏奖励已定因。

已交付16组时间线、64条Episode元数据、候选假设正反证/缺证排查树、采样机制、两页稿和证据索引。6项CPU测试及文档/哈希检查通过。冻结采集读取约2.94MB，另有小范围目录/源码/日志检查；未读SIF/权重、隐藏答案或测试源码，未启动模型/GPU/训练/环境/Verifier/新评估，未接触Task39。开题V1保持不动。
