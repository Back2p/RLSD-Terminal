# 任务身份与权威入口

Task 名称在不同阶段有重名。引用时使用“日期 + Issue + commit + 路径”，不能仅写 Task40 或 Task43。下表状态是本轮可核验的交付状态，报告中的历史时点不等于现在仍在运行。

| 任务身份 | 权威版本 / 入口 | 本轮核对状态及边界 |
|---|---|---|
| 早期 Formal v1 / Task11 | `964877503a84d8dcbe9a5136625a0d3f303abf00`；`docs/24_FORMAL_MULTI_SEED_POC_REPORT.md`；S25 | 有五 seed 结果；纯 Terminal-RLSD 未支持正收益，不是当前 DEV40 |
| Task13 科学决策 | `be1dd3ff1918cd958272d29a34abb96d0f0105e2`；`docs/29_SUPERVISOR_TASK13_REVIEW_AND_TURN_CREDIT_PILOT_DECISIONS.md`；S26 | 先验证 Turn，再决定组合；明确乘法方案不解决全同奖励组 |
| Task16 组合 pilot | `08019a648da22f7e6523633754e5309bca2410ee`；`docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md`；S23 | 六次训练、144 评估槽；`PROMOTE_HIERARCHICAL` 仅准入下一验证阶段。文件名带 Task15，正文实际为 Task16 |
| Task16 后续资产审计 | `31b46ef1a5d79f97167e5b327634adb7b2b0c979`；`docs/40_TASK16_EVIDENCE_AND_STORAGE_AUDIT.md`；S24 | 补充证据与资产状态，不替换 pilot 终点 |
| Task18 / 实现任务 Task99 | `0491576503d16cf1c929a5d9245fc7c4d0cf6ea5`；`handoff/weekly_20261020/`；S01–S03 | 10/20 结果汇总；完整到当时，不能包括后来 Step3 |
| Task19 / 实现任务 Task100 | `69248480c515e71373aebf2ede214ce194b76c18`；`handoff/weekly_20261020/WEEKLY_REPORT_3MIN.pptx` | 10/20 三页 PPT，附 QA；不是 10/26 十五页 |
| Issue #22 / Task102 | 初始 `c9c0c8bc9d67476996a6c8938261ea0c62c42663`；补充版本 `65b33de67336c3e21f1975cc3f12689558966fb8`；`handoff/task102/`；S04–S07 | 已有分数、40-slot 表及题面合同补充。引用后补表应使用补充版本；不能仍说全部题面缺失 |
| Task115 / 117 / 120 / 121 历史扩展 SFT 路线 | Task121 归档版本 `5911f1e9138f6201a7da23e814876c26cb9242a2`；`handoff/task121/`；S29–S31；L01/L02 | SFT 过程真实发生；原合同失败；Task120 one-shot 消费、最终校验失败；Task121 仅接受 posthoc 28/40 数据 |
| Task117 Rebuild v12 / Step3 R4 | 执行 `ca33cac2224bdec532294a05450dba55fa9727ae`；结果 `f694c604f30d70866f85400df57b33d5e3a2528e`；`docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md`；S08 | 三次训练更新；R4 DEV40 28/40。R1–R3 的 NOT_RUN 记录不改写 |
| Task35 / Issue #35 | `28a168928d43ac1016c4a8906942a50810c0ed04`；`handoff/task35_20261026/`；S09–S11 | 信号与来源审查已交付；U4“只有聚合”被 Task43 补证；全局 token_mean 解释由 L01 收窄 |
| Task36 / Issue #36 | `e2b62e0fdcd17e08cd74c589264f90cf2a87b035`；`handoff/task36_20261026/`；S12/S13 | 持久保存 R0；当前 tree 与历史 merge receipt 匹配，旧 v12 启动字节仍未补证 |
| Task37 原协议 | `ea3285dfcea94cacdeef1bfaa90e01510152ed8b`；`handoff/task37_20261026/`；S14 | `NOT_STARTED_PRECLAIM_BLOCKED`；未消费训练 Claim、没有 A/C 评估，不是 0/64 |
| Task38 恢复工作 | `7d4e1ff`（仅历史入口）；Task39 另立协议 | 原 SIF 恢复未形成 Task37 科学结果；不能以重建 SIF 替换旧身份后宣称原实验完成 |
| Task39 / Issue #39 | 当前代码交付 `6b82e6903902f600a903e7dd1c6215858cfb987a`；实际训练代码 `6941a1a4a1def9086b0f82c2a52829a7da2f993d`；`handoff/task39_20261026/`、`handoff/task39_20261027/`；S15/S16/S34 | A/C 各三更新、48 Episode、退出 0，有最终 HF；评估 `NOT_EVALUATED`；替代池构建 5/16。旧 CURRENT_STATUS 不能覆盖更新收据 |
| Task40 磁盘审计 / 10/26 | `86b5716`；`handoff/task40_20261026/`；分支 `codex/task40-safe-disk-reclaim-20261026` | 资产和磁盘审计，不是下行研究 Task40 |
| Task40 科学分析 / Issue #42 / 10/27 | `e0ad2a1`（完整 SHA 见 SOURCE_LEDGER）；`handoff/task40_20261027/`；S18/S19/S33 | 用户接受 `ACCEPTED_WITH_EVIDENCE_LIMITS`；支持机制局限，不证明新算法收益。用户称 11 项 CPU 测试，本轮未重跑 |
| Task41 / Issue #41 | `24e5edd212aef7147aecb1defdfc95624ea184cd`；`handoff/task41_20261026/`；S17；[结案评论](https://github.com/Back2p/RLSD-Terminal/issues/41#issuecomment-6420815745) | 精确删除 28 个 Task03 旧 FSDP 恢复文件，净释放 196,583,628,800 bytes；不恢复旧优化器续训；不构成本轮清理授权 |
| Task43 U4 根因 / Issue #43 | 分析 `b4ae36ed62f7cc44e759355f45d5a93a9dcec1ec`；文档 `90dddff0a0a93fd66952ee8e36c60da0e4a37e9c`；`handoff/task43_20261027/`；S20–S22 | `RCA_PARTIAL_UPSTREAM_UNKNOWN`；已回帖[6436695018](https://github.com/Back2p/RLSD-Terminal/issues/43#issuecomment-6436695018)，原基线“未正式回帖”过时。不是旧同名 GRPO harness Task43 |
| Task44 历史综合 / Issue #45 | [Issue #45](https://github.com/Back2p/RLSD-Terminal/issues/45)；原始指令见 evidence/ISSUE45.json | 已提出、等待 Issue46 对齐；[6436715693](https://github.com/Back2p/RLSD-Terminal/issues/45#issuecomment-6436715693) 要求先对齐。本轮不完成它的实质综合；不是旧同名代码合同任务 |
| 阿里实验项目独立对齐 / Issue #44 | `b01b1c59779def51948d83a40219770b9e96c768`；分支 `supervisor/alibaba-experiment-handoff-alignment-20261027`；[范围澄清评论](https://github.com/Back2p/RLSD-Terminal/issues/46#issuecomment-6437056453) | 独立工作流，目标继续与改进原实验；本轮只登记边界，没有接管或替它完成对齐。Issue44不等于Task44 |
| Issue #46 事实对齐 | 输入 `156f608b75fa4af92f697b81dc65cff0c691306e`；本目录 | Codex 逐项回复完成后仍待 ChatGPT 交叉审查，不自动恢复 Task44 |

## 当前权威记录怎么选

远端 `main` 本轮核验为 `c4071aa808081a857a6b645006bb60e68add0d0e`，见 `evidence/GIT_REFERENCE_SNAPSHOT.json`。它是默认分支，不是全部科学事实的单一最新版本。旧 `CURRENT_TASK.md`、本地 main HEAD、任务号大小均不能代替 run identity。每项科学结论使用该次运行的冻结合同、原始收据、结果报告与后续裁决；版本变化只补充更正，不改写历史失败。

Task39 较新的评论入口：[替代 16 项保留，不重选池](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6431151415)、[冻结软件源故障与续建边界](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6431705375)、[账户切换交接要求](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6435124386)。最后一项是要求，不是已经完成的交接回执。
