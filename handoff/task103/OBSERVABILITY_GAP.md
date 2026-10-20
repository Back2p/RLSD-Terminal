# Task103｜执行反馈可观测性静态审计

## 结论

**静态生产代码具有比历史评估归档更丰富的运行时数据，但历史 DEV40 实际没有保留这些字段。** 代码“能够捕获”不等于运行时确实写盘；历史模型轨迹只够做有限的行为描述，不能可靠定位大多数失败因果。

## 1. 静态代码路径

审查对象是 Task83/Task86 运行树中的冻结/overlay 源文件；hash 与精确路径见 `EVIDENCE_INDEX.md`。

| 字段 | 代码路径证据 | 结论 |
|---|---|---|
| 模型可见 observation | `TermiGenSkyRLEnv.step()` 将 observation 返回给 SkyRL generator；generator 把新 observation 追加到会话或 token history，见 `termigen_skyrl_env.py:229-268`、`skyrl_gym_generator.py:111-132,436-450` | 训练/生成链路中会传递；Task86 历史 trajectory 未保存该文本或 token IDs |
| 命令 stdout/stderr | `StepResult` 含 command/stdout/stderr/returncode/timeout/observation，`termigen_env.py:80-107`；capture helper 写 episode-local `command_stdio/command_*.stdout/.stderr`，`481-529` | 静态实现支持捕获；历史六组评估中现场文件数均为 0 |
| cwd / mount | `reset()` 组装 Apptainer instance 启动参数和 binds，`termigen_env.py:300-357` | 配置可静态检查；每条 rollout 的有效 cwd、挂载清单和实际文件系统状态未被已存 trajectory 绑定 |
| Parser 失败 | `step()` 接受 parser 输出并在 invalid 分支返回 `invalid_action=True` 和通用 observation，`termigen_skyrl_env.py:164-225`；有效命令在 `229-237` 记 journal | 现存 trajectory 有 invalid/parser 计数；reason/code path 细节未持久化。可对 raw action 离线重算，但那是重算，不是原始 parser receipt |
| 终态文件 | Verifier 在 episode 状态中运行并读取 reward，`termigen_env.py:624-695` | 未找到历史逐 episode 最终文件清单或状态快照；仅有任务源目录与 reward 标量 |
| Verifier 证据 | `VerifyResult` 内存对象有 stdout/stderr/returncode/reward/observation，`termigen_env.py:110-145`；落盘的是数值 `reward.txt`，`649-665` | 具备内存信息，但现有保留运行文件只有标量 reward，无逐断言结果或完整 receipt |

Generator 里的 observation token 会被设为 loss mask 0（`skyrl_gym_generator.py:436-450`）。这是训练序列构造信息，不能据此恢复每轮 observation 内容，也不能证明历史评估 artifacts 留存了对应内容。

## 2. 历史 Task86 六组评估实际留存

每个 `trajectories.jsonl` 有 41 行：1 个记录事件 + 40 条含 `task_id` 的轨迹。下表统计只读聚合；没有读取任何 assistant 原文。文件根目录和 summary/trajectory SHA 见 `EVIDENCE_INDEX.md`。

| 模型 | 轨迹记录 | terminal journal 文件 | stdout/stderr 文件 | 标量 reward.txt | trajectory turn 中有 returncode |
|---|---:|---:|---:|---:|---:|
| M0 | 40 | 40 | 0 | 40 | 211 |
| M2 | 40 | 40 | 0 | 40 | 170 |
| M3 | 40 | 40 | 0 | 40 | 154 |
| 原始 Qwen3-8B | 40 | 40 | 0 | 40 | 260 |
| DeepSeek Flash | 40 | 39 | 0 | 40 | 262 |
| DeepSeek V4 Pro | 40 | 36 | 0 | 40 | 168 |

Trajectory 顶层含 task / seed / slot、reward、parser/runtime/timeout 计数、termination cause、turn count；turn 级可见 invalid action、return code、timeout、时长、token 数等。trajectory 不含 turn observation。journal 可恢复其存在的动作文本/command 与 turn/task/slot 等身份，但 Flash 缺 1 个、V4 Pro 缺 4 个。Journal 无 stdout/stderr/observation/cwd/verifier receipt。

每组都有 40 个 `reward.txt`，但这是数值 reward，不是 verifier 标准输出、断言失败列表或完整 receipt。没有最终状态文件快照。静态源代码里存在这些运行时信息，不代表它们能从本次历史文件还原。

## 3. 能恢复 / 不能恢复

**可恢复（有限）**

- 六个模型的 40 槽最终 reward、seed/slot、任务 ID、turn 数、终止原因及记录到的 parser/runtime/timeout/returncode 元数据。
- 对应已存在 journal 的原始动作/命令文本；M0/M2/M3/Qwen 为 40/40，Flash 39/40，V4 Pro 36/40。报告不复制原始模型输出。
- 每个 SIF、任务 source 和 verifier 文件的冻结身份 SHA，以及源代码配置如何定义环境和 verifier。
- parser validity 可以基于保留的原始动作文本和冻结 parser 离线重算；结果须标注 `RECOMPUTED`，不能伪装成当时记录。

**不能从现存历史归档恢复（重要）**

- 模型每轮实际看到的 observation 原文/精确 token IDs 和 prompt 上下文。
- stdout/stderr 原始内容、命令执行时 cwd/mount 状态、所有命令完整 exit status（只保存有选择的 returncode 元数据）。
- parser 的逐项拒绝原因/解析分支 receipt。
- 任务执行后的文件清单/文件内容差异，以及 verifier 断言级 stdout/stderr、失败断言与逐轨迹 receipt。
- 对缺 journal 的 Flash/V4 Pro 槽位，不能靠 trajectory 的部分统计恢复命令序列。

## 4. 后续采集所需最小证据字段（建议，未实施）

每条轨迹都用不可变 `run_id/task_id/seed/slot/rollout_id/environment_sha/source_tree_sha/verifier_sha` 绑定；每 turn 记录：

1. prompt token IDs（至少 hash + 长度；敏感或大对象留在受控服务器证据目录）及模板版本；
2. sampled response token IDs、原始 assistant action、解析结果和结构化 parser failure code；
3. tool command、cwd、mount/config identity、timeout、exit code、stdout/stderr、模型收到的 observation 原文及 observation token IDs/hash；
4. turn 序号、生成请求 ID、策略权重版本、termination reason；
5. 执行前后被允许的终态文件清单（路径、类型、大小、SHA，不默认复制敏感文件内容）；
6. verifier 命令与版本、逐断言结果、stdout/stderr、numeric reward、receipt SHA；
7. 失败时先 fsync 最小失败 receipt，再触发 fail-closed；对原文设置留存与访问控制，不把内容上传 GitHub。

这只是采集合同建议，不代表本轮修改了代码或授权了新采集。后续可先做 model-free schema/serializer CPU 测试，再单独审批任何容器或模型调用。
