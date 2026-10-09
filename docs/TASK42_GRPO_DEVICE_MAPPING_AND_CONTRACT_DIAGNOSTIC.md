# Task42 — Luna Max：设备映射修复 → GRPO 合同诊断 → 条件训练与 endpoint

制定：2026-10-09，Asia/Shanghai。状态：**Task42 执行中**。T0=`2026-10-09T13:29:20Z`；服务器根=`/mnt/data/ywj/formal_v23_task42_grpo_contract_20261009T132920Z`。授权人要求按本任务书进入目标模式。T0记录已在服务器以 exclusive create + fsync 封存；GPU模型会话尚未启动。

## 1. 研究目标与审查结论

唯一主线：解释并改善 GRPO。先证明训练确实使用正确的采样上下文、loss/梯度与权重版本；只有发现并验证单一生产缺陷，才用相同科学配置做一次修复后训练。不是为完成工程清单而训练，不承诺 80–90% 成功率，不展开其他方法。

Task41 已封存为 `TASK41_DIAGNOSTIC_FAIL_CLOSED_MODEL_INIT_OOM`。模型加载已发生，但诊断 forward、generation、optimizer、endpoint 均为零。它不是算法失败，也不是 endpoint 0/40。Task40/41 的 claim 已退休，不得 retry/resume/改写。

Task41 多个 policy/reference/vLLM PID 在 GPU0 分配显存，失败时其他卡基本空闲。**这是设备映射/初始化顺序异常的优先假设，不是已证明根因**。必须核实 pinned SkyRL 的设备设置、Ray accelerator IDs、物理 UUID、worker setup hook 与首次 CUDA 初始化顺序；不能仅凭逻辑 `cuda:0` 判断同一卡，也不能直接改 TP/SP 来掩盖问题。

当前仍待 GPU 证实的生产候选缺陷：16/16 训练 prompt 多出 assistant header `[151644,77091,198]`。候选修复是直接传递实际采样 prompt IDs。历史 response 原始 IDs 缺失部分保持 UNKNOWN；重编码不等于原始 token identity。Task39 不支持 KL 压制假设，KL=0 分支不开放。

审查基线：GitHub main `3d8db89118eef7322c4d0a136eb0effdc1b54487`，包含 Task41 closeout；执行时重新检查 main，不能混入新科学配置。旧 CURRENT_TASK 仍可能指向 Protocol178；本任务是独立后续授权，不恢复旧协议。

## 2. 权限与不变量

Luna Max 可自主：读取证据；在独立 clean checkout/overlay 修复本任务的设备放置、初始化时序、hook 安装、短 Ray 路径、参数传递及证据记录；增加回归测试；commit/push 本任务源码、小型证据并反向核验；满足各门自动推进。无需为范围内普通工程问题再次请示。

禁止：改模型/任务/seed/LR/KL/温度/采样/optimizer/credit/loss reduction；改 TP4/SP2/既有 offload/checkpointing；额外 arm/seed；SFT/LoRA/RLSD/Hindsight；blind/Terminal-Bench；cleanup；删除历史资产；操作他人容器或 PID；全局 ray stop；用新根绕过消费过的额度。

设备修复必须恢复冻结拓扑的原意；若必须改变运行拓扑或科学字段才可工作，停止并说明，不自行扩权。仅诊断器缺陷修好，不足以授权重训。

## 3. 入口与证据

- SSH：`ssh -p 56015 ywj@120.221.130.26`；hostname `lh4090-node031`。
- Python：`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`。
- 模型：`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`。
- Task36：`/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z`。
- Task41：`/mnt/data/ywj/formal_v23_task41_grpo_contract_20261009T125721Z`。
- 16-row input：`/mnt/data/ywj/formal_v23_task39_grpo_kl_diag_20261009T094500Z/stageB/inputs/stageB_first_mixed_batch.json`；SHA256 `fde193e8322eae13ac10c6c668a3c4584bee5c297f40fc680a017fe956559115`。
- 阅读本目录 Task41 任务书和 `task41/TASK41_SUMMARY.md`、`CLOSEOUT.json`、`EVIDENCE_MANIFEST.json`；远端 worker.log 与 pinned runtime 为归因依据。

唯一新根 `formal_v23_task42_grpo_contract_<UTC-T0>`，固定 T0；建立证据清单，核验 Task40/41 原 claim/exit/hash。不得沿用它们的可写目录。不得覆盖本机 dirty checkout。

## 4. 时间与额度：一次收敛，不无限维修

总计 **14小时（等待也计入）**，与 **2026-10-11 20:00 Asia/Shanghai** 取早；最后1小时只封存。

|阶段|上限|产出|
|---|---:|---|
|A CPU归因及修复|45分钟|设备初始化因果链、最小diff、测试|
|B 无模型CUDA拓扑smoke|45分钟|所有角色物理UUID映射及正确初始化顺序|
|C 唯一模型诊断会话|2小时|概率/梯度/同步合同结论|
|D 条件GRPO训练|5小时|U10、160 fresh rollouts、final export|
|E compatibility与endpoint|4小时|40-key结果|
|F 封存|1小时|结论、完整计数、GitHub反向验证|

A+B 最多3轮工程修复，总90分钟；不得靠重置T0延长。进入D必须至少剩10小时；否则仅交付诊断。实际时长不足不削减科学预算、不交付半个对照作为完成结果。

## 5. A/B：先证明设备正确，再加载模型

1. 对比成功 Task36 与失败 Task41 的 bootstrap/env/PYTHONPATH、Ray placement、actor GPU资源声明、CUDA_VISIBLE_DEVICES、local rank/set_device、setup hook、FSDP full-state加载路径。按调用顺序定位首次 CUDA context；import torch 本身不等于已初始化 CUDA。
2. 区分 hook 引入的问题、诊断器放置问题、生产问题。每个因果判断附源码位置/PID/时间证据。无证据时保留多假设，不宣称已修复。
3. CPU 测试覆盖真实 launcher helper：argv/env、import precedence、deadline、资源projection、exclusive claim、已有claim拒绝、输出冲突；实际 pinned Ray 短路径 smoke，不只字符串检查。
4. 新增**无模型 CUDA placement smoke**，必须走未来诊断相同 placement/device-selection helper、同 actor 角色/并发拓扑。可 import torch/Ray/CUDA，禁止加载 Qwen权重、模型forward、generation、optimizer。
5. 每actor最多分配16MiB测试tensor；每次smoke≤5分钟，每轮记录 rank/role/PID、Ray accelerator IDs、CUDA_VISIBLE_DEVICES、逻辑current_device、物理GPU UUID。从 host nvidia-smi 交叉核对。允许冻结拓扑规定的共卡，不要求一进程一卡；必须与事前记录的预期角色→UUID映射一致。记录空闲/峰值，退出只关闭自己的会话。
6. smoke 必须覆盖首次实际分配前后与 hook 安装前后，证明不是所有 actor 意外落到同一物理卡。不能用另写的“正确示例”代替生产helper。无法抽取/复用实际路径则不判PASS。

以上3轮是不加载模型的基础设施测试额度，不消耗模型诊断额度；每轮独立日志，不能称模型活动发生过。达到上限/超时停止，不继续“再试一轮”。

## 6. 资源门和消费边界

用户已确认GPU使用权。Docker `--gpus all` 只表示访问权限；空闲shell不单独阻塞。实际外部compute PID出现则等待，不干涉。每次GPU工作前fresh查8卡UUID/PID归属；不得使用他人的Ray session。

固定 projected guard **1,000,000,000,000 bytes**。诊断至少保留2GB；训练按同架构实际产物估算峰值新增（checkpoint/export/compatibility/日志/临时副本/endpoint全计）。最近约1.11079TB free只是历史快照，约110GB余量不能自动视为足够。空间不够则交付诊断及精确缺口，禁止cleanup或降guard。

所有Python路径/命令/env/hash/日志可写性/预算检查先完成，绑定READY；正式模型会话之前再次验证，然后exclusive+fsync创建 `DIAGNOSTIC_CLAIM.json`，紧接进入模型加载。**claim后任何失败，包括加载OOM，均禁止第二模型会话或resume。** 并发启动必须失败关闭。CPU/CUDA-only smoke与model claim边界必须机器可检查。

## 7. C：唯一模型诊断，门必须可执行

固定16 rows；policy逻辑row forward≤64、reference≤16、inference fixed-token scoring≤32、诊断optimizer update≤1；generation/critic/teacher/endpoint=0。GPU前冻结 row×phase账本、数值容差与reduction定义，证明预算覆盖全部阶段。记录物理调用和逻辑行数，不借分片隐藏超额。不保存完整诊断checkpoint。

- **概率合同**：实际采样prompt、旧训练prompt、修复prompt、response/mask逐行比较；同上下文验证old/new logprob口径。不能把历史trainer重算概率冒称sampler概率。候选prompt修复允许改变旧错误训练输入，需诚实记录diff。
- **梯度合同**：同loss reduction、SP/DP去重、accumulation下核对global norm、实际clipping、参数delta；解释19.808与10.217等旧差异或明确UNKNOWN。数值有限不自动证明正确，raw norm大也不自动称梯度爆炸。
- **同步合同**：真实policy→vLLM传输，更新前后完整参数覆盖/布局/值与版本验证；固定token scoring请求必须绑定对应接收版本。禁止以少数参数抽样或仅发送成功判全量PASS。接口不支持所需证据，限时内可加透明instrumentation；不能虚构结果。

这里修正Task41的不可执行条件：不在零generation诊断中要求一条不存在的真实rollout。C证明参数同步与fixed-token scoring版本；真实rollout绑定由D中的强制在线门检查，不能提前报告已PASS。该边界必须在READY与报告中明确。

## 8. D：自动推进条件与唯一训练

全部满足才启动：明确单一生产缺陷及最小修复；C三个合同PASS；历史UNKNOWN不妨碍当前可验证生产路径；修复tests/科学diff/全bundle hash通过；源码与证据GitHub提交反向核验；资源峰值/剩余10小时通过；训练claim不存在。

若仅修好Task41执行器、未证明生产缺陷，或任何关键合同UNKNOWN，输出 `DIAGNOSTIC_ONLY_NO_TRAIN` 并封存，不用KL=0/LR搜索替代。

一次fresh exact Qwen3-8B；Task36 frozen N20/order/seed17/H8；4 tasks/update×4 rollout/task；10 updates/160 trajectories；LR=1e-6、KL=.001、temperature=.7；其他字段逐项与Task36核验。SP2/TP4及现有内存策略不变；final-only U10；最多1280 generation requests。诊断权重禁止用于训练。训练前新 `TRAIN_CLAIM.json`；无retry/resume。

**每批训练的optimizer前强制在线门**：实际采样请求、engine接收权重version、原始prompt/response token IDs、task/group/slot、训练输入及mask逐项绑定。起始batch是fresh初始权重版本；后续batch对应已完成update及同步版本。版本未知、不同步、token/mask错误立即停止并保留，不能补造；这些rollout计入160预算，不额外生成用于认证。不按reward高低提前停止或调参。

## 9. E/F：endpoint、封存与研究结论

10/10、160/160完成后，验证final export与model-free loadability，按原冻结compatibility路径和40-key endpoint运行一次；最多320 generation requests，optimizer/critic/teacher=0。不额外抽题、不挑seed，不因结果不好重测；未完成项NOT AVAILABLE，不记0。endpoint另有exclusive claim，沿同路径完成preflight再启动。

小型交付：`SUMMARY.md`、`DEVICE_PLACEMENT_AUDIT.json`、`DIAGNOSTIC_CONTRACTS.json`、源码/模型/数据/env hash清单、时间预算/调用账本、`CLOSEOUT.json`。训练发生则附10步reward/KL/grad/version、U10验证；endpoint发生则附逐key结果、parser/runtime/timeout、与同口径旧结果的描述性对照。小型证据commit并GitHub reverse verification；禁止上传完整权重或秘密，不force push。

结论只回答：设备事故原因是否查实？单一生产缺陷是否查实？修复后合同是否闭合？若执行训练，endpoint是否改善？单seed/in-pool结果不称显著性或泛化；不保证修复一定涨分。

每20分钟简报阶段/计数/剩余时间；重大门失败立即报告。到期只停止可确认属于本任务的计算，记录不完整状态并封存。**Task42结束即停止，不自行生成Task43授权。** 不新建重复automation，不修改旧监控；发现可能并发执行本任务的其他线程则先避免重复claim。

## 10. 直接给 Luna Max 的启动词

> 按 Task42 任务书进入目标模式。先用不超过90分钟、最多3轮的CPU与无模型CUDA拓扑测试，查清并修复Task41设备放置/初始化问题；通过后仅一次固定16-row模型诊断。范围内工程问题自主处理。只有单一GRPO生产缺陷、概率/梯度/同步合同、GitHub反向核验和资源时间门全部满足，才自动执行一次fresh Task36同配置U10/160与冻结40-key endpoint，并在每批optimizer前核验真实rollout版本与token绑定。不得重试Task40/41或已消费的Task42模型claim；总14小时与周日20:00取早，不扩实验，封存后停止。
