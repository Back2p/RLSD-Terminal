# Task93 固定 DEV 评估失败封存

日期：2026-10-19 UTC  
状态：`TASK93_EVAL_CLAIM_CONSUMED_NO_RETRY_OR_RESUME`；效果：**NOT EVALUATED**，不是 0/40。按 Issue #8 的 one-shot 边界，本任务停止；不 resume、不重试、不 redispatch、不新建 Task93 claim。

## 发生了什么

Phase A 的真实 core 磁盘门、CPU 模型身份、磁盘/RAM、GPU host snapshot 均已通过。唯一 Task93 claim 创建后，冻结 N20 core 进入 `run_base()`，创建了 run root 和 `RUN_STARTED.json`，随后在 vLLM `LLM(...)` / Ray placement 初始化阶段退出：

```text
ValueError: Current node has no GPU available.
current_node_resource={'CPU': 128.0, ...}
vLLM engine cannot start without GPU.
```

审计这次执行命令后确认，**启动器环境把 `CUDA_VISIBLE_DEVICES` 显式设成了空字符串**：

```sh
CUDA_VISIBLE_DEVICES= HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ... python task93_eval.py --mode launch ...
```

这是执行命令错误导致该 Python/Ray 进程看不到宿主 GPU。它不表示磁盘门回归、Task92 1.1 TB 门重现、插值模型失败或 GPU 被其它 compute PID 占用。此责任属于本次执行命令，不掩饰为外部资源故障。

## one-shot 与现场证据

- 服务器 `lh4090-node031`，Task93 source commit `beb8ee52be211543885145a493948c8b70d39218`，adapter SHA256 `74d7fce2f209d43f6fb6e03188063f92dc1ad709427ace660eff4dbbfff6927f`。
- Task93 claim JSON 文件 SHA256：`a05239d33e91387aed248beaf5a118526e14e729549643e5a744fe0a50a7d461`；claim 内容绑定的 canonical digest（写入 `RUN_STARTED`）：`bb538409e3cf51d6f3aa38b311b4bb0781f638c1e57037b18b4929ed77c1eb08`。
- Claim status 明确为 `TASK93_EVAL_CLAIM_CONSUMED_NO_RETRY_OR_RESUME`，含冻结候选 tree SHA、40-slot manifest SHA、N20 core/harness SHA、Phase-A core-gate attestation及 preclaim resource receipt。
- `RUN_STARTED.json` SHA256：`cd60f89e0b74448ca32b33de66495ac09062dc5ae28be337266c5cd01fd19cb5`。N20 core line 495 的 vLLM `LLM` 创建失败；没有出现 `model_engine_initialized` event。
- `events.jsonl`、`trajectories.jsonl`、`assistant_outputs.jsonl` 各 26 bytes，均仅含初始化 `file_created` 占位事件；无实际 trajectory/output。`summary.json` 不存在；runtime 下无 Task trajectory journal。
- 输出 run tree 当前约 16629 B。没有删除、覆盖或清理任何文件。
- Task92 原 claim SHA256 仍为 `cb7c6657ba97dea4f12c5ecaae861e71efd9d29adb2ea912c8f5904796795e0e`，Task92 文件及目录未触碰。

计数边界：N20 core 已进入评估器，Ray 本地实例曾启动后随失败关闭；vLLM engine 未完成初始化。`model_calls=0`、generation requests=0、completed trajectories=0、optimizer=0、critic=0、teacher=0；没有 DEV score。报告为 **NOT EVALUATED**。

失败后只读宿主快照（UTC `2026-10-19T06:08:55`）：8 个预期 GPU UUID 均 0 MiB，compute-app 列表空；GPU7 利用率 1%。Task93 evaluator 进程已退出。可见的其它用户容器未进入、停止或修改。

## 裁决与边界

Phase A 的根因与证据仍有效；但 Task93 Phase B 的唯一尝试因本地启动环境错误在推理前失败。Issue #8 禁止 claim 后 retry/resume/redispatch，因此**不能修正 `CUDA_VISIBLE_DEVICES` 后再运行**。候选插值模型效果仍未知；继续保留 M3 已观察 DEV 24/40 为最佳已测模型。该失败不得记作 0/40，也不得作候选模型正负能力结论。

没有修改 Task92、Task86、Task90、N20 core、候选权重、冻结 manifest、SIF、Verifier 或科学配置。没有额外 GPU、模型、generation、训练或评估调用。
