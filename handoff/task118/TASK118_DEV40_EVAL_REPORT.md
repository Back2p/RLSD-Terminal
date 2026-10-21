# Task118｜扩展 SFT 候选模型固定 DEV40 评估报告

状态：`PREPARING`。截至本版本，尚未创建 Task118 claim，尚未加载模型、启动推理或运行 Verifier。

本报告将在候选模型完成一次性评估后更新。若历史 M0 比较器等价性或生产前资源/身份门禁未通过，则保持未评估并记录 `COMPARATOR_NOT_EQUIVALENT` 或 `PRECLAIM_BLOCKED`，不消耗 claim。

冻结对象和历史比较器核验方法见 [TASK118_EVAL_IDENTITY.md](TASK118_EVAL_IDENTITY.md)。

## 待交付结果

| 模型 | DEV40 成功数 | 成功率 | 状态 |
|---|---:|---:|---|
| M0 | 20/40 | 50.0% | 历史已完成 |
| 旧 M2 | 9/40 | 22.5% | 历史已完成 |
| M3 | 24/40 | 60.0% | 历史已完成 |
| M2_POSTHOC_CANDIDATE | — | — | 等待门禁及唯一一次评估 |

评估完成后报告候选与 M0/M2/M3 的配对四格表、每任务成功数、生成请求、parser/runtime/timeout 统计及证据哈希。只依据真实评估产物描述代表性行为。
