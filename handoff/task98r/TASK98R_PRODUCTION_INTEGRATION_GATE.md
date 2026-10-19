# Task98-R：生产入口集成门禁报告

**结论：`MODEL_FREE_INTEGRATION_REVIEW_READY`。** 冻结数据进入候选 Task98 SFT Dataset、分布式分片、Collator、真实 Transformers `Trainer` 数据加载器及候选 Action-only loss 的 CPU 集成路径已验证；M0、M2′ provenance、GRPO 初始化契约、单 claim 编排与 DEV40 资源适配器也已完成 model-free 核验。**这不是训练 GO，也不是 GPU 授权。** Task98-R 的训练与评估入口仍未启动，最终是否满足 Supervisor 的生产接线标准由其审查决定。

本轮未加载真实 Qwen3-8B/生产 checkpoint，也未执行生产模型 forward、SFT、merge、GRPO、generation、optimizer step、endpoint evaluation、claim 创建或 dispatch。CPU 集成测试确实用小型合成模型执行了测试用 forward/backward，以核验 loss 和 padding 梯度；不涉及生产模型或训练运行。没有创建 Task98 `runs/`、claim 或输出根。Task85 不涉及本任务。

## 1. 运行时与源码身份

| 项目 | 核验值 |
|---|---|
| 起始代码 | `92c38d00b183b8461ab85e733c85488324c34369`（Task98 原始 pre-claim NO_GO） |
| 独立分支 | `codex/task98r-production-integration-20261019`，从上述 SHA 起建；未改 `main` |
| 服务器 | `lh4090-node031`，最终只读快照 `2026-10-19T16:24:38+00:00` |
| Python / PyTorch | `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`；Python 3.12.14；PyTorch 2.7.0+cu128 |
| Transformers | 4.53.0；实际导入 Task86 Recovery03 overlay：`.../runtime/recovery03/python_overlay/transformers/trainer.py`；SHA256 `5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88` |
| Task86 父 SFT 配置 | SHA256 `e61655bab27d965cccdcf5d598c74008279948c711a782b5db72d5b748bc194b` |
| Task98 SFT 配置 | SHA256 `e2112fbae7e452a5def1d534c599903db6cefc02f6a636055dfe6cc5cf01594a` |

这次 16 项新测试和 4 项 Task98 原回归都在上述 Python 与 overlay 环境下运行。新测试还直接通过 `transformers.Trainer`、其实际 `get_train_dataloader()` 和安装版 `set_initial_training_values()` 检查 Trainer 接口，而非用自制 Trainer 替代。

## 2. 扩展 SFT 数据与真实 Trainer CPU 路径

冻结 Task97 数据集 SHA256 为 `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`，manifest SHA256 为 `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`。服务器实际预检记录了 **265 个 Action 样本、48 条唯一成功轨迹、10 个训练任务、26,654 个 Action token、DEV task overlap=0**。候选数据构造为 272 行：265 个正权重行加 7 个唯一零权重 padding 行；8 路分片的每个 rank 为 34 行。

`task98_sft_runtime.py` 中 Dataset → Collator → Trainer `compute_loss` 会持续携带 `sample_weight`、padding 标记与 example ID。CPU 测试覆盖实际 Transformers Trainer 数据加载器；在小型测试模型上运行候选损失的 forward/backward 时，7 个 padding 行权重为 0，梯度贡献为 0；正样本有有限 loss 和非零梯度。8 个 Accelerate `BatchSamplerShard` rank 的测试验证所有 265 个正样本各出现一次，且每个 global step 至少有一个活动样本。

Task98 配置沿用 Task86 的科学字段：1 epoch、world size 8、per-device batch 1、gradient accumulation 1、AdamW、LR `5e-5`、constant scheduler、BF16、LoRA r8/alpha16、原 FSDP 配置。差异仅为冻结的新数据身份、行数/Action token 数/7 行 padding，以及从真实 Trainer loader 和 gradient accumulation **推导更新数**。按当前实际 Trainer/Accelerate 解析结果预期 34 次 update；这是计划值，不是训练收据或已经发生的 optimizer update。

**证据边界：** Dataset 标签与 `action_loss_mask` 被逐位置校验；其 Action/Observation 语义沿用 Task97 已认证数据合同。本轮没有重新从原始多轮对话重建消息区域，因而不声称独立重验了 Observation 排除。零权重梯度测试用了真实 Trainer/Collator/loss 代码和小型 CPU 模型，不等价于 Qwen3-8B、FSDP 或多进程真实梯度。

## 3. M0 → SFT → M2′ → GRPO 身份与 one-shot 边界

M0 的真实目录完成 14/14 文件核验：文件树 SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`，receipt SHA256 `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`，config SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`，大小 16,397,432,912 bytes。

候选 provenance 代码要求未来 SFT receipt 绑定冻结 M0、Task98 config/data；merge receipt 再绑定 SFT receipt 和合并后 M2′ 完整文件树/config。GRPO initializer 只接受此 M2′ receipt，并重新核验盘上文件清单及配置；旧 M2、M0、M3、缺失/错误 receipt 会被拒绝。**相关拒绝路径通过合成 receipt/fixture 验证；真实 M2′ 尚不存在，本轮未 merge 或加载模型。**

编排状态机要求 `PREFLIGHT → SFT_COMPLETE → M2_PRIME_MERGED → GRPO_COMPLETE → EVAL_READY`，禁止跳过阶段。未来单一 claim 覆盖整个 SFT→merge→GRPO 链；创建函数要求新的显式训练授权、最终 all-gates receipt、claim/output 根缺失且各模型计数为零，并使用独占创建/fsync。当前 dry-run 不调用该函数，`dispatch()` 明确拒绝调用。实测记录：claim_created=false、dispatch_called=false、model_loads/training_forwards/generation/optimizer_updates/merge/evaluation 全为 0，output_root_created=false。

## 4. 固定 DEV40 及磁盘门禁

评估适配器绑定冻结 DEV40 manifest（40 个唯一 slot、10 个任务；SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`）、冻结 evaluator core（`bc0c990c...ad9bb272`）与 Task86 adapter（`76931fd5...a2cdf2`）。AST 核验区分 core 源码中的 1,100,000,000,000-byte 常量与 Task86 adapter 在 `run_base()` 前设置的实际 effective guard：64 GiB = **68,719,476,736 bytes**。resource preflight 持久化并回读，绑定模型角色未来 receipt、DEV40/evaluator 哈希、当前可用空间、预计导出空间及 reserve；评估计划只生成计划，不 dispatch。

最终预检：可用 `747,531,776,000` bytes；预留 `137,438,953,472` bytes；预计保留两个完整模型导出 `32,794,865,824` bytes；投影剩余 `577,297,956,704` bytes；effective guard `68,719,476,736` bytes。此为本次资格快照，不可替代未来运行前刷新。

## 5. 测试及服务器快照

- 新 Task98-R 集成测试：**16/16 PASS**，16.367 s，使用实际 Task86 overlay；日志 SHA256 `dc4ac0de881a2cd1d2ea3649a45707aa632632a3c52e5cb36d688d14e7e68bdf`。
- 原 Task98 CPU 回归：**4/4 PASS**，1.806 s，同一 pinned 环境；日志见 evidence 目录。
- 合计：**20/20 CPU 测试 PASS**。首次调用因未设置冻结数据路径导致 0 项运行；显式绑定数据/manifest 后成功。旧测试首次调用因隔离服务器目录未放入旧测试源而 0 项运行；仅复制该测试源到本 Task98-R 隔离资格目录后通过。两者均未触发模型调用。
- 最终 GPU 快照：8 张 RTX 4090 均为 0 MiB；GPU 7 显示 1% 利用率但 compute-app 列表为空；未发现 Task98R/Task97 trainer/Task86 SFT/torchrun 进程。这里是资源瞬时快照，不构成训练授权或对 GPU 所有权的额外判断。
- 磁盘可用 `747,531,743,232` bytes；`MemAvailable=514,261,780 kB`；Task98R `runs/` 与 `claims/` 均不存在。

## 6. 未验证项与裁决边界

1. 未加载真实 Qwen3-8B，也未验证 tokenizer/生产模型实际训练行为、LoRA adapter 产出、merge 权重连续性或最终 GRPO 参数身份。
2. 未执行真实 optimizer step；测试中的 backward 是小型 CPU 模型梯度检查。没有真实 FSDP/NCCL、多进程 all-reduce 或跨 rank loss 数值证据。
3. 未执行 Ray SFT/GRPO worker、generation、真实环境交互或 DEV evaluator。Task86 既有 Ray 可见性 smoke 仅证明此前环境中的 GPU 可见性，不等于本 Task98R 训练路径成功。
4. 真实 M2′ receipt 和 GRPO 初始化只能在未来真实产物出现后验证；本轮仅测试身份拒绝/接续契约。
5. 评估资源 preflight 是当前快照；实际评估仍需重新检查磁盘并验证新模型 receipt。
6. CLI 目前只暴露 `preflight`/`qualify` 模式，没有可在本任务中调用的训练/评估模式；这是有意的安全边界。当前代码集成及 CPU 测试可以交 Supervisor 审查，但不得据此自行启动 Task98。

**最终状态：CPU-only 集成材料已提交待审；训练与评估仍为 NO-GO / NOT AUTHORIZED。** 下一步由当前网页端 Supervisor 审查本分支和上述边界，若认可，另行决定是否授权新的 Task98 运行；不得复用或隐式创建 claim。

## 7. 文件与 SHA256

完整清单见同目录 `SHA256SUMS.txt`。关键源码 SHA256：

| 文件 | SHA256 |
|---|---|
| `config/task98_sft_config.json` | `e2112fbae7e452a5def1d534c599903db6cefc02f6a636055dfe6cc5cf01594a` |
| `runtime/task98_entrypoint.py` | `91fc98c18a41414f88d30408cdd3099a1ae259a42c479acb8229c472fc93a86f` |
| `runtime/task98_sft_runtime.py` | `358c3105f9a85d6d29faa7f962f46745aba3e01f1110e4448095d7d836871e12` |
| `runtime/task98_provenance.py` | `3329b90948c9d842caa5021a15accfb199415cd726acda8e6bab45a60e94fa7e` |
| `runtime/task98_orchestrator.py` | `1e2b93de896011bf13542d434bea5b0c74d313d29f9d6e9df14f1bc1d8430d18` |
| `runtime/task98_eval_adapter.py` | `67759d01a408bd829f9e9de5fc7810e0942964ddbf4992be85e4661fc70cbbd8` |
| `tests/test_task98r_production_integration.py` | `8461dc63f28309d30bb6f8dac7fc7c0f5a6e3d11fe4166a36f1f815a2c321e5e` |
