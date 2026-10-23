# Task153｜真实执行回执 schema 设计与 CPU 验证

## 新合同

新增 `TASK153_REAL_EXECUTION_RECEIPT_V1`，不修改 Task151 V1、Task152 V1 或 Task146 完整评估合同。

合同明确记录：

- run class：`ENGINEERING_CANARY` 或 `PRELIMINARY_PILOT`。
- evidence class：`SYNTHETIC_FIXTURE`、`EXPLORATORY_UNAUTHENTICATED`、`OBSERVED_AUTHENTICATED`。
- 授权来源、授权记录摘要、Claim 是否创建、Claim 身份及批准来源。
- 任务、源树、环境镜像、执行 commit、runtime 文件摘要。
- 模型条件、模型/Tokenizer SHA、是否加载、是否使用 GPU 和观察到的 GPU UUID。
- generation request/response 数、Stage0A/parser、Docker action/observation、冻结 Verifier 和 Task150 capture 来源。
- task/seed/slot、Task151 冻结协议、非计分失败状态及 reward 是否可写。

## 防伪和计分边界

- `SYNTHETIC_FIXTURE` 只接受工程 Canary，且必须 `model_loaded=false`、`gpu_used=false`、无 Claim、未消费 Task151 slot。
- `EXPLORATORY_UNAUTHENTICATED` 要求真实模型生成来源和真实模型已加载；此类记录不得进入认证结果口径。
- `OBSERVED_AUTHENTICATED` 当前一律拒绝：项目没有独立生产 signer/信任注册表。
- SHA256 envelope 仅检测内容变化，不证明签发者身份。
- `PARSER_FAILURE`、`RUNTIME_FAILURE`、`TIMEOUT`、`INVALID_ENVIRONMENT`、`NOT_RUN` 必须 reward=null 且不得写 reward=0。
- Preliminary receipt 必须绑定 Task151 schedule 中的确切单槽身份，并记录对应 Claim、模型身份与 GPU UUID；不允许变更 24 槽顺序。
- Task153 工程 Canary 不消费任何 preliminary slot，不会产生模型能力分数。

## CPU 测试

Task153 receipt 与容器预检测试在本机 Python 3.12.13 下 11/11 通过，Python 3.14.6 下 11/11 通过。覆盖合成记录、未来未认证真实模型记录、冻结 slot 匹配、篡改检测、authenticated 拒绝和非计分状态 reward 拒绝。

本 schema 尚无真实 signer，也尚未接入 GPU 推理 producer；CPU fixture 通过不代表真实执行已发生或来源已认证。
