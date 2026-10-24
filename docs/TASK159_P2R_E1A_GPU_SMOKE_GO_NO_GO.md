# Task159-P2R-E1A｜GPU Smoke 准入结论

**工程裁定：`PRECLAIM_READY`。GPU Smoke：`NO_GO_PENDING_RUN_BOUND_AUTHORIZATION`。**

本次只修复并验证了 P2R 后验收器；未运行 `--run-once`，未创建 Claim、`RUN_STARTED`、one-shot 消费标记或 Smoke 运行目录；未加载模型或启动训练。

## 执行身份

- Task159-P2R-E1 基线：`a547daac9b8c01292de93b5b6593f6b9889472b1`
- Task159-P2R-E1A 执行提交：`913dd71b45edc3ff2784d15fc3e5817c09b5f2a8`
- 分支：`codex/task159-p2r-e1a-auditor`
- 服务器 checkout：`/mnt/data/ywj/task159_p2re1_execution_913dd71b45edc3ff2784d15fc3e5817c09b5f2a8`，HEAD 精确匹配且工作树干净
- 服务器：`lh4090-node031`；Python `3.12.14`

## 验收器修复与测试

新增仅供 `TASK159_P2R_E1` 使用的版本化验收分支 `task159_p2r_e1_postrun_audit_v1`，旧 Task159-P2 `trajectories` 验收逻辑保留不变。新分支读取生产格式的 `episodes`/Turn provenance、采样 Prompt/Action 哈希、Actor Turn 位置回执、Critic 请求/返回与 Turn Credit、RLSD Teacher/Rank 指标、四个 rank 的 optimizer-step 事件和 summary，以及实际 checkpoint/export 产物。

它能区分 rollout 已产生但更新失败、Critic/Teacher 已运行但没有有效信用信号、optimizer 已更新但后验收不完整，以及完整成功；不再要求 P2R 已废弃的连续 Action Span 字段。

合成正控包含 16 Episode、4 个任务各 4 条及完整 P2R 字段，结果为 `SUCCESS`。缺 Turn、Prompt/Action SHA 错配、optimizer 事件缺失、Critic 数量不符均被拒绝；另有四种执行结果分类回归。上述均为合成审计合同测试，不是训练结果。

授权服务器固定回归：

```text
tests/test_task86_turnwise.py
tests/test_task159_smoke.py
tests/test_task86_wiring.py
tests/test_turn_credit.py
78 passed, 0 failed
```

## 新配置与服务器验证

新配置在独立目录生成，并绑定执行提交 `913dd71...`。服务器配置验证确认 A/B/C 与单次 C Smoke 的 SkyRL `validate_cfg()` 全部 `PASS`，Smoke 限额为 16 rollouts、最多一次 global optimizer update；配置验证没有初始化 CUDA/Ray、加载模型或创建运行目录。

| 配置 | SHA256 |
| --- | --- |
| A / baseline | `2c1bbe695e4cb872b2fbbe96ea7b10fa21b885019f96ad4067892f474b59150d` |
| B / hindsight | `2d836e4c221f9340eec9e00c42d25cd14c992ac059c79de6339b35b1f0654ac9` |
| C / hierarchical | `cff0a7237f76d16ae8f7e81ec1f3a790fd31bf22cdc939c905b355e469aabf9c` |
| C / one-update Smoke | `05270f0b09b626ed484f7c828a8f370d20deca9dc9be768e7242487b81ef80e2` |
| 配置 manifest | `d1d17b020d9b509efdfccb76ffdc562e1d58d72b01ffa0cf835a59fd699918a9` |

Task117 模型树身份：`56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`。Task86 schedule：`85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94`。

以正式生产入口、相同 C Smoke 配置和执行提交运行的 `--preflight-only` 返回 **`PRECLAIM_PASS`**。当时观察到：

- 8×RTX 4090，compute-process 列表为空；空闲门禁通过。GPU 利用率快照最高 2%，这是瞬时资源快照，不等同于训练进程。
- 根盘可用 `47.368 GiB`，高于 44 GiB 警戒线；`/mnt/data` 可用 `653.701 GiB`；RAM 可用 `491.855 GiB`，`/dev/shm` 可用 `251.822 GiB`。
- Apptainer helper、冻结导入来源、短 IPC 路径及 sampled-turn Action Mask 检查均通过。
- `model_loaded=false`、`ray_started=false`、`one_shot_consumed=false`；Smoke run root、IPC 和 TMP 路径均不存在。

这是一次只读、时点性的 preflight；实际执行前仍必须重新检查实时资源。

## GPU 授权与消费边界

用户此前已在本对话明确确认整机 8×4090 独占授权。**但当前执行 SHA 与新 C Smoke 配置对应的授权 JSON 尚不存在**，因此还不能越过正式消费边界。

程序要求的授权文件路径：

`/mnt/data/ywj/task159_p2re1_c_smoke_20261024/TASK159_P2R_E1_GPU_SMOKE_AUTHORIZATION.json`

文件必须是服务器运行用户所有、不可由组/其他用户写入的普通文件，且字段集合必须精确为：

```text
schema, status, run_id, execution_commit, resolved_config_sha256,
model_tree_sha256, task86_schedule_sha256, gpu_indices,
full_machine_exclusive_8x4090, max_optimizer_updates, max_rollouts, scope,
authorization_id, authorized_by, approved_at_unix, expires_at_unix
```

其中必须绑定：

- `schema=TASK159_P2R_E1_GPU_SMOKE_AUTHORIZATION_V1`
- `status=APPROVED_FOR_SINGLE_UPDATE_C_SMOKE`
- `run_id=task159-p2r-e1-c-smoke-seed17-update01`
- `execution_commit=913dd71b45edc3ff2784d15fc3e5817c09b5f2a8`
- `resolved_config_sha256=05270f0b09b626ed484f7c828a8f370d20deca9dc9be768e7242487b81ef80e2`
- 当前冻结的模型树 SHA、Task86 schedule SHA、`gpu_indices=[0,1,2,3,4,5,6,7]`、`full_machine_exclusive_8x4090=true`、`max_optimizer_updates=1`、`max_rollouts=16` 及精确 scope `single Task159-P2R-E1 C-group update smoke only`
- 非空 `authorization_id`/`authorized_by`，以及有效且未过期的 `approved_at_unix`/`expires_at_unix`

授权文件缺失或字段与当前身份不符时，runner 会拒绝运行。不得复制旧 SHA/配置的授权记录，也不得由本次 E1A 预检代为签发。

## 唯一后续启动命令

**仅在上述精确授权文件已由授权方提供、重新确认实时资源，并另行明确放行后执行；当前不得运行：**

```bash
cd /mnt/data/ywj/task159_p2re1_execution_913dd71b45edc3ff2784d15fc3e5817c09b5f2a8 && /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python scripts/task159_p2_smoke_runtime.py --run-once --config /mnt/data/ywj/task159_p2re1_config_artifacts_913dd71/task159_p2re1_configs_913dd71/TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json --manifest /mnt/data/ywj/task159_p2re1_config_artifacts_913dd71/task159_p2re1_configs_913dd71/TASK159_P2R_E1_CONFIG_MANIFEST.json --expected-commit 913dd71b45edc3ff2784d15fc3e5817c09b5f2a8 --authorization-record /mnt/data/ywj/task159_p2re1_c_smoke_20261024/TASK159_P2R_E1_GPU_SMOKE_AUTHORIZATION.json
```

## 服务器证据

证据目录：`/mnt/data/ywj/task159_p2re1_config_artifacts_913dd71/task159_p2re1_configs_913dd71/`

- CPU 回归日志 SHA256：`15afe57c1dbf8faffb446719b0e9c236ecca87551a3bc2dbd4ea117d0b8a1ba4`
- `--preflight-only` 日志 SHA256：`9ea4be986817688df3b679fd80bda5b4312f038731befb602aab6965c23fd25c`
- `SHA256SUMS.txt` SHA256：`f8321ad45a1be6beda1f8059cf40b8f0358d59f648b594097769e11f1a6f0b88`

截至结案复核，C Smoke run root、其 `RUN_STARTED`/消费标记及上述授权 JSON 均不存在。Task153/Task155 历史状态没有修改。本报告及本次 E1A 代码不构成 GPU 执行成功、模型效果或正式训练结果。
