# Task103｜实验准入与资源评估

## 总裁定：`BLOCKED`

目前可以确认一批身份清晰、TRAIN-only 的历史轨迹候选；但新任务级盲测环境不可运行，观测归档不能解释失败机制，完整 Task98 生产 SFT→merge→GRPO→DEV runner 仍未交付。故不建议现在启动新的科学训练、反馈采集或独立评估。

## 门禁矩阵

| 门禁 | 证据 | 状态 |
|---|---|---|
| Task86 TRAIN/DEV task ID 分离 | 冻结 split manifest，10/10 与 10/10 不交叠 | PASS（限当前 pool） |
| source / verifier 文件身份分离 | 20 个 source-tree SHA、20 个 `test_final_state.py` SHA；TRAIN/DEV 无交集 | PASS（限文件身份；更广语义来源未知） |
| TRAIN 环境镜像身份 | TRAIN10 SIF 现场 hash 与冻结 manifest 一致 | PASS |
| 可用训练轨迹 | Task97 48 条认证成功轨迹、265 action examples、10 tasks | PASS（仅数据预检；没有实际训练） |
| 新的独立盲测任务池 | Task87 固定 16 primary / 8 alternate，历史有身份；82 个合格 SIF 当前全缺失 | **BLOCKED** |
| 反馈与失败证据闭环 | 代码可在运行时捕获部分字段；六组 DEV40 实际 stdout/stderr 为 0，observations/断言级 receipt 不可恢复 | **BLOCKED** |
| 完整生产执行器 | Task98 runner-only / Task98-R handoff（commit `54c6825`、`732fec0`）记录为控制面/组件级；SFT、merge、GRPO、评估的受控端到端 runner 未交付 | **BLOCKED（按最近提交的审查状态；本轮未重新审计其代码）** |
| GPU/共享资源权属 | 本次未查询 GPU 状态或资源独占授权；共享 `/mnt/data` 无配额保证 | UNKNOWN；不是本轮准入依据 |

Task86 DEV40 不能充当新 blind 集，因为它已被多模型、多轮分析反复观察。Task87 82 个 current-missing SIF 中只有身份记录，没有可直接执行的环境。不能以历史 SIF SHA 冒充当前镜像文件。

## 资源量级

2026-10-20 12:01 UTC 服务器只读快照：`/mnt/data` 总量 3,927,413,760,000 B，已用 2,997,667,315,712 B，可用 730,168,250,368 B（81% 已用）。主机内存可用约 526,203,564,032 B；这是整机共享快照，不是本项目保留量。未读取或改变 GPU/其他用户容器状态。

已存在文件树的大小：

| 项目 | 字节 | 约 GB（十进制） |
|---|---:|---:|
| 原 Qwen3-8B 模型目录 | 16,397,486,451 | 16.40 |
| M0 merged 模型目录 | 16,397,437,008 | 16.40 |
| M3 final policy export | 32,778,908,270 | 32.78 |
| Task97 已筛数据目录 | 5,032,718 | 0.005 |

若未来产出一个新的合并 SFT 模型和一个新的 GRPO final export，仅最终模型树的规划量级约 `16.4 + 32.8 = 49.2 GB`（若 M0 复用不再计入新增）。optimizer/checkpoint、临时导出、缓存、日志、评估轨迹和失败保留空间没有从真实完整 runner 得到上界。因此 **49.2 GB 是模型产物下限估计，不是峰值**；128 GiB 可作为后续预算审查的初步缓冲建议，但不是已验证安全线。当前 730 GB 可用量不等于个人配额，也不构成未来运行时的资源许可。不开启清理；Task101 继续封存。

## 准入后的最小顺序（仅供 Supervisor 决策）

1. 在任何训练前，以独立授权恢复/重建新任务池的 SIF，逐一生成新环境 hash，并对 verifier 做 pristine/reference/final 状态验证；失败任务不纳入训练。
2. 在不调用模型的 CPU 路径中完成统一 episode receipt schema/serializer 测试；真实 observation/stdout/stderr/exit code/cwd/final state/verifier receipt 必须能写入独立受控目录，失败证据先持久化。
3. 先冻结 TRAIN 与 task-family-disjoint blind 的身份、数据来源和排除规则。DEV40 仅作已观察开发集，不再用于独立泛化声明。
4. 只有生产 runner、资源上界、模型身份链、数据隔离及执行权都通过独立审查后，才考虑单独的一次性 TRAIN-only 采集/训练授权。失败后按既定 no-retry 规则封存。
5. 看到证据后再判断主瓶颈是领域知识/数据保持、反馈纠错、动作内部 credit，还是任务/Verifier 对齐；在机制未定位前不预设 SFT、Replay、Hindsight 或 RLSD 为答案。

本文件不创建 claim、不预注册新实验，也不构成训练、容器运行、API 或评估授权。
