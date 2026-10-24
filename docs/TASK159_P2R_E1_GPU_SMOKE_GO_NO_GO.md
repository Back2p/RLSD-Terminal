# Task159-P2R-E1 GPU Smoke 准入结论

**裁定：`PRECLAIM_READY`（工程/配置准入通过）；GPU Smoke 未启动。** 本任务要求到此停止，因此没有创建 Claim、`RUN_STARTED`、one-shot marker、运行目录，也没有加载模型或启动训练。后续执行仍须单独放行，并提供与本次代码和配置 SHA 精确绑定的授权记录。

## 冻结身份

- 基线：Task159-P2R 执行提交 `5e7073586e7f7848800896ef52f3f94495c9b81c`
- 执行代码：`a547daac9b8c01292de93b5b6593f6b9889472b1`
- 分支：`codex/task159-p2r-e1-optimizer-guard`
- 服务器 checkout：`/mnt/data/ywj/task159_p2re1_execution_a547daac9b8c01292de93b5b6593f6b9889472b1`（干净、detached、HEAD 精确匹配）
- 服务器 Python：`3.12.14`，`lh4090-node031`

## 结果

Task86 的正式训练入口现在通过共享的 `ExactOptimizerStepGuard` 运行逐 Turn 路径。固定服务器回归 **77/77 PASS**；生产 dispatch 测试确认 guard 在 step 函数调用 optimizer 前安装，允许一次底层 optimizer 调用并在第二次调用前阻断，同时统计 8 个 microbatch 和 no-grad Teacher forward。该项是 CPU 正控，不是模型更新证据。

四份新配置均由执行提交 `a547daac...` 重新生成，并通过服务器真实 `SkyRL validate_cfg()`：A/B/C 完整配置及 C 单更新 Smoke 均为 `PASS`。Smoke 预算为 4 个冻结 TRAIN 任务、每任务 4 rollouts（共 16）、最多 128 次 Student generation request、Critic 上限 16、每 rank 8 个 microbatch、每 rank 最多一次 optimizer step、全局一次更新；验证时 `CUDA initialized=false`、`Ray initialized=false`、`model_loaded=false`。

旧的连续对话 Mask 探针曾要求规范化后的裸命令 token 与原始带标签采样 Action token 相等。这不符合 P2R 逐 Turn 合同。现已按 `task86_sampled_turn_v1` 分流到正确探针：使用冻结 Task117 tokenizer、生产 TermiGen parser、pinned SkyRL History updater、生产 `TurnRecord`、`pack_turnwise_examples()` 和 position receipt。真实只读 `preflight-only` 返回 `PRECLAIM_PASS`，两轮正控及负控通过：各轮 prompt 与原始 completion 精确绑定；History 保存解析后的命令；Actor target 仍是原始采样 token；裸命令替代和第二轮 prompt 错配均被拒绝；16 个合成 Action target token 进入位置映射，非 Action target 为 0。此为 tokenizer/合成输入预检，不是模型 rollout、loss forward 或 optimizer 更新。

| 检查项 | 服务器观察 |
| --- | --- |
| GPU | 8×RTX 4090；快照时无 compute process，最低空闲显存 22,555 MiB |
| 根盘剩余 | 47.373 GiB（高于 44 GiB 警戒线；运行前必须重查） |
| `/mnt/data` 剩余 | 653.827 GiB |
| 可用 RAM / `/dev/shm` | 491.846 / 251.822 GiB |
| 模型、Ray、训练 | 均未启动 |
| Smoke run root / IPC / TMP | 均不存在 |
| Claim / RUN_STARTED / 消费标记 | 均未创建 |
| 精确授权文件 | 不存在；当前任务未授权执行 GPU Smoke |

资源值是本次只读快照，不保证未来仍空闲。实际启动必须重新运行生产 preflight；不得以本报告替代实时检查。

## 配置 SHA256

配置保存在授权服务器：`/mnt/data/ywj/task159_p2re1_config_artifacts_a547daa/task159_p2re1_configs_a547daa/`

| 配置 | SHA256 |
| --- | --- |
| A / baseline | `83d4bbf6df7989db2abfcdcd4fba6f631d0fe06de02437b45fd3d9bfa3bbeb5c` |
| B / hindsight | `f02a314f08ec0f0f5f75d2ab8aa54d93a84ad6a5c1611ba1a9311368861cdbf6` |
| C / hierarchical | `9913ed0794dc41f260cb64880cc1c0cbac79cfd35faaa527fd3782a893f249d2` |
| C / one-update Smoke | `6c8f32f696c9ae3ac00664adb9a1689e401cd6fdd11427090dc6c05bcf572b51` |
| 配置 manifest | `2ea97e8bd31db9ca5aa187fae48958b6dc1e311ccfa122d0bb69c71c4a8b3a99` |

Task117 模型树：`56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`。Task86 TRAIN10 调度身份沿用冻结 SHA `85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94`；Smoke 子集 SHA `93c73d0c76ed3cd89ee352b8685a76fe8179f139beac6224c7a85bd9b1c11f64`。

## 唯一后续启动命令

仅在 Supervisor 另行放行、资源持有人确认本时段独占、并将精确授权 JSON 放到代码要求的路径后使用。授权 JSON 必须绑定执行提交、Smoke 配置 SHA、模型和 Task86 调度 SHA、8 张 GPU、16 rollouts 与一次更新，并包含有效授权者及有效期。该文件目前不存在，**不要现在执行此命令**。

```bash
cd /mnt/data/ywj/task159_p2re1_execution_a547daac9b8c01292de93b5b6593f6b9889472b1 && /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python scripts/task159_p2_smoke_runtime.py --run-once --config /mnt/data/ywj/task159_p2re1_config_artifacts_a547daa/task159_p2re1_configs_a547daa/TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json --manifest /mnt/data/ywj/task159_p2re1_config_artifacts_a547daa/task159_p2re1_configs_a547daa/TASK159_P2R_E1_CONFIG_MANIFEST.json --expected-commit a547daac9b8c01292de93b5b6593f6b9889472b1 --authorization-record /mnt/data/ywj/task159_p2re1_c_smoke_20261024/TASK159_P2R_E1_GPU_SMOKE_AUTHORIZATION.json
```

运行入口会在不可逆消费边界前重新执行完整 live preflight。越过消费标记后任何错误都按 one-shot 已消费处理，不重试、不恢复、不换目录续跑。

固定服务器证据保存在同一授权服务器的 `.../task159_p2re1_config_artifacts_a547daa/`：CPU 回归日志 SHA256 `b3507c668d6727dfa0b1b49e758aef850c5dd03702e97fd040e1f8b3845f09fd`；本次生产 preflight JSON SHA256 `bad1abef26aefca9891c91697548ed92a54211331ec8f3c37b53369952a6fc90`。GPU Smoke 仍未放行、未启动。
