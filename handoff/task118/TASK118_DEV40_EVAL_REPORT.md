# Task118｜扩展 SFT 候选模型固定 DEV40 评估报告

状态：`FAILED / ONE_SHOT_CONSUMED`；模型能力结果为 `NOT EVALUATED`，不是 0/40。

先后有五次服务器侧 model-free preflight 在 claim 前拒绝，没有运行模型或消费评估机会：前两次分别暴露 Python 模块路径哈希处理错误和固定解释器 symlink 身份比较错误；第三次暴露 M3 `RUN_STARTED.json` 未记录 paired-harness SHA；第四次发现配对统计函数把右侧模型独有成功固定命名为 `m2_only`，误拒了正确的 M0/M3 四格表；第五次是修复后的模型名大小写与既有小写字段合同不一致。远端封存的逐槽 reward 复算为 M0 20/40、M3 24/40，配对为共同成功 16、M0-only 4、M3-only 8、共同失败 12，与 Task86 closeout 一致。前三项已修复并有回归覆盖；配对字段现按模型名产生且统一小写，并新增 M0/M3 专项测试。M3 的缺失 harness 字段仅在 `RUN_STARTED` 不含此字段时，由冻结 preflight 与已消费 claim 交叉验证；两份原件 SHA 分别为 `65af6cd5…ba8db3d7` 和 `451e2543…52eb7ab4`，其 harness/core/manifest、M3 模型身份及 claim→preflight 绑定与冻结值一致。若 `RUN_STARTED` 自带的 harness 值与冻结值冲突，仍然拒绝。旁证不改变原始记录缺字段这一事实。

revision-02 的固定服务器 preflight 随后通过（0 模型加载、0 generation request，40 槽；8 张冻结 GPU UUID、无 compute PID；可用 RAM 约 525 GB、磁盘约 713 GB）。正式 launch 首次又在 claim 前被拒绝：启动模式复用的 `_collect()` 仍强制要求 `CUDA_VISIBLE_DEVICES` 为空，与真实 GPU 推理模式冲突。旧 preflight 原件保留，未创建 claim。修复后，CPU-only preflight 继续要求 CUDA 不可见；launch 改为要求八张授权 GPU 全部可见，使用新的 `status/revision_02/` 状态路径，避免覆盖此前 preflight 证据。

### 最终 one-shot 执行结果

复核后的正式 launch 通过身份与实时资源门禁并创建唯一 Task118 claim，Claim SHA256 为 `f4b93df71e0b6780b75fe7de3c311b66d5bf921f3b392cf233e41a65d5290240`。vLLM 初始化随后失败：本次 `CUDA_VISIBLE_DEVICES` 传入了授权 GPU UUID 字符串；固定 vLLM 0.9.2 在 `device_id_to_physical_device_id()` 将该值转换为整数时抛出 `ValueError`。调用栈停在 `LLM(...) → LLMEngine.from_engine_args() → create_engine_config() → get_device_capability()`，未创建推理 worker、未加载模型权重、未发送生成请求、未运行 Verifier。

现场核验：`TASK118_FAILURE.json` 为 `FAILED / ONE_SHOT_CONSUMED`；无 `summary.json`，`assistant_outputs.jsonl` 仅有 26-byte 文件（未读取内容），没有模型生成的可计分输出或完整轨迹；能力结果保持 `NOT EVALUATED`。运行目录中的 `RUN_STARTED.json`、claim 和失败回执绑定一致；退出后 Task118 runner 已不存活，GPU compute-app 列表为空，授权卡显存占用为 0。Task118 的一次性 claim 已消费，本任务不重试、不改用数字设备索引重跑，也不将本次计作 0/40。

本轮新增旁证、模型名称配对与 CUDA 模式分离回归的 CPU 正向/负向测试覆盖，当前本机测试为 24 项通过；修复后的固定 Python preflight 仍待从最终绑定提交重新执行。只有最终 preflight 与实时资源门禁全部通过，才会创建独立 claim 并启动唯一一次 DEV40 评估。

本报告将在候选模型完成一次性评估后更新。若历史 M0 比较器等价性或生产前资源/身份门禁未通过，则保持未评估并记录 `COMPARATOR_NOT_EQUIVALENT` 或 `PRECLAIM_BLOCKED`，不消耗 claim。

冻结对象和历史比较器核验方法见 [TASK118_EVAL_IDENTITY.md](TASK118_EVAL_IDENTITY.md)。

## 待交付结果

| 模型 | DEV40 成功数 | 成功率 | 状态 |
|---|---:|---:|---|
| M0 | 20/40 | 50.0% | 历史已完成 |
| 旧 M2 | 9/40 | 22.5% | 历史已完成 |
| M3 | 24/40 | 60.0% | 历史已完成 |
| M2_POSTHOC_CANDIDATE | — | — | `NOT EVALUATED`；launch 初始化失败，claim 已消费 |

该候选没有 DEV40 分数，不能与 M0/M2/M3 作能力排名。任何后续尝试都必须由 Supervisor 新建独立任务和 claim；设备可见性应使用经 UUID→index 现场核验后的数字索引，不能在 Task118 内恢复或重试。
