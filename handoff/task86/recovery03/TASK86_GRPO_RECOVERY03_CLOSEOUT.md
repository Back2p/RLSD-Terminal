# Task86 GRPO Recovery-03 Closeout

**状态：`CLOSED_FAILED_NO_RETRY`**

**主线结果：SFT Recovery-03 成功；M2 有效。GRPO one-shot 在训练启动阶段失败，未产生 M3。**

本记录只封存一次已授权执行及其现场。它不授权修复后重启、resume、重试、额外训练或评估。

## 1. 结论

- Task86 Recovery-03 SFT 已完成 **17/17 optimizer updates**，得到有效 M2；135 个有效 Action 样本，另有 1 个零权重 padding row。SFT 没有生成式 rollout 或 endpoint evaluation。
- Task86 GRPO 授权只 dispatch 一次。Claim 已消费，状态为 `CLAIM_CONSUMED`。执行器启动了 Ray/vLLM，按冻结路径加载 M2，但在 Task83 trainer setup 阶段失败。
- 主异常是 `RuntimeError: Qwen3 Stage-0A assistant-token mask template is unavailable`，位置为冻结 Task83 运行文件 `turn_credit_pilot_train.py:2043`，调用链为 `get_generator()` → `_setup_trainer()`。该异常发生在训练 rollout/optimizer 主循环之前。
- 异常处理期间，vLLM teardown 另有 `AttributeError: 'Worker' object has no attribute '_model_update_group'`，位置为 `skyrl_train/inference_engines/vllm/vllm_engine.py:124`。日志把它记为 teardown warning/error；现有证据不足以把它认定为主异常的原因。
- 不存在有效 GRPO 训练结果、M3 或可评估 checkpoint。因此没有进行 M0/M2/M3 对比评估。

## 2. 执行身份与绑定

| 项目 | 值 |
|---|---|
| 仓库 | `Back2p/RLSD-Terminal` |
| 执行分支 / 代码提交 | `codex/task86-recovery03-fsdp-fix-20261018` / `acf89e15e253e0a61bfc63d49f1a52eb2ab75ebc` |
| 执行计划 SHA256 | `d462ab28f34fa66c4937476a75e4b85e02eedd7fa55bbaea74c72214cb55a0a6` |
| Recovery-03 authorization SHA256 | `eb6f67ad544b80cc495da28d4274d20f111200647d9b1b64fe9e7bfe26bcbc26` |
| GRPO runner SHA256 | `4ec01567a12711160e01e78779646671adfae340cf2c65ba3b5730f1724deafe` |
| GRPO preflight SHA256 | `854979552528d7e93901ac93fec8b6ecaf7f14a2723ad441a561fa286af07c9e` |
| SFT adapter SHA256 | `86c321bd9efea2cb42517117ad3c3b5c4e0a686504e800c15c9112a013cd611f` |
| M2 receipt SHA256 | `1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00` |
| M2 tree canonical SHA256 | `2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6` |

授权与计划在 server runner 上校验通过。执行 claim 中的计划及授权哈希分别与上表一致。GRPO 运行根目录为：

`/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_recovery03`

M2 路径为：

`/mnt/data/ywj/task86_sft_grpo_20261018/models/m2_terminal_sft_recovery03`

## 3. 失败证据

运行日志显示 vLLM 使用 M2 路径、`tensor_parallel_size=4`，加载模型并完成引擎初始化。随后 Task83 setup 在构造 generator 时无法取得 Stage‑0A assistant-token mask template，worker 以 `RayTaskError(RuntimeError)` 退出。由于失败位于 `_setup_trainer()` 的 generator 构造阶段，训练迭代、rollout 生成和 optimizer update 均未开始。

teardown 时 vLLM 的 `destroy_weights_update_group` 调用到 `Worker` 上不存在的 `_model_update_group` 属性。它是本次 startup failure 后的 teardown 错误；不能据此推断 rollout 或权重更新曾成功发生。

### 计数与证据边界

| 项目 | 实际结果 | 证据说明 |
|---|---:|---|
| GRPO dispatch | 1 次 | `DISPATCH_RETURNED.json`、唯一 claim |
| GRPO generation request / rollout | 0 | trainer 在 generator/setup 阶段退出；未见 rollout/accounting ledger |
| optimizer update | 0 | 异常发生在训练循环之前；未见 trainer update ledger |
| critic / teacher call | 0 | 本次 GRPO 路径未进入相应调用 |
| endpoint evaluation | 0 | 无 M3，不满足评估前置条件 |
| M2 模型加载 | 已发生 | vLLM 日志记录冻结 M2 路径、TP=4、权重加载及引擎初始化 |
| 低层 vLLM warm-up forward 的精确次数 | UNKNOWN | 初始化日志提到 warm-up，但没有独立 forward 计数；dispatch/boot 的 `model_calls=0` 是非终态快照，不能替代终态账本 |

没有找到 `accounting.jsonl` 或 canonical trainer counter ledger。因而前述 rollout/update=0 是由 terminal traceback 的执行位置及无 rollout/update 事件共同支持的执行事实；低层模型加载/初始化 warm-up 不等同于 task rollout，也不应混记为训练更新。

## 4. 只读结束态快照

服务器 `lh4090-node031` 的只读检查显示 Task86 runner PID 已不存在，`WORKER_EXIT.json` 标记 `WORKER_EXITED_WITH_EXCEPTION` 且为 terminal。检查时 8 张 GPU 均报告 0 MiB，`nvidia-smi` 未列出 compute PID；`/mnt/data/ywj` 可用空间约为 `912,753,524,736` bytes。服务器上观察到实验室 `sj` Docker 进程及既有 AgentWorld tmux，但没有进入、停止或更改它们。

关键运行证据 SHA256：

| 文件 | SHA256 |
|---|---|
| `TASK86_GRPO_CLAIM.json` | `08a14186c0fd3e1feb0ab3dfee1226d927d7b474d607b4a3f7539695c0343348` |
| `WORKER_EXIT.json` | `25059783b55157bbc796b4db8ee99782761622a722986a78bdd4e4f49eacd244` |
| `logs/trainer.stdout.log` | `d4e5b763e1aeb34cba3bcfc3ee0ccb2d8d38fff4e5022cddd99ef221be4d6b98` |
| `logs/trainer.stderr.log` | `31be4a0e8f3be476a2f3c273793a2d06fb426dd7a622a98536f4ab3a0914aaf4` |

这些原始运行文件留在服务器原路径；未改写、移动或删除。记录的 hash 用于后续只读核验。

## 5. 授权边界与结案

Recovery-03 的 GRPO one-shot 已被消费，不能把该启动视作未发生，也不能用失败现场创建新的 attempt。按 Issue #1 的失败停止要求：

- 不重试、不 resume、不修复后重启；
- 不创建新的 claim 或 Recovery-04；
- 不运行 Task85、endpoint evaluation 或额外训练；
- 保留 M2、claim、worker exit 和完整日志作为证据。

**最终判定：`SFT_PASS / M2_VALID / GRPO_STARTUP_FAIL / NO_M3 / NO_EVALUATION`。** 任何后续运行都需要研究决策方发布新的、独立且明确的授权；本 closeout 不构成授权。
