# Task85-G0-SamplerFix closeout

## 结论

**SamplerFix 工程子门：CPU PASS。Task85 整体：`BLOCKED_PENDING_SUPERVISOR_REVIEW`，真实 GPU 诊断未启动。** 本轮严格止于 CPU-only 实现、真实数据集只读预检、测试和源码装配。未创建 claim/run root；没有真实模型加载、模型调用、生成、rollout、optimizer update、endpoint evaluation。

## 修复内容

在 Task84-R2a 候选组合树中新增 `skyrl_train/task85_diagnostic_sampler.py`，并仅在显式 `TASK85_FIXED_B0_B1_SAMPLER=1`、既有 Task84 B0/U1/B1 guard、manifest path 与 SHA256 全部通过时启用。它读取已有 review-frozen manifest，不挑题；要求 B0/B1 均为同样顺序的 4 个不同 task ID、每题 4 个 slot、32 个 manifest rollout UID 全局唯一，并将 manifest 状态限制为 `FROZEN_FOR_REVIEW_NOT_AUTHORIZED`。

Sampler 扫描实际 `PromptDataset`，要求每个冻结 task ID 在训练数据中恰好唯一匹配；只产生 8 个样本索引，因此 `batch_size=4` 时恰好两批。它对每个实际批次记录 policy version、task 顺序及规范 JSON（UTF-8、排序键、紧凑分隔符、拒绝 NaN）的 `prompt + env_class + env_extras` SHA256。B0 必须是 version 0，B1 必须是 version 1，且 B1 的输入哈希逐 task 与 B0 相同。验证失败会先 fsync 失败事件再抛错。

Trainer 仅在诊断开关下把此 sampler 传给现有 `StatefulDataLoader` 并关闭 shuffle；非诊断路径仍保持原 `shuffle=True` 行为。生产 `PromptDataset` 不支持以冻结 task ID 作 sampler key 的独立字段，因此采用最小等价接线：在 dataset 完成正常预处理后按 `env_extras.extra_info.task_id` 建立唯一索引，再用有限 sampler；不改 JSONL/Parquet、正式 sampler、dataset 内容或 GRPO loss。

已有 B1 流程仍在生成之后、reward postprocess、logprob/scoring、optimizer 之前退出；B1 不更新模型。生成器为每一批重新创建和初始化环境，实际轨迹 UID 由既有生成器路径产生，预算门拒绝 UID 复用。导出 hook 仍由 Task83 外层 `TurnCreditTrainerMixin.train()` 在 base trainer 返回后触发；本轮未改此行为。预期不产生周期 checkpoint/export；若未来另行授权执行，U10/B1 后的 final HF export 仍可能发生，Task83 历史实测大小约 32,778,912,366 bytes；Task85 精确峰值仍 UNKNOWN。

## 冻结输入核验

冻结 manifest SHA256：`45de74b3179d7120bfcace48076b78f21ef2509e914a922d23e7abc35fe9f2ef`。B0/B1 task 顺序完全相同：

1. `task_000000_86043975`
2. `task_000000_1ae11682`
3. `task_000000_7a8866ec`
4. `task_000000_d4f2a584`

只读核验使用冻结 Task83 `train20_seed17.parquet`，其 SHA256 与 manifest 绑定值 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff` 一致。使用 Task83 的 Qwen tokenizer（`AutoTokenizer`，未加载模型权重）及冻结 `ModeAwareTokenizer(current_thinking)` 包装，通过实际 `PromptDataset`，20 行均保留；生产 batch-size 下 B0/B1 两批均按冻结顺序返回。逐 task 的规范化输入 SHA256：

| Task ID | `prompt + env_class + env_extras` SHA256 |
|---|---|
| `task_000000_86043975` | `d4804233d0f30fbd6a2b93efcad514bb9bbcec7ae574be482d28cdaa51e806a1` |
| `task_000000_1ae11682` | `13c31ffad2ebe34c447ef04c78651cb31e97ee2d6e5fc5067ce02a2451f3a208` |
| `task_000000_7a8866ec` | `e1d7c8f25577f95c000f5b0a4b45bf28aa31b39722c613d55517a93d56c47fc3` |
| `task_000000_d4f2a584` | `c1f23125938b3999d966ffe32ead56f0fb6c7240fb5aa1a198fe727d7b22f956` |

该预检证明当前冻结数据上 B0/B1 的输入相同，不证明真实 rollout 或策略行为。四个 task 在 B0/B1 重叠是冻结设计，供同任务 U1 前后配对；32 个 rollout UID 不重叠，B1 必须重新生成并重建环境。

## CPU 验收与源码身份

远端 Task83 Python 3.12.14 下复跑：Task84-R2a 64/64，Task85 SamplerFix 与组合测试 23/23，合计 **87/87 PASS**。测试使用 `CUDA_VISIBLE_DEVICES=`、离线 Hugging Face 环境、`PYTHONDONTWRITEBYTECODE=1`、Python `-B`。新测试走真实 `PromptDataset`、真实 `StatefulDataLoader`、生产 `RayPPOTrainer.build_dataloader()`、生产 generator 的 CPU fake env/engine 路径；包括 `num_workers=8` 顺序测试、唯一/缺失/重复 ID、manifest/order/hash 错误、B1 UID 新鲜度、双批次后无第三批、非诊断 shuffle 保持及 B1 训练边界。

本机与服务器的逻辑组合源码均为 52 文件、621,374 bytes，canonical tree SHA256（按排序 `relative_path + TAB + file_SHA256 + LF`）均为 `8c1ea70220fbf03fda11f036fb1dab36334b2fb9db740d89bfbc643c6615cdc3`。服务器 transfer 目录还可见 68 个 macOS AppleDouble `._*` sidecar（各 163 bytes）；它们不是 Python 源码/模块，未删除，且不计入逻辑源码树 digest。逐文件哈希见 `COMPOSED_SOURCE_SHA256SUMS.txt`。

主要变更文件：

| 文件 | SHA256 |
|---|---|
| `.../skyrl_train/trainer.py` | `afd33ab0d92e7595fda6ebc343d1d09dc763c0062869b744eafd60fc12d784fd` |
| `.../skyrl_train/task85_diagnostic_sampler.py` | `9332a6feba0284bc7aa0ca2d8f87f3dd461b5cc7fc919ed6dbafb4c924881929` |
| `.../tests/test_task85_fixed_sampler.py` | `361fb03261882479b03035f4d2d5be0dac31b87b6bfe8ddd2b2ce78b72965447` |

候选代码差异仅限上述 trainer 的 Task85 初始化/loader/批次 attestation 接线、新 sampler、SamplerFix CPU 测试。没有改 model、GRPO loss、optimizer、seed、sampling、TP/SP、credit、reward、Task83 历史文件或 manifest。

## 服务器资源观察与边界

服务器独立 CPU 候选目录：`/mnt/data/ywj/task85_samplerfix_cpu_candidate_20261017`，本轮快照约 4.9 MB（含 CPU 测试 cache）；代码与测试只在此新目录/该 Git 分支，不触碰 Task83 历史 run/checkpoint。2026-10-17 14:11:17 UTC 快照：RAM available `528,270,934,016` bytes；`/mnt/data/ywj` free `929,273,511,936` bytes。14:13:33 UTC 的只读 GPU 快照为 8 张 4090 均 0 MiB、GPU0–6 为 0%，GPU7 为 2%，无 NVIDIA compute-app PID；`sj` 的 Docker 进程仍以 `--gpus all` 启动，未进入、停止或修改容器，故独占使用权没有被本轮证明。此前 1 TB/1.1 TB 保留线依用户最新指示不作为本轮阻断条件。Task85 精确临时峰值和日志上限尚未实测，属于未来 GPU 运行前需核验项，不影响本轮 CPU 修复结案。

## 当前状态和剩余 UNKNOWN

- **SamplerFix 与 CPU/model-free 验收：PASS。**
- **完整 Task85 G0：尚未放行。**本轮指令要求停止等待 Supervisor 审查；one-shot claim、run root、Task85 executable authorization 均未创建。
- **未来正式 run output root 尚未冻结**：本轮只建立 CPU 候选目录，不创建 checkpoint/export/diagnostic 输出目录；未来如获独立授权，必须由已审核的 launcher/config 指定并核验可写性。
- one-shot claim 的真实消费/原子性/fsync/hard-stop 链路本轮未运行，不能从 CPU sampler 测试推断已端到端验收。Task84 的 B0/U1/B1 budget regression 通过，但不是新的 Task85 claim 验证。
- **真实模型/环境生成、真实 B1 新鲜轨迹、FSDP/NCCL、真实 optimizer、真实 vLLM 同步/驻留权重：UNKNOWN。** CPU fake-engine PASS 不可解释为 GPU 闭环验证。
- `sj` 容器 GPU 访问归属没有获得新的独占调度证明；本轮未触碰它。
- 当前磁盘不是按历史 1 TB 线判定；预期最终导出约 32.78 GB，实际峰值/诊断日志峰值 UNKNOWN。

因此只交付本补丁和 CPU 证据，**不自动启动 Task85**。
