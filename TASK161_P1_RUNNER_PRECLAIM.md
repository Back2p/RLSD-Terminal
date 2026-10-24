# Task161-P1｜独立训练 Runner 准入结果

## 裁定

`PRECLAIM_PASS`。Task161 的独立五次更新 Runner 已接通，固定服务器回归通过，生产 `--preflight-only` 通过。本次停止在消费边界之前：没有创建 Claim、`RUN_STARTED` 或 one-shot marker，没有初始化 Ray/CUDA、加载模型或启动训练。

## 冻结身份

- 执行代码提交：`002c293db5101be0b7200f4f0abc50d6053b5c43`
- 分支：`codex/task161-git-ldpath-preflight`
- run ID：`task161-c-hindsight-rlsd-seed17-five-updates`
- 配置：`/mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024/artifacts/TASK161_C_HIERARCHICAL_SEED17_RESOLVED_002c293d.json`
- 配置 SHA256：`d28fc958e6dd606d711f6b48d2587da228a87531f110f2d2b53d236de3e3013f`
- manifest SHA256：`49c1b63dbc3059a23fbc77818c057ab5d3f43e85c93b87e81519a68d3328fa45`
- 服务器 preflight 回执 SHA256：`a353b0792b8cbea4adf89a7a78af7aaad621921389d9016ccf0e99b60b66ede3`

任务协议仍为 Task117 `M2_POSTHOC_CANDIDATE` 初始化、Task86 TRAIN10、seed 17、5 次更新、最多 80 rollouts；没有改变训练超参数或数据身份。

## 验证结果

- 授权服务器：`lh4090-node031`，Python `3.12.14`；执行 checkout 干净且精确匹配执行提交。
- 定向服务器回归：`31 passed`。
- Task161 生产 Runner：`PRECLAIM_PASS`；Task86 20 行/10 个任务、Task117 模型树、源文件绑定及真实 Trainer startup-check 全部通过。
- Trainer startup-check 确认 `ray_initialized=false`、`cuda_initialized=false`、`model_loaded=false`；实际 Git/动态库检查通过；短 IPC 上限检查通过。
- DP padding 回归：8 个 worker identity 报告实际 DP size 4 时，以 4 补齐；5 个有效 Turn 补为 8 行，3 行 padding 的有效训练 loss mask 全零。
- 预检时 GPU 为 8×RTX 4090，显存占用均为 0 MiB、无 compute process；末次只读快照仍为 0 MiB、0% utilization。可用 RAM 528,323,002,368 B，根盘余量 50,822,545,408 B（高于 44 GiB 警戒线），`/mnt/data` 余量 701,706,649,600 B，`/dev/shm` 余量 270,392,209,408 B。
- Task161 run-root 下的授权、Claim、`RUN_STARTED`、消费标记及结果文件均不存在。仅生成了独立的配置、manifest、unsigned 授权草稿和 preflight 回执。
- Task161 Runner 复用 Task160 的纯验证/资源辅助函数，但 Claim、授权、`RUN_STARTED`、消费标记和结果路径全部指向 Task161；它没有读取或写入 Task160 Claim/one-shot 文件。Task160 历史状态未作修改。

## 唯一 `--run-once` 命令（仅供后续单独放行后使用）

当前没有已批准的 Task161 GPU 授权文件；以下命令现在不应执行。Runner 会要求该文件严格绑定本次 run ID、执行提交、配置/model/schedule SHA、8 卡范围及 5-update/80-rollout 预算，并验证有效期。

```bash
cd /mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024/code_002c293 && \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
scripts/task161_c_train_runner.py \
--run-once \
--config /mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024/artifacts/TASK161_C_HIERARCHICAL_SEED17_RESOLVED_002c293d.json \
--manifest /mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024/artifacts/TASK161_C_CONFIG_MANIFEST_002c293d.json \
--expected-commit 002c293db5101be0b7200f4f0abc50d6053b5c43 \
--authorization-record /mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024/artifacts/TASK161_C_GPU_AUTHORIZATION_002c293d.json
```

本次授权仅覆盖代码接线、回归、配置物化和 preflight；没有批准 Task161 Claim 或 GPU 训练。不得从本报告自动进入 `--run-once`。
