# Task104 交互证据字段合同

版本：`terminal-interaction-receipt/v1`

## 目的与边界

每个 rollout 写入独立、只追加的 JSONL receipt。Task104 当前只用合成反馈验证记录器；不启动生产模型、Apptainer、API、训练、评估或生产 claim。Receipt 是可追溯的执行记录，不等同于真实 Verifier 隐藏断言，也不代表任务成功。

SkyRL 绑定到 `NovaSky-AI/SkyRL` commit `fc591709e31e215c0147db748cb03208bb1c9e8b`。`patches/skyrl_fc591709_task104_interaction_recorder.patch` 在 pinned `SkyRLGymGenerator.agent_loop()` 的三个边界接线：

1. `env.init()` 前绑定生成器创建的 `trajectory_id`；证据模式未绑定时，环境在第一次模型请求前 fail-closed。
2. 每次 `inference_engine_client.generate(engine_input)` 前记录同一请求的 prompt 或 token IDs、trajectory IDs、sampling 参数。写入失败会阻止该次请求。
3. `env.step(output)` 后将原样 `new_obs` 交给记录器，再由同一生成器逻辑追加到对话或编码到后续输入。下一次模型请求也会在发出前记录；测试逐字段比较持久化 observation 与 fake inference client 实际收到的下一轮输入。

这份补丁是运行时装配材料；没有覆盖或修改 SkyRL 上游源码，也没有证明服务器已经应用它。当前主仓没有 vendored 的 SkyRL generator 文件。

## 身份合同

每行都重复完整 episode 身份，避免单独抽取事件后失去归属：

| 字段 | 必需内容 |
| --- | --- |
| `run_id` | 独立运行标识 |
| `task_id` | 冻结任务 ID；必须与环境配置一致 |
| `seed` | 整数或文本 seed，不能省略 |
| `slot_id` | 整数或文本 rollout slot，不能省略 |
| `trajectory_id` | SkyRL generator 为本次轨迹创建的 ID |
| `environment` | `env_class`、SIF SHA256、Verifier SHA256；若 Verifier SHA 不可得，必须写 `NOT_CAPTURED` / `UNKNOWN` 状态对象 |
| `code` | source commit、source SHA256、parser source、parser SHA256 |

哈希必须是 64 位十六进制 SHA256。记录器校验格式并绑定调用方提供的身份，不自行扫描服务器文件来证明这些哈希对应实际部署内容；部署身份仍须由独立运行前门禁核验。

## 事件与字段

每条 JSONL 事件含：`schema_version`、单调递增 `event_index`、`event_type`、UTC `recorded_at`、完整 `identity`、`previous_event_sha256`、`payload`、`event_sha256`。事件摘要按 canonical UTF-8 JSON（键排序、紧凑分隔符、拒绝 NaN/Inf）计算，并链到上一事件。

| 事件 | 关键字段 |
| --- | --- |
| `episode_started` | 完整 identity |
| `model_input` | `turn_index`、`input_kind`（`conversation` / `token_ids`）、原样请求输入、请求输入 SHA256 |
| `assistant_action` | 原始 assistant 输出、parser source、解析出的 action type/command |
| `tool_feedback` | tool status、action command、stdout/stderr、returncode、timeout、cwd、精确 `next_observation` 和 observation SHA256 |
| `generator_feedback` | SkyRL 从 `env_step_output["observations"]` 取得并准备追加/编码的原样 observation 及 SHA256 |
| `verifier_result` | 运行时 Verifier API 实际返回的字段及 `evidence_origin` |
| `episode_ended` | generator stop reason、reward（若可得） |

缺失状态统一显式使用 `{ "status": "NOT_CAPTURED" | "NOT_APPLICABLE" | "NOT_EXPOSED" | "UNKNOWN", "value": null }`。成功拿到的内容使用 `AVAILABLE` 状态。parser 结果可用时即使 action 无效也记为 `AVAILABLE`，不能把 parser rejection 伪装成“缺失”。

`stdout` / `stderr` 来源是 TermiGen 环境包装器传回的 `StepResult`，当前适配器可能按输出上限截断，因此记录详情标明“may be bounded”；它们表示当时可读取/供环境包装器使用的内容，不声称是无限长度原始进程流。当前 `cwd` 未由 StepResult 提供，记录为 `NOT_CAPTURED`。失败或未执行的 tool 字段标记 `NOT_APPLICABLE` / `NOT_CAPTURED`。

Verifier receipt 只记录运行时返回的 reward、输出、退出码、observation 等字段。`hidden_assertions` 固定为 `NOT_EXPOSED`；CPU fixture 中的 verifier 必须标成 `evidence_origin="synthetic_fixture"`，不能称为真实隐藏测试或真实 verifier 通过。

## 持久化与 fail-closed

- 新 receipt 使用 `O_CREAT|O_EXCL`，不覆盖既有文件；文件权限为 `0600`。
- 每个 JSONL 事件写完后执行 `fsync`；首次创建还同步父目录。
- 任一写入或同步失败会 poison writer 并抛出异常。环境包装器关闭其当前拥有的活动实例后继续向上抛错。
- generator 在调用模型前记录输入、在下一次模型请求前记录反馈；失败异常不被吞掉。行动意图在工具执行前落盘，行动记录失败时不创建/运行工具 adapter。
- 工具已执行而后续 receipt 写入失败时，运行会中止，不发下一次模型请求；仅有部分事件的 JSONL 是不完整证据，不能判为成功 episode。
- 不支持恢复、追加到旧 episode、自动重试或把残缺 receipt 改标为成功。
