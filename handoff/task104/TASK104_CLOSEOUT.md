# Task104 Closeout：最小交互证据记录器

## 结果

已交付隔离式 CPU-only recorder、TermiGen 环境包装器的 opt-in 接线、针对 SkyRL pinned generator 的最小运行时 patch、合成多轮测试、字段合同及测试证据。全部实现均在独立分支，未修改 `main` 或历史实验资产。

关键实现：

- `src/terminal_rlsd/interaction_recorder.py`：强制 episode 身份、append-only JSONL、canonical hash chain、逐事件 `fsync`、0600 权限、失败后 writer poison。
- `src/terminal_rlsd/termigen_skyrl_env.py`：仅在显式 `interaction_evidence` 配置开启时记录 parser/action/tool/observation/Verifier；默认关闭时既有行为不变。身份未绑定即在 `env.init()` 失败，确保缺失 generator hook 时不发首个模型请求。
- `patches/skyrl_fc591709_task104_interaction_recorder.patch`：针对 `SkyRL fc591709` 的 generator-side 接线。它在每次请求前保存实际 engine input，在取出 `new_obs` 后保存其原样值，并在正常退出后记录 episode end。
- `tests/test_interaction_recorder.py`：用真实项目 `TermiGenSkyRLEnv`、合成 adapter 和 fake inference client 走多轮调用；断言持久化 observation 与下一轮 fake model 请求 prompt 完全一致，并覆盖低层写入故障。

## 观察链路证明的边界

CPU 测试证明：针对 pinned generator 的 hook 顺序，fake inference client 实际收到的下一轮对话输入包含与 receipt 完全一致的 observation；token-id 模式的实际 request IDs 也在 patch 中于 generate 前记录。当前仓库没有 vendored 的 SkyRL generator，本次没有加载其生产 Python 包或真实模型。自动化测试使用合成 loop 对齐 pinned `agent_loop` 调用顺序；另以隔离 clone 对 pinned commit 应用 patch，执行 `git diff --check` 和 `py_compile`。故这不是服务器运行时已接线、真实 Qwen tokenizer/ID 对齐或生产 inference 已通过的证明。

## 明确 UNKNOWN / 限制

- 生产服务器是否将该 patch 装入当前运行时：`UNKNOWN`，未登录服务器，也未组装生产 runtime。
- 真实 Ray 子进程中 receipt 路径是否可写、并发目录是否唯一：`UNKNOWN`。
- 实际工具 stdout/stderr 是否被适配器上限截断：receipt 会标注可能 bounded，但未运行真实环境。
- `cwd`：当前 StepResult 无该字段，明确记作 `NOT_CAPTURED`。
- Verifier 隐藏断言：不会复制到 receipt，标为 `NOT_EXPOSED`。
- GPU、模型、容器、API、训练、真实 rollout 和 endpoint evaluation：均未运行。

## 交付边界

Task104 完成只代表 CPU-only 记录器及合成边界测试交付，不解除 Task103 的整体实验准入 `BLOCKED`，不构成真实 TRAIN 交互试点或 Task98 生产 runner 授权。
