# Task102｜机制假设与最小后续证据

下列是可被证伪的假设，不是当前根因结论。

| 假设 | 现有提示 | 状态 | 最小新增证据 |
|---|---|---|---|
| H1：遇到工具缺失后fallback不稳 | `952b8148`的M0/M3动作与结果不同 | PARTIAL | 保存命令stdout/stderr及模型下一轮实际看到的observation，检查报错后是否改用可用工具 |
| H2：路径/cwd假设导致写错位置 | `a539b78a` M3样例路径与API样例不同 | PARTIAL | 保存容器pwd、mount、任务cwd、写入路径和Verifier目标路径 |
| H3：操作行为与Verifier输出契约不一致 | `bee558b4`代表命令输出形状不同 | PARTIAL | 保存最终文件内容、stdout及Verifier失败断言 |
| H4：长生成截断阻止形成action | `a01cdd99`一个V4槽8次length终止及parser事件 | PARTIAL | 对齐原始输出、token cap、parser span，并核对全部槽 |
| H5：SFT/GRPO带来能力遗忘或过拟合 | M0/M2配对11槽仅M0成功、0槽仅M2；M0/M3有双向翻转 | 现象PARTIAL，原因UNKNOWN | 新任务级保留集、固定checkpoint和预注册的replay/数据混合对照 |
| H6：Hindsight/RLSD纠正credit分配不足 | 缺逐轮反馈和状态变化，不能判断知识缺口还是credit问题 | UNKNOWN | 先采集完整反馈，再预注册单方法对照，检查回合归因/Action-token权重机制是否实际变化 |

## 建议顺序

1. **先补观测，不加训练。** 新采集保存冻结任务与环境身份、精确prompt、每轮输出、parser接受/拒绝原因、命令、stdout/stderr、退出码、cwd/mount、下一轮observation、终态文件/状态、Verifier断言/receipt及终止原因。原始证据单独存放，报告仅引用hash和必要脱敏字段。
2. **建立新任务级留出集。** 当前40槽已多次观察。训练/教师数据必须来源于TRAIN-only任务；新DEV/blind按任务隔离。每题4槽不是4个独立任务。冻结模型、模板、采样、执行器、Verifier。
3. **先判断知识、执行、反馈还是credit。** 不知道命令/参数时做高质量多任务SFT并测保留；知道方向但不会按observation纠错时研究反馈/回合级Hindsight；回合策略正确但动作内部token责任不清楚时研究RLSD；达到终态却仍失败时先核验终止逻辑/Verifier对齐。
4. **再做机制消融。** Replay检验能力保持；Hindsight检验回合级信用；RLSD检验Action token差异。每种方法需独立对照和机制指标，不能仅用最终成功率声称机制成立。
5. 当前10任务、单固定池、每题4槽的结果应称为描述性；报告任务级配对差，不宣称外部泛化。

## 明确不支持的结论

- 不把V4/Flash在已观察DEV40上的成功轨迹用于训练后，继续把原DEV40当独立评估。
- 不按任务短ID构造路由器。
- 不把parser事件数、return code或对话长短单独视为根因。
- 不仅凭M2低分就增加SFT epoch，也不凭Task96单次结果断言Hindsight普遍无效。
- 不将API教师成功率当成本地模型蒸馏效果上限。
