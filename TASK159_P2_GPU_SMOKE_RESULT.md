# Task159-P2 GPU Smoke 结果

**状态：`PRECLAIM_BLOCKED`。** 正式 Claim、`RUN_STARTED` 和 one-shot 消费标记均未创建；模型未加载，GPU 训练未启动。本次 GPU Smoke 未执行，也未消耗。

## 执行身份与回归

- 服务器：`lh4090-node031`；Python：3.12.14。
- 执行代码：`ee064531d520011d8be52be9be48c1e9cd0416d5`。
- 独立配置 SHA256：`d46ab5a086880e02ded7aa3b30f69898a2914e4ac809f69a8c8c2ff66f23d71c`。
- Task117 M2 模型树身份在 CPU-only 预检中匹配冻结 SHA；预检未加载权重。
- 固定服务器相关回归：81 passed。
- 预检退出码：1；在 Action Token mask 合同处 fail-closed。

## 阻断原因

真实生产路径中，vLLM 返回的原始采样 token IDs 对应完整 assistant 输出，例如带 `<command>` / `</command>` 包装的响应。TermiGen 执行解析后返回裸命令作为 `postprocessed_action`；生产生成器随后用该裸命令更新多轮 chat history。训练序列中的 assistant token span 因而不是原始采样 token 序列。生产 mask 校验器在首个合成 turn 上检测到不一致并拒绝。

冻结 Qwen3 模板另会在 assistant span 末尾加入结构 token `<|im_end|>`；新代码已将它与实际采样 token 分开处理，但这不能消除 parser 去除命令包装造成的主体 token 不匹配。不能把重新 tokenize 的裸命令冒充 vLLM 采样 IDs，也不能把该不匹配放宽为通过。

这意味着当前实现无法证明 Actor Loss 的 action mask 与实际采样 token 一一对应；若继续训练，可能把不匹配的 token 或上下文送入 PolicyLoss。因此在执行边界前停止，没有创建 Smoke Claim。

## 资源与副作用核验

- 8 张 RTX 4090 均未显示 compute application；显存占用为 0 MiB，空闲显存约 22.5–24.1 GiB；GPU 利用率 0–1%。用户已明确授权整机独占，但因工程门禁失败未使用 GPU。
- 根分区可用空间：`50,990,202,880` bytes。
- Task159 `canary-001` 运行根与短 IPC 根均不存在；Claim、one-shot marker、`RUN_STARTED` 均不存在。
- 未启动 Ray、vLLM、Apptainer 训练容器或冻结 Verifier；未执行 Docker、Reference、DEV40 或训练。
- 收尾只读检查发现既有用户级 vLLM/Apptainer 进程，但没有 GPU compute context；未触碰或清理这些进程。

## 证据索引

- CPU 回归日志 SHA256：`e011b2798acae2e00bf6487a71c13583a3becf27404efd4608597a1913939e69`。
- 生产 preflight 日志 SHA256：`4978586ba30636aa65c185f1c2fa1e66ddb007d595092530b393766ef4a88572`。
- resolved config SHA256：`d46ab5a086880e02ded7aa3b30f69898a2914e4ac809f69a8c8c2ff66f23d71c`。
- preflight manifest SHA256：`959f578ff3e8bf88b47456b513ac65ba60a0bbd47d1d6c9b8c291f987c72bd38`。
- 以上原始日志及配置保存在授权服务器的私有 Task159 目录；报告未包含任务答案或 guideline 内容。

## 准入建议

先修正多轮轨迹与实际生成 token 的表示合同，再进行新的无消耗工程门禁。可选方向是保留实际 rollout 的下一轮 prompt，同时按 turn 保存其精确 prompt、原始生成 token IDs、action mask 与 log-prob 上下文；或者明确改变对话历史协议并重新冻结实验输入。必须证明 PolicyLoss 使用的序列与模型真实采样上下文一致后，才能重新审议 GPU Smoke。当前代码不应继续进入正式启动入口。
