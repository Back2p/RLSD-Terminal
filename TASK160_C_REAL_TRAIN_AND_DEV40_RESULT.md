# Task160-C 真实训练与 DEV40 结果

## 结论

**FAILED / ONE_SHOT_CONSUMED。** 运行在 Trainer 的 Task86 checkout 身份检查阶段退出，尚未加载模型或开始训练。Task159-P2R-E1A 历史失败保持不变；Task160 不重试、不恢复。没有模型产物，因此 DEV40 配对评估为 `NOT_RUN`。

## 执行身份与前置验证

- 运行：`task160-c-hindsight-rlsd-seed17-five-updates`
- 代码提交：`92f566f27888cf0a3037eedd4902ace00fa8226e`
- 独立分支：`codex/task160-c-full-training`
- resolved-config SHA256：`d2aeee65859bbab72ee336cb9df6a808e7d231e048b6ae58e606c6086d6af130`
- 共同初始化：`M2_POSTHOC_CANDIDATE`；模型树 SHA256 `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`（14 个文件，16,397,433,728 bytes）
- Task86 TRAIN10 Parquet SHA256：`5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c`
- Task86 Schedule SHA256：`85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94`
- 训练上限：5 updates、80 rollouts、最多 640 次 student generation request；无 DEV 数据输入。
- 服务器 Python 3.12.14 定向回归：94 passed，2 个依赖旧 Task159 checkout 路径的历史测试 deselected。
- 最终生产 preflight：`PRECLAIM_PASS`。十个任务源树/SIF、模型、Schedule 和配置身份匹配；Trainer `--startup-check` 通过；Ray/CUDA 未初始化；8 张 RTX 4090 空闲；根盘可用空间 50,833,772,544 bytes（高于 44 GiB 预警线）。

## 实际执行与失败位置

本次确实创建了独立授权记录、Claim、`RUN_STARTED` 和 one-shot 消费标记。Trainer 子进程随后在 `turn_credit_pilot_train.py::_configure_task86_process()` 调用 `git -C <Task160 checkout> rev-parse HEAD` 时退出：

```text
git: symbol lookup error: git: undefined symbol: pcre2_maketables_free_8
```

根因是 Trainer 进程继承的 `LD_LIBRARY_PATH` 包含 Apptainer helper 的 `utils/lib`，使系统 `git` 加载到冲突的 PCRE2 动态库。进程在导入 Ray 之前退出；这是执行环境/入口失败，不是训练算法或奖励结果。

| 证据 | 实际值 |
|---|---:|
| Trainer return code | 1 |
| Terminal rollout / Verifier reward | 0 / 未产生 |
| Hindsight Critic requests / returns | 0 / 0 |
| Teacher no-grad forward | 0 |
| Actor backward / optimizer update | 0 / 0 |
| checkpoint / HF export | 未生成 |
| DEV40 配对评估 | `NOT_RUN` |
| one-shot | 已消费，永久封存 |

## 资源释放与证据位置

结束时未见 Task160 runner、Trainer 或 Ray worker 残留；8 张 GPU 均为 0 MiB 使用。根盘剩余 50,833,764,352 bytes，`/mnt/data` 剩余 701,829,574,656 bytes。未停止或清理其他用户进程与资产。

受控服务器原始证据目录：`/mnt/data/ywj/task160_c_hindsight_rlsd_seed17_20261024/run/`。关键文件 SHA256：

| 文件 | SHA256 |
|---|---|
| `TASK160_GPU_AUTHORIZATION.json` | `564648359c2a174f4c68fe79f852fe54b1c02d53e3c737ae1606370ab50c04c1` |
| `TASK160_C_CLAIM.json` | `e2f54b99aeefff0806a3f1880c70424080dba1647b8e906f4fb808c66c1fd229` |
| `RUN_STARTED.json` | `7760ba9dd58cf44c05a10e8553bcda13d618ab0d4770bd2c616e510a820db746` |
| `TASK160_C_ONE_SHOT_CONSUMED.json` | `f818d49bbc9d855680097dc2e998edc85702aba932590e116ecbb39c40a69913` |
| `TASK160_C_TRAINING_RESULT.json` | `0d8aac984049929069687bb02830d7055837ca92cd871b1257f063f83ec10999` |
| `trainer.log` | `0d4f4e6edad685920681165a376a1d9701b234ec0cd5143283f7cb3d483b4606` |

训练没有产生能力分数，也没有提供 Hindsight/RLSD 有效性证据。任何后续训练都必须作为新的、单独授权的实验身份；不得复用或改写本次 Claim。
