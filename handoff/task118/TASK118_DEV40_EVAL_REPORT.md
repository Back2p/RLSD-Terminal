# Task118｜扩展 SFT 候选模型固定 DEV40 评估报告

状态：`PREPARING / PRECLAIM_ONLY`。截至本版本，尚未创建 Task118 claim，尚未加载模型、启动推理或运行 Verifier。

已进行五次服务器侧 model-free preflight 尝试，均在 claim 创建前拒绝，没有运行模型或消费评估机会：前两次分别暴露 Python 模块路径哈希处理错误和固定解释器 symlink 身份比较错误；第三次暴露 M3 `RUN_STARTED.json` 未记录 paired-harness SHA；第四次发现配对统计函数把右侧模型独有成功固定命名为 `m2_only`，误拒了正确的 M0/M3 四格表；第五次是修复后的模型名大小写与既有小写字段合同不一致。远端封存的逐槽 reward 复算为 M0 20/40、M3 24/40，配对为共同成功 16、M0-only 4、M3-only 8、共同失败 12，与 Task86 closeout 一致。前三项已修复并有回归覆盖；配对字段现按模型名产生且统一小写，并新增 M0/M3 专项测试。M3 的缺失 harness 字段仅在 `RUN_STARTED` 不含此字段时，由冻结 preflight 与已消费 claim 交叉验证；两份原件 SHA 分别为 `65af6cd5…ba8db3d7` 和 `451e2543…52eb7ab4`，其 harness/core/manifest、M3 模型身份及 claim→preflight 绑定与冻结值一致。若 `RUN_STARTED` 自带的 harness 值与冻结值冲突，仍然拒绝。旁证不改变原始记录缺字段这一事实。

在最新一次成功的 model-free preflight 后，正式 launch 入口又在 claim 前被拒绝：启动模式复用的 `_collect()` 仍强制要求 `CUDA_VISIBLE_DEVICES` 为空，与真实 GPU 推理模式冲突。原 revision-01 preflight 已完整保留且 claim/run root 仍不存在。修复后，CPU-only preflight 继续要求 CUDA 不可见；launch 明确要求八张授权 GPU 全部可见。新代码改用 `status/revision_02/` 保存新的 preflight/claim，保留 revision-01 证据不覆盖。

本轮新增旁证、模型名称配对与 CUDA 模式分离回归的 CPU 正向/负向测试覆盖，当前本机测试为 24 项通过；修复后的固定 Python preflight 仍待从最终绑定提交重新执行。只有最终 preflight 与实时资源门禁全部通过，才会创建独立 claim 并启动唯一一次 DEV40 评估。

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
