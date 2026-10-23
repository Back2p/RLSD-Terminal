# Task152｜真实 Agent 执行链路接线报告

## 结论

**状态：`REAL_DOCKER_CHAIN_NOT_FULLY_VERIFIED`。** Task152 用合成推理输入驱动真实 Stage0A loop、action parser、TermiGen wrapper 和受限 Docker action/observation 路径；但真实冻结 Verifier adapter 在 pytest 启动前因容器内缺少 pytest distribution metadata 而返回 `INVALID_PREEXECUTION`。没有取得有效 reward，也没有生成有效的 Task152 完成回执。

最终执行代码提交为 `05887c21d198e3f48924f322904147b44f5249de`。最后一次 Docker 运行 `run-003` 实际使用的是前一提交 `c936c2411ff96d19480a69a33be1f20f6c170d89`。`05887c2` 修正了 Docker 环境变量接线并通过固定服务器回归，但**没有在 Docker 中再次运行**。因此不能把 `run-003` 当成最新版代码的 E2E 证明。

## 真实运行链路与证据边界

| 链路环节 | Task152 实际情况 | 证据边界 |
|---|---|---|
| 推理客户端 | 合成客户端产生固定 action 格式和结束响应 | 无 vLLM、无模型权重、无 tokenizer 加载 |
| Agent loop / action parser | 使用生产 Stage0A loop 与 parser | 真实生产代码，输入为合成响应 |
| 环境 wrapper | 使用生产 TermiGen SkyRL wrapper | 真实生产代码 |
| Docker action | `run-003` 在固定 Task132 镜像中执行了一个合成安全命令 | 真实 CPU 容器；无 Reference/solution 挂载、无网络、无 GPU |
| Observation | 从容器执行结果形成 observation 并送回 Agent loop | 真实容器 stdout/stderr 路径；不是任务能力结果 |
| Verifier adapter | 调用了冻结 Task132 adapter | adapter 在 pre-execution 检查处失败，pytest 未启动、测试数为 0、reward 为 null |
| Task150 capture | 生产 capture 代码路径被触达 | 因 Verifier 阻断，未形成完整有效 capture manifest/closeout |
| 最终 receipt | 未生成 | 不存在 `ENGINEERING_CANARY_COMPLETE` 回执 |

故障层是 Docker 容器的 Python 包发现环境，而不是 action parser 或任务 Verifier 的断言结果。固定 adapter 使用 `python -S` 并通过 `importlib.metadata` 检查依赖；Task152 首次实际运行未向容器传入冻结 Task132 环境要求的 `PYTHONPATH=/task132-deps` 等变量，导致 `PackageNotFoundError: No package metadata was found for pytest`。这属于 Verifier 启动失败，不能算 reward=0。

最终代码 `05887c2` 已将冻结 Task132 verifier 环境变量纳入 Docker 命令合同，并添加缺失/冲突环境变量拒绝测试。但受“不再追加 Docker Canary”的执行边界限制，修复只完成服务器 CPU 回归，尚未由真实容器验证。

## 工程运行与资源约束

- 固定镜像：`sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`（linux/amd64）；没有 build/pull。
- 运行边界：CPU-only、1 CPU、2 GiB、256 PIDs、`network=none`、无 privileged、无 Docker socket、无 GPU 请求；Pristine 工程容器未挂载 Reference。
- `run-001`：容器创建前被错误的依赖树摘要算法阻断；后续按 Task130 冻结算法修正，并用测试验证。
- `run-002`：容器启动后，Docker 返回的 `CAP_DAC_OVERRIDE` 与代码预期字符串不一致；容器已由本任务清理。后续改为规范化 capability 名称并保留原始值。
- `run-003`：通过 capability 检查并真实执行 action/observation；Verifier adapter 返回 `INVALID_PREEXECUTION`，pytest 未执行。未写 reward。
- 没有正式 Claim、Task151 preliminary slot、模型加载、GPU 使用或正式模型评估。

Docker 根盘在运行前的记录约为 51,011,010,560 bytes 可用；该值不是当前实时快照。GPU 资源状态也不是本次训练/评估授权，不能由空闲观测推导独占使用权。

## 回归

在固定服务器 Python 3.12.14、最终提交 `05887c2` 上：38 个 unittest 模块共 515 项，1 项既有 skip、0 failed；补充 pytest 3 passed。最终服务器回归日志 SHA256：`8605d0f75b8c2272e3aedd56f87567cd420ffb85628b3fb4b060a3f4cbebd942`。Task152 四个模块含 13 项 unittest；本地与 Task150 capture 合并的定向测试为 15 passed。

## 最终答复

1. 真实 Docker action/observation 已通过合成非模型输入执行；真实 Verifier 评分没有完成。
2. Stage0A、parser、TermiGen、Docker action/observation 和 verifier adapter 均调用了生产组件；推理端是合成的，Verifier 的 pytest 实际执行和 closeout 尚未发生。
3. 现有 Task152 V1 receipt schema 只能表达工程 Canary，且强制 `model_loaded=false`、`gpu_used=false`、`claim_created=false`。它能阻止本次合成记录冒充真实模型结果，但**尚不能承载未来真实模型执行 receipt**；该生产执行 schema 是剩余工程缺口。
4. 目前不具备直接启动 M0 GPU Canary 的条件：最终代码缺少真实 Docker 复验，GPU 独占授权未建立，真实模型/vLLM 加载也未验证。
5. preliminary 24 槽尚缺：修复后的真实容器 Verifier E2E、独立的 M0 GPU Canary 授权与实际加载/交互证据、资源与 GPU 独占确认，以及之后单独签发的 preliminary 执行许可。Task151 协议槽位本次执行数为 0。

