# Task159-P2R｜多轮 Action Token 对齐修复

## 结论

**`TASK159_P2R_CPU_ALIGNMENT_PREFLIGHT_PASS`；真实 GPU Smoke 仍为 `NO_GO`。**

Task86 多轮训练现在以每轮采样时的精确 Prompt Token IDs 和 vLLM 原始 Completion Token IDs 作为训练身份，不再把 TermiGen 解析后的裸命令重新分词后冒充采样 Action。固定服务器 Python 3.12.14 回归 **72/72 通过**；固定 tokenizer、生产 TermiGen parser、固定 SkyRL History 更新、GRPO advantage carrier 和生产 `PolicyLoss` 的两轮 CPU 预检通过。

这证明了表示与位置合同的工程可行性；预检动作是合成 tokenizer fixture，不是真实模型生成或 Task86 环境交互，不能当作训练结果。

## 执行身份与验证

- P2R 执行代码提交：`5e7073586e7f7848800896ef52f3f94495c9b81c`
- 分支：`codex/task159-p2r-turn-alignment`
- 固定服务器：`lh4090-node031`，Python `3.12.14`
- 服务器回归：`72 passed in 16.07s`
- 两轮预检：`PASS`，分类 `SYNTHETIC_TOKENIZER_PARSER_AND_PRODUCTION_POLICYLOSS_ONLY`
- 预检结果 SHA256：`04efddf5db614a2078fcebebf595f4baac69d936df7cbf5dbbad5fc84cde48f3`
- 回归日志 SHA256：`bc95645afea3e1a4a755eeb8ae8adff41cb17eed25d3427e2235fdec1fb5b550`
- 无 GPU 初始化、模型权重加载、Ray/vLLM 启动、Task86 环境/Verifier 执行或 optimizer step。
- 真实 vLLM completion/capture、Task86 SIF rollout、Hindsight Critic、Teacher model forward、GPU backward 与 optimizer update：全部 `NOT_RUN`。

机器结果见 [`TASK159_P2R_TWO_TURN_PREFLIGHT_RESULT.json`](../evidence/task159_p2r_5e70735/TASK159_P2R_TWO_TURN_PREFLIGHT_RESULT.json)，回归输出见 [`server-regression.log`](../evidence/task159_p2r_5e70735/server-regression.log)。

## 根因与修复

**故障层：训练轨迹表示 / 采样身份绑定。** TermiGen 收到模型生成的带标签 Action（例如 `<command>ls -la</command>`），解析后执行裸命令 `ls -la`，并把规范化命令及 observation 写入下一轮 History。若训练阶段从最终 History 重建整段 response，再重新分词，就可能把“模型真正采样的 Action”和“环境规范化后写回的文本”混为一谈；多轮时第二轮的前缀也必须对应它当时实际收到的规范化 History。

P2R 的训练记录按 Turn 保留：

1. 实际提交给推理引擎的 Prompt Token IDs 与哈希；
2. 推理引擎返回的原始 Completion Token IDs 与哈希、stop reason 和终止 token 规则；
3. 从原始 Completion 解码并送入生产 Parser 的文本；
4. Parser 解析出的环境 Action、Observation 和奖励；
5. Episode / Turn 身份及 Actor target/log-prob 位置。

Parser 的裸命令只用于环境执行和下一轮 History，不替换原始采样目标。生产训练拒绝 `SYNTHETIC_TOKENIZER_FIXTURE` 来源；训练端只接受 `task159_vllm_capture.response_token_ids`，并交叉核对 request Prompt、raw Completion、解码 Parser 输入及哈希绑定。

## 位置与信用分配合同

- GRPO 仍以一个 Episode 一行计算 reward/group advantage；Turn 不会被拆成独立 Episode 重算组内优势。
- Episode 使用一枚活动的 reward carrier 进入 SkyRL 的 response-mask / GRPO 路径；carrier 的 Actor loss mask 为零。服务器真实 SkyRL preprocessing 验证了 response mask 由 response IDs 派生、与 loss mask 分离。该 carrier 只传 Episode 级 GRPO 信号，不是 Action 训练目标。
- Actor、old-policy、可选 reference 和 Teacher 对每个 Turn 单独使用该 Turn 的 Prompt，并对相同的原始采样 Action IDs 评分。
- Hindsight Turn Advantage 只广播到该 Turn 的采样 Action token；代码中的 RLSD Teacher 路径使用 TRAIN-only guideline 扩展自己的 Prompt，但 target IDs 必须与 Student 完全相同，并以 `no_grad` 评分。此次预检只验证 target 身份及合成分数上的 RLSD 运算；没有加载 Teacher/Student 权重、调用 Critic 或执行真实 Teacher forward。
- Observation、System/User 及模板上下文可作为模型输入上下文，但不会成为该 Turn 的 Action target；实际 PolicyLoss 的 action mask 只标记 sampled Action span。CPU 反向测试确认 mask=0 的合成 log-prob 位置梯度为零，mask=1 的 Action 位置有非零梯度；该测试中的 masked 位置是补齐位置，不应解释为“上下文输入 token 的 embedding 梯度为零”。
- 保持冻结 `token_mean` PolicyLoss reduction；Episode group/rollout 数没有被按 Turn 扩增。它是全 batch 的 Action-token mean，不宣称不同长度 Episode 获得等权权重。
- 报告和 position receipt 记录每个 Turn 的 Prompt/target 哈希、Episode/Turn 坐标、Action target span 与其前一位置的 log-prob span；额外模板 token 不得进入 Action mask。

两轮结果中，第一轮 Prompt/Action 分别为 297/9 tokens，第二轮为 314/7 tokens。两轮使用不同 Prompt SHA；第二轮 Prompt 来自生产 History updater 写入规范化命令与 observation 后的真实模板化结果。Action target span 与 causal log-prob span逐位置绑定。

四个负控均按预期拒绝：把裸命令 token 替代原始 Action、第二轮 Prompt 身份错误、Teacher/Student target 不一致、模板 token 被错误纳入 Action mask。

## 配置迁移与准入边界

Task159-P1 的 A/B/C resolved-config 保持不变，原 SHA 仍为：

| 组 | 方法 | P1 配置 SHA256 |
|---|---|---|
| A | baseline / GRPO | `92da858875862313d87bac5b608848f65cb9a77863a5a872c735af365446a7a2` |
| B | hindsight | `1b52e873a4de04a18205618cb6b5d7ca4c9ea82281a0617b7a56c6c8fd5a57a0` |
| C | hierarchical | `4e27ffc69f0751a9b8dbd7595b7b59ad6371ac42fdc94a950234eafcf0c7557a` |

P2R 只定义了共用配置 overlay 合同：新增 `task86.turn_representation_schema=task86_sampled_turn_v1`，并将 `task86.execution_commit` 绑定到 P2R 执行代码提交。A/B/C 使用同一表示、Episode 分组和 Actor 位置映射，仅方法条件不同。**三份 P2R resolved-config 尚未物化或通过 SkyRL `validate_cfg()`；overlay 文件是合同，不是可执行训练配置。**

尚无 P2R 专用的单次更新 smoke runner / consumption auditor。旧 `scripts/task159_p2_smoke_runtime.py` 与旧打包/Mask schema 绑定，不能直接复用。因此目前没有可安全执行的 P2R GPU smoke 命令，`GPU_SMOKE_GO_NO_GO=NO_GO`。后续至少需物化并验证新配置、实现 P2R schema 的精确一次更新 runner/回执、完成新身份的无消耗门禁，并另行获得 GPU 运行授权。

Task159-P2 原状态 `PRECLAIM_BLOCKED` 保持不变；P2R 未创建 Claim、`RUN_STARTED` 或消费标记，也未启动训练。
