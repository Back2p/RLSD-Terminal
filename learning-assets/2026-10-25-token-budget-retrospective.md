# Token 预算与完整输出：v7 Critic 截断复盘

- 日期：2026-10-25（Asia/Shanghai）
- 项目：RLSD-Terminal / Task117-Rebuild-C v7
- 状态：根因已确认；v8 修复待服务器启动检查，GPU 行为尚未验证
- 故障层：生成预算与严格 JSON 输出合同

## 结论

v7 将 Critic 全局上限设为 256，但生产函数仍按 `min(global_limit, turn_count * 32)` 计算每条请求上限。单 Turn 请求实际只能生成 32 tokens；其中一条返回 `stop_reason=length`，JSON 被截断。16 条中 15 条解析有效、1 条无效，6.25% 超过冻结的 5% 门槛，训练在 Hindsight 质量门禁停止，未进入 Teacher/RLSD/optimizer。这里的关键不是再放大全局上限，而是删除机械的逐 Turn 缩限，同时保留严格解析和失败门槛。

## 证据与修复

- 原配置：全局 256；单 Turn 实际请求 32。
- 原始响应、stop reason、SHA 和解析错误已落盘；失败响应在 JSON 中途结束。
- 其余 15 条返回有效评分，共 105 条 Turn Credit 记录；这些记录没有进入 optimizer。
- v8 计划：每条 Critic 请求均使用配置上限 1024；JSON schema、temperature=0、解析器、5% fallback 门槛不变。
- Qwen3 配置上下文为 40,960 tokens。Critic `36,608 + 1,024 = 37,632`；Student/Teacher `36,608 + 4,096 = 40,704`。后一组合仅余 256 tokens，须保留上下文门禁并对超限输入 fail closed。
- v7 Critic 最低观测 KV Cache 为 3.10 GiB。按 Qwen3-8B、TP=2、最多 4 个并发序列估算，单 Turn 从 32 提至 1,024 的额外 KV 需求约 279 MiB；这是容量估算，不是 v8 GPU 实测。
- Student 每 Turn 4,096 tokens 保持不变；v7 本批未取得 Student 截断证据。Teacher 仍使用原始 Student Action IDs，turnwise pack 校验完整 target，不重分词。
- 当前代码树没有 Task117 v8 绑定的 DEV40 运行配置；通用 eval helper 的 256-token 值不能直接冒充冻结 DEV40 协议。未来配对评估需在运行前固定同一任务、停止条件和充足生成预算。

## 长期默认原则

1. 上限按完整输出合同预留，不用 `turn_count × 常数` 这类未经验证的启发式压缩结构化回复。
2. `max_tokens` 是上限而非生成目标；模型可正常提前结束。Prompt + 输出预算必须符合模型 context，KV Cache 还要按并发数留出资源余量，不设置无限值。
3. 对 Student Action、Critic、Teacher 和评估完整记录 `finish_reason/stop_reason`；`length` 截断的输出不得被当成完整 Action、有效评分或成功结果。
4. Teacher 使用原始采样 Action target；评估预算与协议应对比较模型保持一致。涉及可比性的变更必须先冻结，不在看到结果后调整。

## 可复述的工程总结

v7 的 256-token 全局上限被逐 Turn 的 32-token 启发式覆盖，导致 1-Turn Critic JSON 截断。修复是让每条请求使用完整配置上限，并在解析前保留原文和停止原因；严格 schema 与 5% 质量门槛不变。预算检查同时纳入上下文长度和并发 KV 估算，最终 GPU 是否可承载仍须由新运行实测。
