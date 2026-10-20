# Task106 交互证据

## 证据位置与隐私

原始 receipt 保留在受控服务器，不上传 GitHub：

`/mnt/data/ywj/task106_real_train_env_smoke_20261020/controls/pristine_negative/receipts/episode_b2801717e98a4f138cc14db361c29558.jsonl`

SHA256：`88defa085f9350656e2cc96d4abf88cdf45446163253fd533f00bc7eb0012b61`。完整 receipt 有 7 个事件，执行器结果记录 `hash_chain_valid=true`、`completion_event_valid=true`；事件顺序为：`episode_started → model_input → assistant_action → verifier_result → tool_feedback → generator_feedback → generator_result_completed`。

不在本报告中复制任务原文、shell 命令或 stdout/stderr 原文。

## 已完成：Pristine negative control

| 字段 | 证据 |
|---|---|
| 独立 trajectory ID | `b2801717e98a4f138cc14db361c29558`，不是 Task83 历史 UID |
| 模型请求 | 1 次 fake inference-client 请求；没有加载模型，真实模型推理请求为 0 |
| 返回动作 | `<action>done</action>`；未执行任何 shell command，`tool_command_count=0` |
| 返回码 / Verifier | Verifier returncode `0`，实际 reward `0.0`，符合 pristine negative 预期；returncode 0 本身不代表任务通过 |
| Verifier 输出 | stdout SHA256 `32503e9607a8a13f318950b4ffdbe1cfe1ccb1a46078679d9121f26ffa2621b8`；stderr SHA256 `035be8b9679feb06cbde00779bcf8cd0125df544a4aefe10118a5801504657d2` |
| SkyRL 生成结束 | `stop_reason=stop`；唯一的 `generator_result_completed` 位于最后一个事件 |
| Token 元数据 | response token count 4751，prompt token count 2766；使用受控 fake tokenizer，不能当作生产 tokenizer 证据 |
| 结果文件 | `CONTROL_RESULT.json` SHA256 `e8bd62102dcb350aa1cc9944554f4b9259f37e0831ad93e07ccee22d257888cc` |

由于 pristine 路径没有 command，所以不存在可报告的 command stdout/stderr/returncode，也没有“工具 observation 进入下一轮模型请求”的多轮验证。receipt 中出现的 verifier/generator feedback 事件不能替代下一次真实或模拟模型请求的逐字节对齐证据。

## 未完成：Certified reference positive control

执行器为该控制建立了隔离目录与私有依赖缓存副本，但没有 `CONTROL_RESULT.json`，没有 episode receipt，也没有可核验的 Verifier 结果。故不能声称认证参考操作在本次真实 SIF 中执行成功，也不能声称真实 stdout/stderr 与下一轮 observation 已通过一致性验收。

## 当前可作出的观测结论

- Task105 的 CPU fake-inference 测试覆盖了两类输入模式和模拟多轮反馈；它不是本次真实容器的多轮交互证据。
- Task106 真实容器证据只证明 pristine no-op 控制返回了预期的 reward 0，并且其 episode receipt 完整。
- 当前执行链未取得正向任务操作后的 command → stdout/stderr/returncode → TermiGen observation → 下一轮输入 → Verifier receipt 的真实端到端证据。
- 工作目录（cwd）字段仍为 `NOT_CAPTURED_BY_TASK105_WRAPPER`。
- 缺失字段不补造；隐藏 Verifier 断言不外推。
