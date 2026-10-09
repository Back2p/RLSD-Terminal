# Task43 — GRPO诊断器修复、有界诊断与条件训练授权

制定于2026-10-09。依据用户本轮“审核、分析、规划、授权”及此前范围内自主执行授权。审查基线为 GitHub main `0d3e099e1abc2b4f65775761dcda78a4fbdd99a8`。本文件是新的有限恢复授权；Task40/41/42原件、claim和closeout保留。本轮签发任务书，不代表GPU任务已启动。

## 1. 主线与审查裁定

主线仍是解释并改善GRPO。Task42没有新增模型诊断或训练结果，设备事故根因和生产缺陷仍未证明。停止三轮重试是合规的，但三轮均损失于诊断器自身工程问题，说明此前CPU预检不足；不能将这轮封存解释为研究目标完成。

本次只读审查确认：

1. `ps -C raylet,gcs_server` 的逗号语法在服务器上合法。空选择返回1；`check_output` 将它当异常，才是smoke003失败原因。Task42 closeout关于逗号语法的解释应由本条勘误补充，原证据不改写。
2. Task42 `task42_vllm_probe.py::_run_workers` 在driver侧读取 `worker.rpc_rank`；这里的worker是Ray ActorHandle，实例数据不能如此读取。Pinned Ray `ActorHandle.__getattr__` 会拒绝未暴露属性。Pinned vLLM原生路径将完整 `all_kwargs` 传入worker，由worker内部以自身 `rpc_rank` 索引。
3. `_gpu_attestation` 在strategy之前调用 `current_device/get_device_properties` 并分配tensor，可能主动创建CUDA context，改变要观察的初始化顺序。因此旧smoke即使通过，也不能无条件证明原初始化时序正确。
4. vLLM probe使用 `__new__` 和部分伪造config绕过构造过程；仅import成功不能证明全部后续字段、callback、driver/remote worker分支可执行。必须验证真实调用路径。

本轮CPU原代码提取测试2/2复现了问题1、2，未import torch/Ray，未使用GPU。这是历史缺陷复现通过，不是修复验证或Stage B通过。审查脚本随本任务书封存。

服务器2026-10-09T14:32:21Z快照：compute-app列表为空；free=1,110,789,873,664 bytes。距离1e12 guard仅110,789,873,664 bytes；不得据此承诺完整训练空间足够。

## 2. 执行权限

Luna Max可自主修复诊断器的模块路径、闭包、subprocess状态处理、Ray RPC参数传递、初始化观测、超时与证据落盘；增加有意义的CPU回归；在新独立目录/clean overlay部署；提交本任务源码与小型证据并GitHub反向核验。各门通过自动推进，无需为普通工程问题等待Supervisor。

科学合同沿用Task42：exact Qwen3-8B、Task36 N20/order/seed17/H8、SP2/TP4、现有offload/checkpointing；LR=1e-6、KL=.001、temperature=.7、optimizer/sampling/parser/prompt规则保持冻结。唯一可候选修复的生产输入问题是已有证据指向的实际采样prompt IDs传递错误；必须先证明并测试，不能顺手改算法或loss reduction。

不授权：Task40/41/42重新执行、旧claim复用/resume、其它LR/KL/seed/方法、SFT/LoRA、blind/Terminal-Bench、cleanup、删除、他人PID/容器操作、全局ray stop。生产拓扑改变或科学字段改变需停止。本任务不生成Task44授权。

## 3. 时间与额度

**继承原Task42绝对截止2026-10-10T03:29:20Z（北京时间10月10日11:29:20），不因新任务编号重新获得14小时。** 周日截止仍适用，取早。执行开始先记录Task43 T0、上述绝对deadline与已花费时间，等待也计时。

- CPU修复和完整preflight：≤45分钟；CPU测试在这45分钟内可迭代，不按每个测试进程消耗GPU额度。
- 无模型GPU smoke：≤15分钟窗口，最多2次，每次含清理≤5分钟。首次PASS即停止smoke；第二次仅允许有明确失败证据与CPU回归通过后的窄修复。
- 唯一模型诊断：≤90分钟，claim后无重试/resume。
- 若不能训练，≤30分钟完成诊断封存；诊断阶段合计≤3小时。
- 条件训练≤5小时；compatibility及endpoint≤4小时；最终封存预留1小时。
- 进入训练时必须尚余≥10小时，即最迟2026-10-09T17:29:20Z。过点只封存诊断；不得削减科学预算凑“完成”。

本授权新增最多2次CUDA-only smoke和1次模型诊断会话。Task42模型诊断未运行，但其三次smoke已退休；此额度是本轮明确授权，不是重命名绕过旧上限。

## 4. 门A：CPU先执行完整边界，禁止只靠import/grep

先读取Task42原始三轮JSON、原脚本、Task36与Task41 pinned runtime。复制到新Task43目录修改，旧root只读。执行器必须完成以下实际分支测试并输出机器可读结果：

1. 进程检查使用明确返回码分类：0且存在PID→占用；1且stdout/stderr均为空→合法无匹配；其余非零、stderr异常、timeout→检查失败。不得泛化为“所有返回1都空闲”。CPU夹具覆盖全部情况，并在真实服务器执行空进程选择。
2. 模块路径、callback/闭包、argv/env构造、config字段、输出冲突、deadline、exclusive claim及重复claim拒绝，都调用未来launcher共用helper；mock只替换系统/模型边界，不能另写一套通过逻辑。
3. Ray远程方法接收完整参数表，在actor内部读自身rank；覆盖driver与remote rank重排。对真实pinned API做CPU契约测试，禁止driver直接访问ActorHandle实例字段。
4. vLLM初始化路径用真实config/明确完整的model-free seam；对调用到的全部属性和方法执行测试。记录实际import文件路径/hash。不能以`SimpleNamespace` import成功代替constructor/callback验证。
5. CUDA初始化前的观测只记录env/PID/Ray分配ID和`is_initialized`等不触发context的信息；禁止预先调用`current_device`、properties或分配tensor。实际生产helper完成初始化后才记录逻辑device/物理UUID并分配最多16MiB测试tensor。
6. 第一轮为观察现有路径；发现真实放置错误后才能在第二轮测试有证据的设备修复。不得先强制正确设备再称原问题已证明。
7. 阶段结果一完成立即fsync，失败也保留已有行。不能到整个pipeline结束才写映射。超时清理只针对可证明属于自己的session/process group；不得吞掉清理异常并报告清理成功。
8. 预先审计训练存储峰值：checkpoint/export/compatibility/临时副本/日志/endpoint全部计入。若projection不达guard，冻结`TRAIN_STORAGE_BLOCKED`；仍可完成不超过2GB新增的诊断。不能改guard或cleanup。

CPU PASS只是进入smoke的门；不把模拟输出作为真实GPU映射、参数同步或模型合同证据。任何诊断代码变更后，受影响CPU回归必须重新通过。

## 5. 门B：同路径无模型smoke

fresh检查hostname、8卡UUID、compute PID及归属、Task43并发runner/claim、磁盘。用户已确认使用权；闲置Docker `--gpus all`本身不是阻塞，实际外部计算/资源冲突则等待。不得复用他人Ray session。

复用未来诊断的真实placement/device-selection helper与相同并发角色，禁止toy调度证明production。冻结拓扑预期：policy/ref共享4个物理GPU，独立TP4 vLLM使用另外4个；先核对真实Task36配置再冻结映射预期。每actor最多16MiB显式测试tensor，NCCL/context开销单独记录。

绑定role/rank/PID/Ray IDs/CVD/LOCAL_RANK/逻辑device/物理UUID与host nvidia-smi；覆盖hook前后、首次实际CUDA操作前后，采集各阶段峰值。禁止模型权重加载、forward/generation/update。必须全角色齐备、映射符合冻结预期、观测不提前创建context、退出无本任务残留才PASS。

最多两次smoke；再次失败、时限耗尽、无法复用实际生产路径，封存`HARNESS_NOT_QUALIFIED`并停止。不能把缺失数据当PASS。

## 6. 门C：一次固定16-row模型诊断

门A/B通过后，先完成与真正launch完全相同的pre-model helper，写READY绑定脚本/config/env/input/hash/argv、调用计划和deadline；fresh复查，再exclusive+fsync创建Task43 `DIAGNOSTIC_CLAIM.json`，下一步进入模型加载。任何claim后失败，包括OOM，停止本模型会话；不签第二份claim。

沿用Task42输入：`stageB_first_mixed_batch.json` SHA256=`fde193e8322eae13ac10c6c668a3c4584bee5c297f40fc680a017fe956559115`。GPU前冻结row×phase计划与数值容差：policy逻辑row-forward≤64、reference≤16、inference固定token评分≤32、诊断optimizer update≤1；generation/critic/teacher/endpoint=0。不保存完整诊断checkpoint。

必须得到：

- 概率/输入合同：逐行实际采样prompt、旧训练prompt、候选修复prompt、原始response/mask；缺失原始IDs保持UNKNOWN，禁止重编码冒充原件。实测多余assistant header是否导致实际训练上下文错误；同上下文核对old/new logprob，记录允许误差与超差值。
- 梯度合同：同一loss reduction、SP/DP去重及accumulation下，global norm、实际clipping和参数delta可核对。旧19.808/10.217差异未解释则标UNKNOWN，不能仅因finite判正确。
- 同步合同：真实policy→vLLM更新前后完整参数覆盖/布局/值和version，固定token评分绑定接收version；禁止仅抽查几个参数或发送成功就PASS。可限时增加透明记录，接口不足则UNKNOWN。

16-row诊断不生成rollout；真实采样绑定的在线检查留在条件训练内，不能提前声称已验证。无生产缺陷证据、任一关键合同UNKNOWN/FAIL或预算不足，封存`DIAGNOSTIC_ONLY_NO_TRAIN`。

## 7. 门D/E：严格条件成立才自动训练

只有单一生产缺陷已证明、最小修复与真实诊断三个合同PASS、源码/证据提交并反向核验、完整资源峰值通过且剩余≥10小时，才自动开启唯一fresh GRPO run。不因修好诊断器就重训。

固定Task36条件：fresh Qwen3-8B；N20/order/seed17/H8；4 tasks/update×4 rollout；10 updates/160 trajectories；LR1e-6、KL.001、temperature.7；SP2/TP4；final-only U10；训练generation≤1280。诊断后的权重不可用于训练。新TRAIN_CLAIM一次消费，无retry/resume。

每批optimizer前检查实际采样prompt/response IDs、loss mask、task/group/slot、engine接收权重version与已完成update；初始batch必须fresh模型version。缺失/不同步/错token立即停止，不补造证据，不按reward调参。

完成U10/160后，model-free loadability和冻结compatibility路径通过，单独endpoint claim执行原冻结40-key manifest，generation≤320、optimizer/critic/teacher=0。只评一次，不增题/seed。未测NOT AVAILABLE，不记0。

## 8. 资源、封存与交付

固定projected guard=1,000,000,000,000 bytes；每个GPU阶段fresh复算。诊断预留≥2GB；训练projection包括所有已知产物和峰值临时副本。不cleanup，不替用户扩充科学配置。

固定服务器入口`ssh -p 56015 ywj@120.221.130.26`；hostname=`lh4090-node031`；Python=`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`；模型=`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`。Task36 root=`/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z`；Task42 root=`/mnt/data/ywj/formal_v23_task42_grpo_contract_20261009T132920Z`。

Task43采用新root、全局deadline和单实例锁；查到其它线程已持有Task43执行锁/claim则只读跟踪。旧监控不得成为第二启动入口，不新建重复automation。

交付一个紧凑结果包：修复diff与CPU测试、完整设备映射（或缺失项）、三个模型合同结论（或未运行原因）、实际计数/时间/存储账本、若有训练则10步曲线与40-key endpoint、小型GitHub evidence commit及反向核验。明确哪些是诊断器修复、哪些是生产缺陷，结果是否支持GRPO改善；单seed/in-pool不宣称泛化或显著性。

执行器每20分钟给阶段/计数/时间简报，hard stop立即报告。到期只停止自身计算并封存。不以`Goal complete`表示研究目标已达到；明确PASS、诊断交付完成或hard stop。封存后停止。

## 9. Luna Max启动词

> 按Task43任务书进入目标模式。先在45分钟内用真实helper的CPU测试修复诊断器，再最多两次5分钟无模型smoke；通过后只做一次90分钟固定16-row诊断。保留原绝对截止2026-10-10T03:29:20Z，不重置总预算。只有生产缺陷、三个诊断合同、GitHub反向验证、完整磁盘峰值和剩余10小时全部通过，才自动执行唯一fresh Task36同配置U10/160与冻结40-key endpoint。普通工程问题范围内自主处理，hard stop不重试，封存后停止。
