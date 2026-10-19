# Task93 — N20 核心磁盘门根因与安全性核验

日期：2026-10-19（UTC）  
结论：`TRUE_CORE_GATE PASS`；Task92 失败属于持久 preflight 字段缺失，不是实际 1.1 TB 阈值未被覆盖。Task92 旧 claim 与证据未修改，Task93 尚未创建 claim、run root 或调用 GPU。

## 1. 精确根因

服务器实际文件身份：Task92 adapter SHA256 `4b4b777b17a65f5868b82d8d5420be7f95f5912da302956d49cd6cf17d16046e`；Task86 harness SHA256 `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`；N20 core SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`。Task90 使用相同 harness 与相同 N20 core。

Task92 `launch_mode()`（`task92_eval.py:345–371`）确实把真实 core 的 `DISK_GUARD_BYTES` 设成 64 GiB，并将本次 fresh `free_bytes` 加入传给 core 的内存字典。但 core 的 `run_base()`（N20 core `:416–427`）同时读取 `PREFLIGHT_PATH` 中的持久记录，并检查：

```python
recorded_preflight.get("free_bytes", 0) < DISK_GUARD_BYTES
or preflight.get("free_bytes", 0) < DISK_GUARD_BYTES
```

Task92 持久 `TASK92_PREFLIGHT.json` SHA256 `67571eda1b29e1a67701ece7a83162dce96a6458965c72fa2c9049ea481bb63a` 没有顶层 `free_bytes`；只有嵌套的 `resource.disk_free_bytes=780532998144`。因此持久字段读取为默认值 0，而传入的动态字段为 780532973568，core 仍按实际 64 GiB guard 正确拒绝。报错文字中的“1.1 TB”是 core 内的旧硬编码文案，不是这次运行时的比较阈值。

这条链已在服务器 Python 3.12.14、Task86 实际 `_prepare_runtime_and_probe(run_probe=False)` 加载出的**真实 `core.run_base`** 上执行验证；`run_base.__globals__ is core.__dict__` 为 true，调用函数与被核验模块相同。

## 2. Task90 对照及真实 core 正控

Task90 持久 preflight SHA256 `ae37d3b948c3b9ea23eb65c032a2ce76913288390d7330888a18a612d67d487f` 含顶层 `free_bytes=813314531328`。Task90 adapter 同样把 guard 设为 64 GiB，且要求其持久 preflight 与 Task86 frozen preflight 字节一致。其归档运行完成 40 条轨迹。

本次将 Task90 原 preflight、Task92 原 preflight和 Task93 精确 schema 分别送入同一真实 `core.run_base()`：

- Task92 原 preflight：在 `:425–426` 复现 `N20 preflight or current disk space is below...`。
- Task90 原 preflight：通过真实资源谓词；trace 在 `:427`（下一条是 run-root 存在性检查）截停。
- Task93 持久字段 schema：以真实 `shutil.disk_usage('/mnt/data/ywj').free` 通过到同一 `:427` 安全边界。
- 负控：`free_bytes=64 GiB−1` 在真实 core 被拒绝；冻结 manifest SHA 被改动的身份负控在资源谓词前被拒绝。

trace 在执行 `if RUN_DIR.exists()` 这一行之前抛出哨兵；因此没有创建 run root、`RUN_STARTED`、环境、模型、vLLM engine 或评估轨迹。临时 preflight 位于系统临时目录并在测试结束时清理。

## 3. 磁盘与主机资源依据

Task93 采用 Task90 已成功使用的同一明确预算：一次评估预留 128 GiB，另保留 64 GiB free-floor；launch 时要求 `disk_free >= reservation + floor`。这不是删除或伪造空间，也不是无门槛绕过 core：Task93 在不变的 N20 core 上以真实顶层 `free_bytes` 满足 64 GiB 比较，同时 wrapper 独立执行更严格的 192 GiB 预留门。

Task90 preclaim 的真实磁盘可用量为 813314465792 B；预留 137438953472 B；扣除预留后 675875512320 B；64 GiB floor。其完整 40 槽 run tree 结束后含 85 个文件、文件总字节 1214394 B、目录树 `du -sb` 为 2045882 B。Task90 没有逐秒记录整个进程的磁盘峰值，故不把最终文件大小冒称为运行峰值；N20 core 源码也没有 checkpoint/HF export 路径。Task93 的 32.78 GB 候选权重已经在磁盘，不复制或重导出；评估只新增受 40×H8、≤320 generation requests 限制的 JSONL、终端 journal 和 summary。候选文件不算作本轮新增空间。

Task93 model-free preflight（服务器 UTC 2026-10-19 06:00:49 左右）记录：

| 资源 | 实测 | 门槛/预算 | 判定 |
|---|---:|---:|---|
| `/mnt/data/ywj` 可用 | 780532932608 B | ≥ 206158430208 B（128 GiB + 64 GiB） | PASS |
| 预留后预计可用 | 643093979136 B | free-floor 68719476736 B | PASS |
| 可用 RAM | 526736039936 B | ≥ 137438953472 B | PASS |
| GPU | 8 个冻结 UUID，全部 0 MiB；compute PID 空 | 8 张完整、无外部 compute | PASS |

GPU 7 快照利用率 2%，但显存为 0、compute-app 列表为空；没有进入、停止或改动可见的 Docker 容器。当前资源剩余裕量很大。仍然保留一个已知局限：没有 Task90 的运行中磁盘时序峰值，也没有另行测量外部库的暂存缓存峰值；128 GiB 预留是大幅高于已观察到持久产物的保守保护预算，launch 会立即重新测量，低于预算则不创建 claim。

## 4. 冻结输入与 CPU 身份

- 候选：`FP32(0.75*M3+0.25*M0)`；tree SHA256 `da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0`；399 tensors / 7 shards / 32778904170 B。
- M0 SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`；M3 SHA256 `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`。
- Task86 frozen 40-slot DEV manifest SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`；Parquet SHA256 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`。
- tokenizer/template/generation assets 与 M3 一致；10 个 DEV task 的 rendered prompt IDs 与 M3 相同；native vLLM architecture 为 `Qwen3ForCausalLM`。
- 本轮重新 CPU structural load：Qwen3 / 36 layers / 8190735360 parameters，missing/unexpected/mismatched/error keys 为空；参数全在 CPU，CUDA initialized 前后均 false；forward/generation=0。
- runtime：Python 3.12.14，SkyRL commit `fc591709e31e215c0147db748cb03208bb1c9e8b`，worktree clean。

## 5. 回归及副作用边界

服务器 venv `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` 执行真实 N20 core 回归：**7/7 PASS**。覆盖 Task92 失败复现、Task90/Task93 实际 core 正控、低磁盘负控、身份错配负控、真实函数 globals 身份及零副作用检查。最终没有 Task93 claim / run root / `RUN_STARTED`；model calls、generation、evaluation trajectories、optimizer updates 均为 0。

本任务新增文件仅位于 `handoff/task93/`：Task93 adapter 与 core-gate 测试。Task92、Task86、Task90、N20 core、权重、manifest、Verifier 和科学条件均未修改。Task92 claim SHA256 `cb7c6657ba97dea4f12c5ecaae861e71efd9d29adb2ea912c8f5904796795e0e` 保持不变。
