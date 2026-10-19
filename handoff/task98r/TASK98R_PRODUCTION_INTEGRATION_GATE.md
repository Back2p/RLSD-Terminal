# Task98-R：生产入口集成门禁报告

**最新裁定：`COMPONENT_LEVEL_ONLY / TRAINING_AND_EVALUATION_NO_GO`。** 2026-10-20 的三轮窄修复已将 DEV40 磁盘预算、目标输出文件系统、M0 实际文件身份、持久化 preflight、前序 GRPO/模型身份和 `EVAL_READY` 转换设为 fail-closed；服务器 CPU 回归 **33/33 PASS**。Task98-R 仍是组件级接口验证，不是完整生产 SFT→merge→GRPO→DEV40 执行链。CLI 仍只有 `preflight`/`qualify`，没有训练或评估 dispatch。**本报告不授权 claim、模型加载、训练、merge、GRPO 或评估。**

此前已验收的 Dataset、分片、Collator、真实 Transformers `Trainer` 数据加载器及候选 Action-only loss CPU 证据继续保留；本轮没有重复或推翻这些成果。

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

评估适配器绑定冻结 DEV40 manifest（40 个唯一 slot、10 个任务；SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`）、冻结 evaluator core（`bc0c990c...ad9bb272`）与 Task86 adapter（`76931fd5...a2cdf2`）。AST 核验区分 core 源码中的 1,100,000,000,000-byte 常量与 Task86 adapter 在 `run_base()` 前设置的实际 effective guard：64 GiB = **68,719,476,736 bytes**。

**2026-10-20 预算门禁修复：**预计导出预算固定为 `32,794,865,824` bytes，reserve 固定为 `137,438,953,472` bytes；builder 和 persisted-record validator 都拒绝较小值、类型错误、缺失值和布尔值。验证器还要求 schema/DEV40 计数/零模型计数完全匹配，检查投影公式，并拒绝未来或超过 1800 秒的时间戳。验证时以 no-follow 方式读取同一个普通文件字节流并计算 SHA256；当前可用空间必须重新读取且满足 `64 GiB guard + fixed export + fixed reserve`。

**本轮目标文件系统修复：**预检现在要求显式给出未来 DEV40 的 `evaluation_output_root`，该目录必须尚不存在；适配器规范化目标路径，记录最近现存父目录、`st_dev` 和可用时的 `statvfs.f_fsid`，并直接在该目标文件系统测量可用空间。构建评估计划与 `EVAL_READY` 都必须使用完全相同的规范化输出根和文件系统身份，并在同一目标上重新测量；API 不再接受调用方另传一个“更宽裕”的 `filesystem_path` 或 `free_bytes`。旧的 `task98_eval_resource_preflight_v1` 快照保留为历史材料，但新 v2 验证器会拒绝它。

评估计划升级为 v2，并绑定模型角色/目录/权重树/配置/模型回执摘要、前序 GRPO 回执摘要、DEV40 与 evaluator 身份、持久化 preflight 以及目标文件系统。`EVAL_READY` 必须收到前序 GRPO 回执和完整评估计划，验证 GRPO 完成状态、精确 5 次更新/80 条 rollout、M2′ initializer 链、GRPO final 文件树与配置，并校验计划摘要及其模型身份；计划中的 optimizer/generation 必须为零且 dispatch 仍为 false。该适配器仍只生成/验证计划，不 dispatch。SHA256 是本地完整性和绑定证据，不是数字签名；有权重写全部本地回执的主体仍可伪造整体证据，本轮不声称解决签名身份认证。

**本轮 M0 身份补强：**当计划角色为 `M0` 时，必须显式绑定绝对、规范化的 `model_root`、真实 receipt 文件路径和模型内 `config.json` 路径。计划生成及 `EVAL_READY` 均调用 `verify_m0_tree()`，重新核对冻结 receipt SHA、receipt 声明的 `final_path`、14 个文件的路径/大小/逐文件 SHA、冻结 tree SHA，以及配置文件必须属于该目录且配置 SHA 正确。计划保存 receipt/config 路径；单独提供三个冻结 SHA 已不够。M2′ 与 GRPO final 继续通过其既有 GRPO predecessor/最终模型树合同校验，不接受 M0 专用路径字段。

最终预检：可用 `747,531,776,000` bytes；预留 `137,438,953,472` bytes；预计保留两个完整模型导出 `32,794,865,824` bytes；投影剩余 `577,297,956,704` bytes；effective guard `68,719,476,736` bytes。此为本次资格快照，不可替代未来运行前刷新。

## 5. 测试及服务器快照

以下是 `549733b7` 首次 Task98-R 提交时的历史快照；后续修订测试结果见第 8、9、11 节。

- 新 Task98-R 集成测试：**16/16 PASS**，16.367 s，使用实际 Task86 overlay；日志 SHA256 `dc4ac0de881a2cd1d2ea3649a45707aa632632a3c52e5cb36d688d14e7e68bdf`。
- 原 Task98 CPU 回归：**4/4 PASS**，1.806 s，同一 pinned 环境；日志见 evidence 目录。
- 合计：**20/20 CPU 测试 PASS**。首次调用因未设置冻结数据路径导致 0 项运行；显式绑定数据/manifest 后成功。旧测试首次调用因隔离服务器目录未放入旧测试源而 0 项运行；仅复制该测试源到本 Task98-R 隔离资格目录后通过。两者均未触发模型调用。
- 最终 GPU 快照：8 张 RTX 4090 均为 0 MiB；GPU 7 显示 1% 利用率但 compute-app 列表为空；未发现 Task98R/Task97 trainer/Task86 SFT/torchrun 进程。这里是资源瞬时快照，不构成训练授权或对 GPU 所有权的额外判断。
- 磁盘可用 `747,531,743,232` bytes；`MemAvailable=514,261,780 kB`；Task98R `runs/` 与 `claims/` 均不存在。

## 6. 生产执行范围：组件级，不是端到端生产链

当前候选仍只有 model-free `preflight` 与 `qualify` CLI。没有单一生产入口实际串起 M0/tokenizer 初始化、LoRA/FSDP 配置、Trainer 训练、adapter 导出、M2′ merge、GRPO 初始化及 DEV40 evaluator。既有测试验证了组件间的数据/loss/receipt 合同；合成模型 forward/backward 不等于生产执行路径。**因此本交付明确限定为组件级接口验证；生产 SFT→GRPO 执行链接线尚未交付，不能标记为已接通或可授权。**

## 7. 未验证项与裁决边界

1. 未加载真实 Qwen3-8B，也未验证 tokenizer/生产模型实际训练行为、LoRA adapter 产出、merge 权重连续性或最终 GRPO 参数身份。
2. 未执行真实 optimizer step；测试中的 backward 是小型 CPU 模型梯度检查。没有真实 FSDP/NCCL、多进程 all-reduce 或跨 rank loss 数值证据。
3. 未执行 Ray SFT/GRPO worker、generation、真实环境交互或 DEV evaluator。Task86 既有 Ray 可见性 smoke 仅证明此前环境中的 GPU 可见性，不等于本 Task98R 训练路径成功。
4. 真实 M2′ receipt 和 GRPO 初始化只能在未来真实产物出现后验证；本轮仅测试身份拒绝/接续契约。
5. 评估资源 preflight 是当前快照；实际评估仍需重新检查磁盘并验证新模型 receipt。
6. CLI 目前只暴露 `preflight`/`qualify` 模式，没有训练/评估模式。此状态按组件级交付如实报告，不将其描述为完整生产链路。
7. persisted preflight/plan/receipt SHA256 不是签名；生产部署如需防御有权改写全部本地证据的主体，仍需独立的受保护签名/授权来源设计。本轮关闭了已审查的预算降低、目标文件系统错绑、计划/回执不一致、过期和实时磁盘不足路径，但不提供防篡改签名身份。

## 8. 2026-10-20 预算门禁修复回归（历史）

在 `lh4090-node031` 的冻结 Python 3.12.14 / PyTorch 2.7.0+cu128 / Transformers 4.53.0 环境，设置 `CUDA_VISIBLE_DEVICES=""`，修订后的 Task98-R 集成文件 **21/21 PASS**，原 Task98 batch regression **4/4 PASS**，合计 **25/25 PASS**。这些测试覆盖预算篡改、错误字段/时间、preflight 过期、实时磁盘不足、文件摘要错配和旧 EVAL_READY 缺字段等。当时报告中的 v1 preflight 与本节结果保留为历史记录；目标文件系统与前序回执缺口由第 10 节的新测试补齐。

## 9. 2026-10-20 目标文件系统及 GRPO 回执修复回归

将候选源码与冻结数据副本复制到服务器独立临时目录 `/tmp/task98r-review-fs-grpo-20261020`；传输后对四个修改源码/测试文件及数据/manifest 的 SHA256 与本地逐项相同。使用 `lh4090-node031` 的 Python 3.12.14、PyTorch 2.7.0+cu128、Transformers 4.53.0，两个测试命令均设置 `CUDA_VISIBLE_DEVICES=""`。

- Task98-R 集成测试：**23/23 PASS**（最终复跑 17.170 秒）。
- 原 Task98 batch regression：**4/4 PASS**（最终复跑 1.765 秒）。
- 合计：**27/27 PASS**（最终复跑 18.935 秒；仅 CPU 测试，含少量合成模型 CPU forward/backward）。

新增负向覆盖包括：目标磁盘空间不足时，即使备用目录空间充足仍拒绝；输出根不一致和同路径设备 ID 变化拒绝；无 GRPO 前序回执、伪造状态/更新数、前序摘要不一致、模型树身份不匹配、评估计划摘要/dispatch 状态篡改均拒绝。计划同时绑定规范化输出根、文件系统身份、完整 DEV40/evaluator 身份、模型身份和前序 GRPO 回执摘要。首次原 Task98 regression 调用因隔离目录未把 Task98 runtime 加入 `PYTHONPATH` 而在测试收集前报模块导入错误；显式设置 `PYTHONPATH` 后重跑并通过 4/4，该首次调用没有执行测试或模型代码。

本轮未加载生产模型、未启用 GPU、未生成 rollout、未执行生产 optimizer/merge/训练/评估，未创建 claim 或 Task98 运行根。测试使用合成小模型和合成模型目录，仅用于 CPU 接口/身份合同回归。预检回执与阶段 SHA 仍是完整性绑定而非数字签名。

**最终状态：P0 门禁修复 CPU 验收通过；P1 仍明确为组件级而非生产端到端；Task98 训练/评估继续 `NO_GO / NOT AUTHORIZED`。** 等当前网页端 Supervisor 审查本次修复 commit 后，再决定是否需要另行授权；本分支不会自行创建或消费 claim。

## 10. 文件与 SHA256

完整清单见同目录 `SHA256SUMS.txt`。关键源码 SHA256：

| 文件 | SHA256 |
|---|---|
| `config/task98_sft_config.json` | `e2112fbae7e452a5def1d534c599903db6cefc02f6a636055dfe6cc5cf01594a` |
| `runtime/task98_entrypoint.py` | `91fc98c18a41414f88d30408cdd3099a1ae259a42c479acb8229c472fc93a86f` |
| `runtime/task98_sft_runtime.py` | `358c3105f9a85d6d29faa7f962f46745aba3e01f1110e4448095d7d836871e12` |
| `runtime/task98_provenance.py` | `880ee6723861b94ab0fa063db526b04cb3df53e93977ca7c97f6f63f460f289c` |
| `runtime/task98_orchestrator.py` | `182086657a207d20fc8144898b5ea807ce13e2fb6f2f17f4cbe04d6c6e9706cf` |
| `runtime/task98_eval_adapter.py` | `ad0c3ac5509eaddb94cc30a8621dea7dfa020161b705a5d1ac806da1c20c3d6a` |
| `tests/test_task98r_production_integration.py` | `4ce80925968c49f945393b9a9f0e610ee198521ec2d2e30c8b326d12d212c9d4` |

## 11. 2026-10-20 M0 评估身份绑定修复

最新只读复测证据见 `evidence/TASK98R_M0_MODEL_IDENTITY_TEST_RESULTS.md`。M0 评估绑定现在必须提供实际冻结模型目录、冻结 merge receipt 和目录内 `config.json`；`build_evaluation_plan()` 将规范化 receipt/config 路径写入计划，计划校验与 `EVAL_READY` 再次调用 `verify_m0_tree()`。该验证重新核对 receipt SHA、receipt 的 `final_path`、14 个文件的路径/大小/SHA、tree SHA 与 config SHA。不存在目录、替换权重、错绑 config 或 receipt 均有负向测试。M2′ 与 GRPO final 的绑定路径不变。

在 `lh4090-node031` 固定 Python 3.12.14 环境中，最终归档复跑的 Task98-R **29/29 PASS（42.630 s）**，原 Task98 回归 **4/4 PASS（1.772 s）**，合计 **33/33 PASS（44.402 s）**；`CUDA_VISIBLE_DEVICES` 为空。完整 verbose stdout 分别归档于 `evidence/unittest-task98r-final-m0-20261020.log` 和 `evidence/unittest-task98-base-final-m0-20261020.log`。旧 `unittest-overlay-final.log` 是 16 项历史快照，不代表本次 29 项结果。新增实际 M0 测试只读取冻结导出并验证 14/14 文件身份，没有加载模型。当前候选 SHA 见第 10 节及 `SHA256SUMS.txt`。

有一次早期测试装配运行因合成 GRPO receipt 构造时继承了合成 M0 的 monkeypatch 而报错；修正为仅隔离该测试中与路径无关的 GRPO receipt 验证后，最终完整复测 29/29 与 4/4 均通过。该测试夹具问题没有触发生产模型路径、GPU 或 claim。

**裁决不变：**此修复补齐 M0 文件身份门禁，不交付完整生产 SFT→merge→GRPO→DEV40 runner。`NO_GO / NOT AUTHORIZED` 继续适用；没有创建 claim、加载生产模型、训练、merge、GRPO 或评估。
