# Task110：SFT-only 独立生产入口就绪报告

## 裁定摘要

**组件与 CPU 集成：PASS。真实输入的模型无关预检：PASS。真实 Qwen3-8B / 八卡 FSDP 训练：NOT RUN；本报告不构成训练授权。**

交付基于 Task109 commit `f5cf1204a6fb0b1c0c194f2e8c677a64040936e7`，位于独立分支 `codex/task110-sft-only-20261021`。Task110 增加独立合同 `TASK98_SFT_ONLY_CLAIM_V1` 和 claim-gated launcher；旧 `TASK98_SFT_GRPO_ATOMIC_CLAIM_V1` 的语义未扩权。

最终代码提交：`ba7e99a2765b010c44c2e09bd796e1525531067f`。真实输入预检记录绑定该提交；本分支后续若有文档提交，未来执行前必须在最终干净 HEAD 上重新运行 model-free preflight 并据此生成新 claim，不能复用本报告里的旧绑定。

## 实现及授权边界

- 新合同阶段必须严格为 `authorized_stages: ["SFT"]`，`max_attempts=1`、`retry=false`、`resume=false`；完整绑定 40 位源码 commit、13 个 runtime/config 文件 SHA、依赖清单和模块身份、冻结数据及 M0、SFT 科学配置、seed 17、world size 8、唯一绝对 run root。
- 由独立校验器校验新合同和消费标记；不接受旧 Task98 原子 claim。没有有效 claim 时，worker 在模型加载器导入/调用前拒绝。run root、claim、消费标记及日志均采用独占创建，不覆盖既有文件。
- 新 launcher 提供 `preflight`、`dispatch`、`worker`。本轮仅运行 `preflight`；没有创建 claim、run root 或消费标记，没有调用 dispatch/worker。
- Future dispatch 重新核验绑定、claim SHA、8 个独占授权 GPU UUID、设备型号及显存、无既有 compute process、主机可用内存和输出文件系统空间；torchrun `--max-restarts=0`。故障只向本 launcher 创建的进程组发信号，写失败回执并保留日志，不恢复或重试。
- 成功合同只允许终态 `SFT_ONLY_COMPLETE`，提交 adapter 文件树 SHA、8 个 rank 的 34 次 optimizer-step 记录和数据/M0/配置/claim/源码身份。它是未来独立 Merge 的输入，不命名为 M2′；合同不授权 Merge、GRPO、Evaluation。

## CPU 与真实输入证据

固定服务器环境：Python 3.12.14、torch 2.7.0+cu128、Transformers 4.53.0、PEFT 0.15.2、Accelerate 1.8.1；测试使用 `CUDA_VISIBLE_DEVICES=""`。

| 套件 | 结果 |
|---|---:|
| Task98 原回归 | 4/4 PASS |
| Task98-R 回归/集成 | 37/37 PASS |
| Task109 SFT/Merge 执行器回归 | 12/12 PASS |
| Task110 SFT-only | 17/17 PASS |
| 合计 | **70/70 PASS** |

原始服务器日志：[最终固定环境测试日志](evidence/TASK110_FIXED_SERVER_CPU_TESTS_FINAL.log)。真实输入快照：[模型无关预检 JSON](evidence/TASK110_ACTUAL_INPUT_PREFLIGHT_FINAL.json)。两份证据的 SHA256 见同目录 `../SHA256SUMS.txt`。

真实输入核验结果：48 条唯一成功轨迹、265 个 Action 样本、10 个 TRAIN task、26,654 个 action tokens、与 heldout 的任务重叠为 0；加入 7 条零权重 padding 后为 272 行。数据 SHA256 为 `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`，manifest SHA256 为 `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`。

M0（注意：这是 Task83 的 merged-SFT 初始化权重，不是未经训练的原始 Qwen3-8B）核验为 14 个文件、16,397,432,912 bytes；模型树 SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`，receipt SHA256 `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`，config SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`。

使用已安装的真实 Transformers `Trainer.set_initial_training_values` 与 Accelerate `BatchSamplerShard`，基于真实 272 行冻结数据和八进程 rank-0 shard 得到 `train_dataloader_steps=34`、`optimizer_updates_per_epoch=34`、`max_steps=34`、`gradient_accumulation_steps=1`。但使用的是 tiny CPU `Linear` 模型，`model_loads=0`、`forward_calls=0`、`training_forwards=0`、`optimizer_updates=0`、`CUDA initialized=false`。这验证了更新数和接口形状，**不验证 Qwen3-8B 训练、FSDP/NCCL、真实 optimizer apply 或 adapter 导出**。

FSDP 参数映射、torchrun 命令构造、CPU optimizer post-step hook、失败时仅清理本任务进程组均有 CPU 级测试。真实八卡 Trainer/FSDP 与 optimizer hook 的联合运行仍为 **UNKNOWN / NOT VERIFIED**；不要把 CPU hook 测试解释为分布式 apply 证据。

预检记录显示 `claim_created=false`、`run_root_created=false`、`dispatch_called=false`、`live_gpu_resource_check_performed=false`。在服务器 2026-10-21 01:26 UTC 只读快照，`MemAvailable` 约 490 GiB，`/mnt/data/ywj` 可用约 729.9 GB 十进制；8 张 RTX 4090 的报告显存总量为 7×23028 MiB、1×24564 MiB，空闲为 7×22555 MiB、1×24081 MiB。该快照没有独立验证 compute PID 数，也不代表资源所有权或未来启动时的可用状态。dispatch 前仍须重查实时资源并提供 8 个 UUID 的独占使用授权。

## 冻结科学配置与资源预算

沿用 Task98 冻结配置：48 条轨迹 / 265 个 Action 样本；M0 初始化；TRAIN10；seed 17；1 epoch；world size 8；每卡 batch 1；梯度累积 1；实际 Trainer 解析 34 次更新；AdamW (`adamw_torch`)，学习率 `5e-5`；LoRA `r=8, alpha=16, dropout=0`，target modules `q/k/v/o_proj`；BF16；全分片 FSDP auto-wrap，`Qwen3DecoderLayer`，`use_orig_params=true`，activation checkpointing。7 条 padding 的 loss weight 为零。无中间 checkpoint、无完整 HF export，只保留 adapter、tokenizer、receipt、rank logs 与训练日志。

固定门槛：8 张 RTX 4090；每卡总显存至少 22 GiB、启动前空闲至少 20 GiB；compute process 必须为 0；主机 `MemAvailable` 至少 256 GiB；run 输出文件系统至少 32 GiB 可用；独占 UUID 授权必须来自独立执行批准。`torchrun --max-restarts=0`，无 retry/resume。

这些数值是执行器的门槛合同，不是“机器空闲即获授权”。Task110 当前没有 GPU 训练授权。

## 未来命令模板（本轮严禁执行）

只有 Supervisor 另行批准真实 SFT、生成新的独立 claim 并完成最终 HEAD 上的 fresh preflight 后，才可用新 claim 中的绝对路径与获批 UUID 替换占位符。命令展示入口和参数合同，不创建 claim，也不派发：

```bash
PY=/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python
REPO=/mnt/data/ywj/task110_sft_only_20261021/source
CLAIM=/ABSOLUTE/PATH/TO/NEW_SUPERVISOR_APPROVED/TASK98_SFT_ONLY_CLAIM.json
RUN_ROOT=/ABSOLUTE/UNUSED/PATH/TO/NEW_UNIQUE_RUN_ROOT

# 仅在独立授权写明的 8 个 GPU UUID 已核实归属后设置；不得填入任意空闲 GPU。
export CUDA_VISIBLE_DEVICES='<8 supervisor-authorized UUIDs in approved order>'
export TASK98_SFT_ONLY_CLAIM_SHA256="$(sha256sum "$CLAIM" | awk '{print $1}')"

"$PY" "$REPO/handoff/task98r/runtime/task98_sft_only_launcher.py" \
  --mode dispatch \
  --dataset /mnt/data/ywj/task97_expanded_sft_grpo_20261019/preflight_20261019T1500Z/selected_dataset/task97_sft_examples.jsonl \
  --manifest /mnt/data/ywj/task97_expanded_sft_grpo_20261019/preflight_20261019T1500Z/selected_dataset/task97_sft_data_manifest.json \
  --m0 /mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17 \
  --m0-receipt /mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/TASK83_MERGE_RECOVERY_RECEIPT_V2.json \
  --m0-config /mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17/config.json \
  --task86-parent-config /mnt/data/ywj/task86_sft_grpo_20261018/manifests/TASK86_SFT_CONFIG.json \
  --task98-sft-config "$REPO/handoff/task98r/config/task98_sft_config.json" \
  --sft-stage-config "$REPO/handoff/task109/config/task98_sft_stage.json" \
  --claim-path "$CLAIM" --run-root "$RUN_ROOT"
```

本轮没有生成上面的 claim，也没有创建 `RUN_ROOT`。未来执行必须先以最终干净提交重新运行 `--mode preflight`，让 Supervisor 将完整 preflight binding 纳入新 claim；再对最终 claim、GPU UUID、显存、compute PID、内存和目标文件系统重新做同环境门禁。不得直接复制本模板开跑。

## 未验证 / 后续门槛

1. Qwen3-8B 权重真实加载与 tokenizer 路径。
2. 8-rank torchrun、Ray 外部影响（本入口不依赖 Ray）、NCCL/FSDP 全分片、激活检查点与真实梯度同步。
3. FSDP optimizer wrapper 下 post-step audit hook 是否在 8 ranks 各观测到 34 次真实 apply。
4. adapter 保存的真实文件树及从有效 receipt 派生出的后续 Merge 输入。
5. 调度当时的 GPU 独占授权和进程零占用状态。

本轮结论仅为“可交 Supervisor 决定是否单独授权一次 SFT”。SFT-only 成功不会自动授权 Merge、GRPO 或 DEV40；M0 仍须与 raw Qwen3-8B 区分。
