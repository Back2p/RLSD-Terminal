# Task84：GRPO 核心训练闭环验证准备

> **R1审查补充：** 本说明中的原始 Task84 准备结果是 R0 快照；Task84-R1 的已发现缺陷、修复边界、最新 51 项 CPU 测试与 UNKNOWN 项见同目录 `TASK84_R1_CLOSEOUT.md`。R1 不等于生产认证，也未获 GPU 执行授权。

## 状态与边界

本交付只在独立目录 `/tmp/RLSD-Terminal-task84-worktree-20261017/task84/` 中制作。没有改原 checkout、Task83 运行目录或服务器资产；没有加载模型、初始化真实 Torch/Ray/vLLM、调用 CUDA、rollout、训练或评估。CPU 测试以本机 Python 3.12.13 执行：**44/44 PASS**；候选 Python 源码通过无写入语法编译。SkyRL API 接线测试执行候选中的真实方法体，但以 fake Tensor/Ray/engine 对象隔离，不等于真实框架集成测试。Task83 服务器冻结 Python 为 3.12.14；尚未在服务器环境执行测试。因此这是一份待 Supervisor 审查的 instrumentation candidate，不是已认证生产补丁。

## 基线与已核实配置

基线取 Task83 V2 已成功运行的隔离源码快照，不取当前可能变化的仓库代码：`outputs/2026-10-17_sft_initialized_grpo/source/skyrl-source-v2-casefold/skyrl-train/skyrl_train/`。Task83 V2 closeout 记录运行主机 `lh4090-node031`、Python 3.12.14、导入的 `workers/worker.py` SHA256 `98211acddace41765181a274569823d3d92214fb8daa94b9bb7acbb99dd64da4`；本地只读源码副本与该 V2 运行 bundle 对齐。运行身份为 Qwen3-8B merged-SFT 初始化、seed 17、冻结 N20、H8；GRPO 5 次 outer update、80 条 fresh rollout、490 次 generation request、0 critic/teacher/endpoint。5 次完成耗时 52:09；最终 HF export 为 32,778,912,366 bytes。旧 run 没有逐 update checkpoint，也没有逐 token 的 behavior/old/current/reference logprob 闭环记录。

Task83 V2 preflight 冻结的关键值：temperature 0.7、top-p 0.95、每轮生成上限 4096、最大上下文 36,608；vLLM TP=4、policy SP=2；policy LR=1e-6、Adam betas=(0.9,0.999)、weight decay=0.01、max grad norm=1.0；KL loss coef=0.001、token-mean reduction；每 update 4 tasks × 4 rollouts=16 rows，microbatch=1，配置推导每 DP shard 8 rows/8 microbatches、accumulation=8 后进行一次 global optimizer step。资源预检要求 8 张 RTX 4090；这是配置/既有成功运行证据，不代表本次 GPU 当前空闲或当前可运行。

## 静态路径审查与诊断设计

1. **采样上下文与训练序列。** V2 `skyrl_gym_generator.py` 每轮把实际 `chat_history` 交给 inference client，拿到文本后执行环境动作，再把 assistant action 和 observation 加回历史；训练 response 则由 Qwen3 custom chat template 对整段历史重新编码并生成 assistant mask。原 VLLM adapter 的 `_postprocess_outputs()` 只保留文本和 finish reason，丢弃 `resp.token_ids`；训练端因此会对文本重新编码。静态代码能确认两条路径不同，不能据此断言 token 已经不一致。候选诊断记录每个 rollout UID/turn 的实际 VLLM prompt IDs、返回 token IDs（若 backend 暴露）、文本、动作/后处理动作、observation、训练序列 IDs 和 mask，并逐轮比较“采样 prompt”与“训练 prompt + 前序 response”。任一差异明确记为 mismatch，不自动修补。

2. **token logprob / PPO 对齐。** V2 `models.py` 将 logits 除以 temperature 后以完整 softmax 计算训练 logprob，再按 causal shift 切出 response action 区间；`PolicyLoss` 以 `exp(current−old)` 构造 ratio，并用 `loss_mask` 做 masked reduction。temperature=0.7、top-p=0.95 的生成策略是 nucleus-truncated 分布；当前训练评分路径没有 top-p 截断。因此这是可从代码确认的“行为采样分布 vs PPO 评分分布”定义差异，不能仅凭它判为错误：它是否符合本实验预期需要 Supervisor/算法约定确认。候选日志分别记录 sampled ID、training ID、loss/response mask、old/current/reference logprob、如果 VLLM 本来就返回则记录 behavior logprob，以及 raw/effective ratio、clip 区间/分支。候选不请求额外 VLLM logprob、不改温度或 top-p。

3. **sample packing 边界。** V2 `models.py` 的注释明确指出 packed 序列 `roll` 会产生“前一样本末 token → 后一样本首 token”的跨边界评分槽位；action logprob 后续按 response 区间切片，最终仍需核对该槽位是否会进入 loss。CPU 合成边界测试显示：在测试的 padded response 布局中，该槽位位于 padding response slot 且 loss mask 为 0；这不是对实际 FA2/Ulysses、SP2 张量路径的证明，也不声称已发现生产泄漏。候选 instrumentation 给 metadata 加入逐行 sidecar，并覆盖 16→8 DP shard→1-row microbatch 的顺序与长度合同；GPU 上还需核验实际 position IDs、unpad/roll/pad 索引、mask 与 Experience 对应关系。

4. **更新证据。** V2 `fsdp_strategy.py::optimizer_step` 返回梯度裁剪前 norm，再执行 clipping、finite 检查和 optimizer step。候选只在 diagnostics env 开启时，在真实 update 边界记录 local FSDP 参数分片的更新前/后 manifest SHA、轻量 sketch、raw pre-clip grad norm、max norm、finite/apply 状态及 delta 摘要。该摘要能证明被观察分片是否变动；需与所有 rank、optimizer-step 计数联合解释，不能把单个 rank 摘要说成全模型 checkpoint。

5. **policy→vLLM 同步。** V2 `InferenceWeightsManager` 等待同步 RPC 完成，但没有 policy version 或逐 tensor 内容证据。候选给每次同步加单调 policy version；对 source payload 和 vLLM receiver 收到的每个 tensor 记录 name/dtype/shape/SHA256，并要求所有 worker 的 manifest 一致，generator 将已确认版本标在下一轮 rollout 上。ACK 表示 worker 收到了字节匹配的数据并完成 load 调用，不是读取 vLLM resident 参数后的独立证明。更强证明仍需未来在真实模型上做固定 token/logit canary 或 vLLM 可读取参数的独立核验；当前没有该证据。

## 候选代码与 model-free 测试

参考源码与候选源码分别保存在 `task84/reference/skyrl_train/`、`task84/candidate/skyrl_train/`，参考文件逐文件 SHA256 见 `task84/reference/SHA256SUMS.txt`。差异只在独立 candidate tree；没有把 candidate 覆盖到 Task83 或主 checkout：

- 新增 `candidate/skyrl_train/task84_diagnostics.py`：纯 Python 对齐/哈希/JSONL fsync/packing 合同 helper，不导入模型或 GPU 框架。
- 仅增加可选 sidecar 的 generator、inference output/client、VLLM output adapter 和 trainer/worker instrumentation；没有改 `models.py` 的 logits、loss、采样参数或优化数学。diagnostics 未设置时，generator 保持原五字段返回合同；原训练路径不触发新日志/权重哈希分支。
- `training_batch.py` 仅把 `task84_row_records` 加入诊断 sidecar 的 row-aligned metadata 切片名单。
- `weights_manager.py` 在诊断模式等待版本化同步并核对 manifest；async path 使用 Ray refs 直接收集，避免把 dict ACK 送入只接受 `TrainingOutputBatch` 的原 `PassThroughDispatch.async_collect`。普通模式调用不变。
- `fsdp_worker.py` / VLLM worker 增加 source/received tensor digest、worker/version ACK 与 fsync 记录；不把 ACK 等同 readback。
- `Trainer` 的 task ID 从 `env_extras.extra_info.task_id` 取值，不再把随机 rollout UID 错记成 task ID；B0/U1/B1 只有在单独显式设置 guard 与 frozen task IDs 后才启用。
- B0/U1/B1 的真实循环已有硬停止接线：worker 的第二次 PPO policy forward 在 `model.train()`、device transfer 和 policy forward 之前拒绝；driver 的 B1 生成完成后在 reward postprocess/logprob scoring/optimizer 前退出。它不是单纯的文档建议。

CPU 测试命令及退出码见 `task84/TEST_RESULTS.md`。42 项覆盖对齐/mask/packing/概率、row metadata 16→8→1、fresh batch 与预算上限、one-update gate、fsync/参数摘要、ACK 合同，以及**实际候选 API 方法体**的调用形状：`TrainingOutputBatch.chunk()`、同步与异步 `InferenceWeightsManager` 的 Ray ACK 收集/await 顺序、VLLM adapter diagnostics on/off 返回合同、worker 方法签名及第二次 policy forward 的 spy 阻断。该 worker 测试证明 source 中 guard 先于 model/device 访问，不证明真实 Ray/FSDP mesh 的 update 聚合行为。无真实 Torch、Ray、CUDA、Qwen 或 vLLM 初始化/运行。

Instrumentation 是 evidence-only，但开启时会改变 wall time：逐 token JSONL/fsync、prompt IDs 序列化、FSDP 参数读数/哈希，以及同步时逐 tensor CPU hash 都有额外成本；不改变采样参数/随机数调用/奖励/loss/optimizer 顺序的结论目前来自代码审查，而非真实 GPU 等价性测试。故未来验收必须检查 diagnostics 开/关配置差异，并在固定输入下比较采样与训练计算。

## CPU 可以证明 / 必须真实 Qwen3-8B GPU 才能证明

| 验证项 | CPU/model-free 可证明 | 真实 GPU/运行时才可证明 |
|---|---|---|
| 序列与 row 绑定 | **PASS（helper/mock）**：给定 ID/mask 和合成 rows 的判断、实际 candidate `TrainingOutputBatch.chunk` 的 metadata 16→8→1 切片 | **UNKNOWN**：Qwen tokenizer/template、真实 H8 rollout 与 training reconstruction 的 token/context 一致性 |
| 概率与 mask | **PASS（math/mock）**：temperature/top-p 参考、ratio/clip、loss mask 与 packed synthetic 边界 | **UNKNOWN**：真实模型 old/current/reference logprob 和 SP2/FA2 packing 的实际 loss selection |
| optimizer | **PARTIAL（source/mock）**：one-update guard 的调用顺序及固定参数字节摘要；Worker method spy 证明第二次 forward 会先被 guard 拒绝 | **UNKNOWN**：真实 FSDP global update、裁剪前后梯度、所有 rank 的参数变化与 mesh 聚合 |
| 权重同步 | **PASS（mock API contract）**：manager 调用/await 顺序、Ray ACK 返回形状与 manager version 状态推进；**PARTIAL**：这是 mock ACK，不是实际传输 | **UNKNOWN**：vLLM worker resident readback 和下一批真实 token/logit 确属 version 1。ACK payload hash 是传输/接收声明；rollout tag 继承 manager 状态，并非独立证明 |

因此当前可说的是：**model-free candidate 接线测试 PASS；真实 Qwen3-8B 闭环尚未执行，核心性质仍 UNKNOWN。不得把本表整体表述成端到端闭环 PASS。**

## B0→U1→B1 未来诊断方案（当前未获启动授权）

仅在 Supervisor 审查本候选并有单独 GPU/model-call 授权后执行；保持 Task83 V2 的模型初始化、SFT 权重、任务、seed17、H8、4×4 rollout、温度/top-p、LR/KL、optimizer、TP4/SP2、packing 和 loss 完全冻结。使用全新诊断 root，不读取/续跑旧 checkpoint、不做 endpoint。精确的 B0/B1 task ID 列表由冻结 manifest 提供；环境变量列表必须在 preflight 中与该 manifest hash 绑定，不能靠 reward 选择。

1. **B0：** 16 条 fresh rollout（冻结 4 tasks × 4）；hash exact source/config/tokenizer/model/task manifests；记录 policy 分片 manifest 与 vLLM 权重 manifest/version 0。冻结 task ID 顺序不匹配时，在模型生成前停止。
2. **U1：** 对 B0 的同一 batch 完成且只完成 1 次 global optimizer update。worker guard 在任何第二次 PPO policy forward 之前硬停止；update attempt/apply、finite 状态和前后参数摘要 fsync 记录。只有恰好一次 optimizer attempt、确实 apply 且参数 manifest 改变，driver 才允许 version 1。
3. **B1：** 下一固定 4 tasks × 4 的 16 条**全新** rollout，UID 与 B0 不相交，使用 manager 所标 version 1；B1 只用于观测下一批生成，不做 reward postprocess、训练 logprob scoring、optimizer update 或 endpoint，随后立即退出。两个 batch 合计 32 trajectories；H8 上限 256 action turns；每 turn 最多 4096 个新 token，故合计新 token 上限 1,048,576；generation request 单独计数，上限 256（按每 action turn 一次请求），不得把 requests 与 trajectories 混为一谈。代码记录实测 turns/tokens/requests 并拒绝超限。
4. 同步证据分层：source/receiver payload hash ACK 只证明负载传输/接收声明匹配；manager ACK 后的 version tag 只证明调度状态传递。resident 参数 readback 或固定输入 logit canary 才能给出更强独立证据，但会增加真实前向；本候选不隐式添加这类调用。没有额外 canary/readback 时，闭环最终同步项必须标为 PARTIAL/UNKNOWN，不能整体报 PASS。

**硬停止：** source/config/manifest/hash 不符；B0/B1 task IDs、row order、rollout UID 或 batch size 不符；任何 sampled prompt/action token 与 training sequence/context 不符；mask 选择 response 外/packing 跨样本目标；old/current/reference logprob 非 finite 或 token 位移/长度不一致；DP/SP 行顺序不符；optimizer attempt/apply 不是 1/1、参数未改变或非 finite；B1 不为新鲜 version-1 batch、越过 token/turn/request cap，或出现 B1 scoring/第二 optimizer；同步 worker ACK/hash/version 缺失或不匹配；资源身份未知、获准 GPU UUID 未释放或磁盘/主存预估不足。若已发生真实模型调用，保存现场；不 retry/resume/重派。

## 资源估算与限制

Task83 V2 的配置要求 8×RTX 4090（理论合计 192 GiB VRAM、每卡约 24 GiB），policy 4 GPU + inference TP4；这是历史运行配置，不是资源可用承诺。历史 closeout 没有可靠的峰值 GPU/CPU RAM 曲线，故峰值仍 UNKNOWN。未来只按用户明确授权的 GPU UUID 检查实际 compute PID；若进程归属/权限未知则停止。不查询或改变 Docker/container ownership，也不使用旧 visibility-lock 当授权替代。

**完整增量资源仍不能由本地测试给出精确峰值**，因为 GPU 模型、vLLM KV cache、FSDP shard、并发 rank 与临时导出均未实测：

- 工作量上限：32 trajectories、256 action turns、1,048,576 新生成 token、最多 256 次 generation request。按每个 request 都用满 36,608-token context，prompt-ID 上界约 9.37M token IDs；原始整数 JSON 约为几十至一百余 MB 量级，实际依赖序列化与 observation。逐 token 事件会重复写 token ID、mask、logprob、ratio、span 和 provenance，**2 GB 仅是日志预算草估，不是完整运行磁盘 reserve，也未证明足够**；启动前应以候选字段/最坏样本实测并设置实际可用空间门槛。
- 如产物策略触发 8B HF 导出，Task83 final export 实测约 32.78 GB；本 B0/U1/B1 candidate 在完成后提前 return，但 U1 后现有配置的周期保存仍可能发生，必须从原配置计算是否会触发，不能擅改保存配置。
- 参数逐 tensor hash 会产生主机 staging copy。词嵌入矩阵 `151669×4096` 单份约 1.24 GB（bf16）或 2.49 GB（fp32）；候选同时使用 `.cpu().contiguous()`，真实 dtype、FSDP full/local tensor、临时 dtype 转换和多 rank 并发可能额外复制。上述是形状算术下界/量级，不是实测峰值；CPU RAM 与临时磁盘 staging 必须另列并实测，不能只预算最终 JSONL。
- 因而完整保留盘需求表达为：冻结模型/运行环境本身 + diagnostics 文件实测上界 + 可能的 checkpoint/export（至少参考 32.78 GB）+ 参数 hash/同步的 host/GPU staging 临时空间 + 原有磁盘 guard。Task83 没有这些峰值曲线，完整 `projected_free_bytes` 仍 **UNKNOWN**，必须在任何后续 GPU 授权前重算；不得用“日志约 2 GB”代替完整运行 reserve。Task83 的 52:09 仅是 5-step 历史耗时，不是本诊断 ETA。

## 文件清单 / 复核入口

- 候选补丁：`task84/candidate/skyrl_train/`；逐文件对照基线：`task84/reference/skyrl_train/`。
- helper：`task84/candidate/skyrl_train/task84_diagnostics.py`。
- CPU tests：`task84/tests/test_task84_diagnostics.py` 与 `task84/tests/test_task84_runtime_wiring.py`（44/44）；命令与退出码见 `task84/TEST_RESULTS.md`。
- 此说明：`task84/TECHNICAL_NOTE.md`。
- 整个工作都在 detached isolated worktree 的未提交 `task84/` 下；未创建 protocol/授权、未提交或推送 commit。到此停止，交 Supervisor 审查。
