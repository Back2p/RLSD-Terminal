# Task122 前瞻评估协议（未授权执行）

## 状态和适用范围

本文件是预注册草案，不是 evaluator 的启动合同。Task122 状态为 `INDEPENDENT_POOL_NOT_READY`；当前不得创建 claim、启动模型、容器、Verifier、GPU 或评分。候选任务对研究者已非盲，若要作真正 blind 泛化结论，应更换任务池并由独立 custodian 管理。

## 研究问题

在同一批此前未对这三个冻结模型运行过的 Terminal 任务上，描述比较 M0、M3 与 `M2_POSTHOC_CANDIDATE` 的成功率、任务覆盖、配对变化和执行可靠性。它是模型-held-out 的 transfer check，不是代表广泛外部任务分布的正式 benchmark。

## 固定对象

### 模型

| 条件 | 身份 | SHA256 | 来源约束 |
|---|---|---|---|
| M0 | Task83 merged-SFT 初始化，不是原始 Qwen3-8B | `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` | Task86 manifest / Task117 M0 receipt |
| M3 | Task86 的 M2→GRPO 5-update 导出 | `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` | Task86 M3 preflight SHA `65af6cd5b546c374f784e16ea611110cb5dd27d50900f8d5f2f73292ba8db3d7` |
| M2_POSTHOC_CANDIDATE | Task115 扩展 SFT Adapter 的 post-hoc CPU merge | `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` | Task117 receipt SHA `09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9` |

Task115 原执行仍为 `FAILED / ONE_SHOT_CONSUMED`。任何报告须保留 Task116 的 post-hoc 候选验收与 Task117 Merge 路径，不可改写为标准 SFT completion。

### 候选任务和槽位

- 只使用 manifest 中完整的 Task87 PRIMARY16 + ALTERNATE8；按 frozen ordered_index 顺序，不得看结果后替换。
- 每任务固定 4 槽：`(311,0)`, `(311,1)`, `(313,0)`, `(313,1)`。
- 每模型 24×4=96 槽，三模型共 288 个模型-槽运行。
- 使用同一批任务输入、环境版本、reset procedure、Verifier SHA、提示模板与生成参数。
- 在环境被恢复并重新资格核验前，不认定任何槽位或任务可运行。

### 生成参数与请求上限

若未来阶段另行批准且能证明对 Task86 evaluator 语义等价，采用 Task86 已冻结设置：H8、TP4、BF16、temperature=0、top_k=-1、top_p=1、min_p=0；stop strings `</command>`、`</action>` 并将 stop string 留在输出；每轮生成上限 4096 token、输入上限 36,608 token、环境输出截断 20,000 字符、`max_num_batched_tokens=4096`、`max_num_seqs=4`、GPU memory utilization 0.4、`trust_remote_code=false`。所有值均已逐项写入 prospective manifest。任务槽顺序和模型轮次应预先固定；建议以 task-slot 为区组轮换模型顺序，减少时间顺序影响，不根据中间 reward 改变顺序或配置。

每槽最多 8 次生成请求，预算上限为 768/模型、2304 总计。任何失败、超时或缺槽均按预注册缺失处理，不补跑、不重试；需在新的执行授权中明确失败处理和成本上限。

## 主要与次要指标

### 主要指标

1. **任务宏平均成功率**：先对每任务 4 槽算成功率，再对 24 个任务等权平均。任务是主要抽样单元，不能把 96 个 seed/slot 当成 96 个独立任务。
2. 对每个模型报告 24 个逐任务比例、96 槽总体比例，以及有效/缺失槽计数；报告缺失率，禁止将缺失或运行故障静默记为 reward=0。
3. 成对比较 M2_POSTHOC_CANDIDATE−M0、M2_POSTHOC_CANDIDATE−M3：逐 task-slot 四格转移、每任务差值，以及按 task 聚类的 95% bootstrap 区间（重采样单位为任务，固定随机种子与预注册次数）。它们是描述性估计，不以区间是否跨零代替研究设计充分性。

### 次要执行指标

按模型与任务报告 parser failure、runtime failure、timeout、平均 turns、请求数和 verifier reward。Parser failure 是过程诊断，不直接等于任务失败；最终成功只依冻结 Verifier 的结果定义。不得在评估完成后新增排除规则。

## 统计及揭盲规则

- 先锁定清单、模型树、Evaluator、采样、环境与 verifier 哈希，再分配并执行全部模型条件。
- 运行者不应查看参考解；由独立 custodian 持有未公开答案/任务到真实 ID 的映射，并仅在完整数据封存后计算 reward。现有 Task87 pool 已经暴露给研究团队，故这一理想盲法已无法对该池恢复。
- 只报告预注册的三组条件与指标；不按结果删任务、换 seed、加 slot 或重新调模型。
- 完整 96 槽结果仍只是这 24 个候选任务上的单批 transfer observation；不得把它写成模型普遍能力或已达统计显著。

## Task121 键验证器集成要求

Task121 的 `normalize_key()` 接受 list/tuple，并严格检查 task id、seed、slot；Task121 的其余 validator 固定要求 40 keys。未来 96-slot production builder 必须：

1. 使用 Task121 `normalize_key()` 的相同严格语义，将 list/tuple 规范化为 `(task_id, seed, slot)`。
2. 绑定 Task122 manifest 的实际 96-key 序列、顺序、唯一性与 SHA，不得沿用 40 槽常量。
3. 过滤最多一条且仅限轨迹前的 `file_created` 元数据；验证真实轨迹恰为 96、二值整型 reward、顺序/唯一性、原始文件 SHA 与 summary/events 一致。
4. 在服务器固定 Python 上对真实 builder→validator 生产接口跑 CPU 测试，并完成已有 runner 回归；当前 Task122 只是离线合同/helper 测试，不是 production runner 集成。

## 准入门槛

未来独立评估授权前至少需要：24 个任务各自全新且已冻结的可运行环境身份；已确认的输入状态/reset；每个环境使用同一 Verifier 并完成独立资格验证；源树、SIF、prompt、Verifier 和模型树哈希完整；无任务/数据/答案泄漏的 custodian 方案（若声称 blind）；Task121 key fix 已集成生产 runner；服务器固定 Python 回归、实时资源及 GPU 权限通过；全新 one-shot claim 和失败停止规则获批。

Task122 没有批准上述准入条件，也没有批准任何模型加载或正式评估。
