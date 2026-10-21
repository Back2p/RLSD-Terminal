# Task116 — Task115 Adapter 离线审计

**裁决：`ARTIFACT_CANDIDATE_VERIFIED`**

**Task115 状态不变：`FAILED / ONE_SHOT_CONSUMED`**

## 范围与边界

本审计只读检查服务器上的 Task115 claim、运行标记、日志与 Adapter；模型兼容性检查使用固定服务器 Python、CPU 和离线缓存。未改动 Task115 原始目录；没有创建或补写 Task115 completion receipt；没有运行 forward、merge、generate、evaluation、训练、API 或 GPU 工作。Task115 仍没有原始 `SFT_ONLY_COMPLETE` receipt。

审计目标目录：`/mnt/data/ywj/task115_sft_only_20261021/attempt_01/run/`。冻结代码基线为 `18cd6b7a3053c699c9e78e38ddd374044324c696`，Task115 closeout 为 `a8536c7dbc2a9e926a793be96eca5fcfd44e4a6c`。

## 不可变现场与身份

| 对象 | 实际检查 | 结果 |
|---|---|---|
| Claim | 存在；SHA256 `a1a58ff2c0b2c8c541ec21ebb51489a08a979a87fccaaf8a850fa17e7c35954b` | 匹配封存记录 |
| 消费标记 | 存在；SHA256 `7b0f3b0a7286f63fa91ede64fb01066383889ffeddde2b4faa0893f5bff3780b` | claim 已消费 |
| Run-start | 存在；SHA256 `502ba9af817155472c19a669f5c232532077e4e6c80ad9973ff9d4acf558a4e4` | 匹配封存记录 |
| Failure receipt | 存在；SHA256 `ae2395f2d89ffed4165f983542248406bcd54a6ad34f613e683081ad2e4196ef` | 匹配封存记录 |
| 原始 completion receipt | 不存在 | 未补造，Task115 不得升级为成功 |
| Adapter 文件树 | 11 个文件，46,603,507 bytes；SHA256 `7588c5f71f47f186aef538cbe20b52d0eba2cde0ee4df44222e050631440733b` | 独立重算并匹配封存清单 |
| `adapter_model.safetensors` | SHA256 `aa397321f813d8b332b86d0ccb87bb307f5d58cef2267a7880286608634678c6` | 独立重算并匹配封存清单 |

冻结 M0 也重新核验了其 14 个文件及 receipt：文件树 SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`，receipt SHA256 `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`，`config.json` SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`；14 个文件的大小和摘要均与冻结 receipt 一致。

逐文件库存及摘要保存在 [`TASK116_ADAPTER_CPU_AUDIT.log`](evidence/TASK116_ADAPTER_CPU_AUDIT.log)。审计后再次核验，Adapter 树及 Task115 claim/run-start/failure 标记未变化，completion receipt 仍缺失。

## Adapter 实质检查

| 检查 | 结果 | 解释 |
|---|---|---|
| Safetensors tensor inventory | 288 个 tensor，36 层 × 4 个目标模块 × A/B | 数量与 Qwen3 8B、LoRA 配置结构相符 |
| 数值 | 全部非空、有限，Float32；共 7,667,712 个元素；无全零 tensor | 检出非零参数变化迹象；不单独证明每个参数都正确训练 |
| GQA 形状 | Q/O 的 B 输出维度为 4096；K/V 的 B 输出维度为 1024；A 输入维度为 4096，rank 为 8 | 与 Qwen3 分组查询注意力结构一致；不能把 K/V 的 1024 误判为损坏 |
| Adapter 配置 | r=8、alpha=16，targets 为 q/k/v/o projection，base path 指向冻结 M0 | 通过静态身份与配置检查 |
| Tokenizer | 词表大小 151,669；词表、特殊 token map、PAD/EOS ID 与 M0 相同 | CPU 本地读取通过 |
| CPU 装载 | `Qwen3ForCausalLM` + `PeftModelForCausalLM` 成功装载；全部留在 CPU | 仅证明结构兼容和可装载；没有 forward、merge 或能力验证 |

原始 CPU 审计明确记录 `CUDA_VISIBLE_DEVICES` 为空、Transformers/HF 离线模式及未调用 forward、merge、generate、evaluation。完整摘要在 [`TASK116_ADAPTER_CPU_AUDIT.log`](evidence/TASK116_ADAPTER_CPU_AUDIT.log)。

## 训练过程证据与失败定位

Task115 closeout 中的训练记录报告 `global_step=34`、`epoch=1`、最终 `train_loss=0.0811995024628499`，训练日志中的指标有限；rank 0 在 Adapter 保存后进入 completion receipt 校验并因缺少 `grpo` 字段失败。冻结源码的控制流是在 Adapter 保存前安装 optimizer post-step hook、运行训练、检查 `global_step`、跨 rank 汇总并断言每个 rank 的计数为 34，然后进入保存与回执验证。Task115 的八份 pre-forward 诊断均为 READY，记录 world size 8、FSDP v1、正确的 Task114 Trainer overlay SHA 和模型包装引用检查通过。

必须保留证据边界：最终 completion receipt 未生成，因此**没有持久化的最终各 rank optimizer apply 计数回执**。代码路径、日志和达到回执校验阶段的证据支持训练确已完成 34 个 Trainer global step，并通过当时的跨 rank 硬断言；不能把这替代为一份独立保存、可再次审计的 `8 × 34` 最终计数表，也不能把它表述成 Task115 合同验收成功。

失败根因是确定的回执字段不匹配：旧 `_save_sft_artifact_and_receipt()` 写入 `generation_requests: 0`、`merge: 0`、`evaluation: 0`，却漏写 `grpo: 0`；completion validator 要求 `grpo == 0`，缺字段读取为 `None`，因此 rank 0 抛出 `Task98 SFT-only completion receipt mismatch: grpo`。其他 rank 随后等待 rank 0 所在的最终 collective，约 600 秒后发生 NCCL watchdog 超时。这些 NCCL 超时是发布失败后的次生现象，不是 Adapter 文件损坏的证据。

Task115 训练报告给出的 GPU 训练记录不是本次后验 CPU Adapter 核验的能力结果。没有 Merge 或任何任务评估，因此不产生 SFT 效果结论。

## 最终裁决及下游边界

现有证据满足候选产物裁决：Adapter 文件身份与冻结清单一致，张量 inventory、数值、LoRA 配置、Tokenizer 和 CPU M0+Adapter 装载检查通过。因此本次结论为 `ARTIFACT_CANDIDATE_VERIFIED`。

这不是 Task115 的成功回执，也不把 Adapter 命名为 M2′。它只是一份可供 Supervisor 单独审查的 post-hoc 候选产物。**本报告不授权 Merge、GRPO、DEV40 或其他评估**；下游若获批，必须使用新的独立流程和明确接受该 post-hoc 产物的身份合同，不得让旧校验器误认为 Task115 曾成功完成。
