# Task109｜Task98 SFT + Merge 执行器集成报告

## 结论

Task109 的 SFT 与 Merge worker 接口已在独立分支实现，并通过固定服务器 Python 环境的 CPU 验证。**这不是 Qwen3-8B 训练或真实模型合并结果。**生产 dispatch 仍关闭；Task98 整体执行链仍为 `BLOCKED`，本报告不授权创建 claim、加载生产模型、训练、merge 或评估。

工程基线为 Task98-R `54c682575b6aedf1a250a83b90a2055b9c35c96f`，工作分支 `codex/task109-sft-merge-20261020`。改动仅在该分支；没有修改 `main` 或既有模型、训练运行目录。

## 本轮完成

- 新增 `task98_sft_executor.py`：对冻结输入做 fail-closed 身份核验；接入既有 Dataset、Collator、Action-only loss 和 Transformers `Trainer` 子类；提供 LoRA/FSDP worker、训练前实际 Trainer update-plan 校验、逐 rank `optimizer.step()` 计数及最终 adapter/receipt 写入接口。
- 新增 `task98_merge_executor.py`：验证 SFT completion receipt、run-start/claim、M0 身份、adapter 路径和 LoRA 配置；实现 CPU-only PEFT merge 后端、参数差异检查、结构加载检查及独占发布 receipt。该真实 M0 merge 后端没有被调用。
- 更新 Task98 model-free preflight：通过相同的冻结数据/M0/config 校验和 runner dry-run 检查实际输入，不创建输出根目录或 claim。
- 更新执行器清单：SFT、Merge 识别为 `PRESENT_UNPINNED`；GRPO、Evaluation 仍为 `MISSING`。dispatch 常量仍为 `False`。
- 增加 Task109 两阶段配置及合约测试。配置 SHA 绑定 Task98 科学配置，不修改数据规模或训练超参数。

## 冻结身份与科学配置

| 对象 | 核验身份 |
|---|---|
| Task97 数据集 | SHA256 `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6` |
| Task97 数据 manifest | SHA256 `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8` |
| SFT 样本 | 48 条去重成功轨迹、265 个 Action 样本、10 个 TRAIN task、26,654 个 Action token |
| 分布式装载 | 265 个真实样本 + 7 个唯一零权重 padding = 272 行；8 ranks |
| M0 | 14 文件；tree SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` |
| M0 receipt / config | `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402` / `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` |
| Task98 科学配置 | SHA256 `e2112fbae7e452a5def1d534c599903db6cefc02f6a636055dfe6cc5cf01594a` |

配置仍为 1 epoch、8 ranks、每卡 batch 1、gradient accumulation 1、AdamW、LR `5e-5`、seed 17、LoRA `r=8/alpha=16/dropout=0`，目标模块 q/k/v/o；Action-only loss，零权重 padding 不贡献 loss；FSDP `full_shard auto_wrap`，wrap `Qwen3DecoderLayer`。预期更新数按 272 行 / 8 ranks 推得候选 34；真实 worker 还会使用安装的 Transformers Trainer 和实际分片 loader 重新解析并强制要求 34，Task109 未启动八卡 worker 来验证该实际运行时结果。

## 验证证据

固定服务器环境：Python 3.12.14、PyTorch 2.7.0+cu128、Transformers 4.53.0、PEFT 0.15.2、Accelerate 1.8.1。实际 import 路径指向 Task109 独立运行目录中的两个 executor 文件；其 SHA256 与测试日志首部清单一致。

服务器 CPU 测试共 **53/53 PASS**：Task98 batch 回归 4/4、Task98/Task98-R 回归 37/37、Task109 executor 合约 12/12。最终日志见 [固定服务器测试原始日志](evidence/TASK109_FIXED_SERVER_CPU_TESTS_FINAL.log)。Task109 测试使用真实 Transformers `Trainer` API 和 tiny 合成 CPU 模型，做了 1 次合成 optimizer step，并验证零权重行不改变梯度；这不是 Qwen3-8B 或 FSDP 训练。Merge 发布链测试使用 synthetic backend，验证 receipt/独占发布与失败不发布，不是 PEFT 对 M0 的真实 merge。

固定输入 model-free preflight 通过，摘要见 [实际输入 preflight 原始日志](evidence/TASK109_ACTUAL_INPUT_PREFLIGHT_FINAL.log)：48/265/10-task 数据身份、M0 14 文件、config 和 Task86 parent config 均匹配；候选更新数 34。preflight 明确记录 `model_loads=0`、`training_forwards=0`、`optimizer_updates=0`、`merge=0`、`evaluation=0`、`claim_created=false`、`output_root_created=false`、`dispatch_called=false`。服务器复核的 Task109 preflight claim 与 runroot 均不存在。

证据目录保留了两次错误的验证调用：[测试夹具路径未绑定的调用](evidence/TASK109_TEST_HARNESS_MISCONFIGURED_INVOCATION.log)在 Task98 batch suite 的 `setUpClass` 找不到默认 fixture，实际运行 0 个测试；[SFT config 参数路径错误的调用](evidence/TASK109_PREFLIGHT_MISCONFIGURED_INVOCATION.log)因命令行将 config 指向不存在的 `runtime/config` 而 fail-closed。它们是调用参数错误，不是 executor 失败；随后使用冻结 Task97 数据/manifest、Task86 runner 和正确 config 路径完成了上述最终 53 项测试及 preflight。失败调用没有创建 claim 或 runroot。

本机 Python 3.14 回归为 11 项通过、1 项因缺少 torch/Transformers 而跳过；语法编译和 `git diff --check` 通过。结论以固定服务器 CPU 测试为主要测试证据。

## SHA256 与变更边界

最终源码/配置/报告/日志摘要列于同目录 `SHA256SUMS.txt`。运行时代码 SHA256 另见 `RUNTIME_SHA256SUMS.txt`。

Task98 worker、receipt 和 claim helper 只接受外部创建并与绑定一致的 claim；不会自行创建 claim。请注意，现存 Task98 claim schema 的阶段是原子 `SFT → M2′ merge → GRPO`，而 Task109 本轮并未授权进入 GRPO。未来若只授权 SFT+Merge，Supervisor 必须在真实执行前明确该 claim 合同如何限定阶段；本实现没有自行更改 claim schema。
