# Task145｜Future Evaluation Runner Readiness

当前合同执行代码提交：`56a75c04ff4e4b931b8d063eb4f405f32be328ba`；runtime SHA256：`54056c5bf098da7cdb9cf8e8ad68b07ea340d357ca66d4336727c99456823f5f`。

## 状态

`CONTRACT_CPU_LOCAL_PASS / PRODUCTION_EVALUATOR_NOT_READY`。

Task145 建立了未来生产 builder→validator 的版本化入口，但没有可接入的 Task122 GPU evaluator。当前仓库中的 Task118–120 是历史 DEV40/40-key evaluator 路径；Task121 和 Task122 是后验/离线合同 helper。Task122 自身也明确处于 `INDEPENDENT_POOL_NOT_READY`，并且没有评估授权或 Claim。

## 已完成

- Task121 严格 `normalize_key()` 已按冻结源码 SHA 复用。
- 冻结 Task122 manifest 的 96 个真实 key、顺序、唯一性和 24×4 网格通过核验；与 Task122 builder 的实际输出一致。
- 三模型身份、来源边界、生成参数和请求预算只读核验；没有访问权重目录或加载模型。
- 新 builder→validator 合成流水线通过 13 项 Task145 CPU 回归；Task121/122 原回归合计另有 26 项通过。
- 错误 task/seed/slot、重复/缺失/错序 key、非法阶段、状态/reward 冲突、来源哈希篡改均 fail-closed。
- `PARSER_FAILURE`、`RUNTIME_FAILURE`、`TIMEOUT`、`INVALID_ENVIRONMENT`、`NOT_RUN` 显式保留且不赋 reward；缺失槽直接拒绝。部分状态不能生成任务宏平均。
- Task145 当前只接受 `SYNTHETIC` evidence；未认证的 `OBSERVED` 标签被拒绝，避免合同被误作真实回执采集器。

## 尚未验证 / 尚未实现

| 项目 | 状态 | 说明 |
|---|---|---|
| 固定服务器 Python 3.12.14 | `NOT_VERIFIED` | 本机 Python 3.12.13 与 3.14.6 均通过；没有访问目标服务器固定环境 |
| Task122 生产 GPU runner 集成 | `NOT_IMPLEMENTED / NOT_VERIFIED` | 仓库没有 96-key GPU evaluator；Task145 是 future contract |
| 实际模型树身份 | `NOT_VERIFIED` | 仅检查 manifest 中的预期 SHA，未重算 live tree |
| 模型加载、tokenizer/chat template、vLLM | `NOT_VERIFIED` | 未加载模型或初始化推理运行时 |
| 每槽 Verifier/environment receipt 的真实来源链 | `NOT_VERIFIED` | 当前代码验证结果结构和身份，不替代真实 verifier evidence acquisition |
| 24 个候选环境 | `NOT_READY` | Task122 冻结池尚不具备完整可执行环境资格 |
| 任务聚类 bootstrap CI | `NOT_VERIFIED` | Task122 protocol 要求；正式启动前还需固定 seed 和重复次数并实现/验证 |
| 正式评估 Claim/运行 | `NOT_AUTHORIZED` | 未创建 Claim；本次未运行任何评估 |

## 后续进入正式评估前的门槛

1. 由独立授权确定正式使用完整 24 任务池还是预先冻结的子集；不能看模型输出后挑选任务。Task122 已披露其非研究者盲测及候选暴露边界。
2. 完成所选任务的环境资格、Verifier 与 reset 身份。环境 Canary 不计作独立模型成绩。
3. 在真正的 evaluator 中调用 Task145 `build_eval_run()` → `validate_eval_run()`，由真实生成/环境/Verifier 执行适配层提供各槽记录及可追溯 receipt；合成合同测试不能替代它。
4. 在固定服务器 Python 3.12.14 下验证同一执行提交、所有依赖 SHA、manifest SHA、结果持久化/回读和 failure branches。
5. Claim 前重新核验三份 live 模型树、tokenizer、chat template 和模型来源边界；尤其保留 M0 非原始 Qwen3-8B、M3 来源 PARTIAL、M2 为 post-hoc candidate 的说明。
6. 固定模型顺序、资源预算、请求上限、缺失处理与任务聚类 bootstrap seed/重复次数，并单独取得真实评估授权。

当前只能说：**Task145 的本地合成合同通过；还没有 Task122 生产 evaluator，也没有执行模型对比的准入条件。**
