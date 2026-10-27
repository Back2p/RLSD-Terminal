# Codex 对 Issue #46 的逐项事实回复

日期：2026-10-27。输入版本：`156f608b75fa4af92f697b81dc65cff0c691306e`。

**结论：原基线大部分数值有来源，但任务状态、历史资产与结论强度需要修订。** 本轮完成的是 Codex 一侧核验，状态为 `AWAITING_CHATGPT_CROSS_REVIEW`；不自动恢复 Task44，不决定研究方案。

**范围更新：Issue46新评论6437056453明确本任务属于硕士开题工作流；阿里实验项目在Issue44、commit `b01b1c59779def51948d83a40219770b9e96c768` 独立对齐。** 两边共享历史证据，目标、后续任务和执行安排分别管理；本稿不改变原实验项目继续与改进实验的目标，Task44暂停专指Issue45。本轮没有接管Issue44。

`CONFIRMED` 指所写窄结论有直接支持；`PARTIAL` 指关键条件仍缺；`OUTDATED` 指原说法被后续证据更新；`UNKNOWN` 指无法核验。置信度针对答案及其证据边界，不是对未来方法成功率的判断。S/L/H证据ID的固定commit、原路径、归档hash见 [证据索引](EVIDENCE_INDEX.md)。

## A. 项目事实与权威记录

### 问题编号：1

- 答案：远端默认分支为main，本轮HEAD为`c4071aa808081a857a6b645006bb60e68add0d0e`。没有一份能够覆盖所有独立任务分支的实时总地图；本轮用[TASK_REGISTER](TASK_REGISTER.md)建立检索入口，科学事实仍回到对应run的冻结合同与收据。最近决策包括：Task40证据限制下接受；Task43上游根因仍未知；Issue46优先于Task44；Task39替代16项池保留、不能重选。Task35的U4缺口由Task43补充，旧报告不覆写；10/20周报不覆盖后来Step3；Task39旧CURRENT_STATUS已过时。
- 状态：PARTIAL。
- 证据：`evidence/GIT_REFERENCE_SNAPSHOT.json`；S09/S20/S26；Issue39评论6431151415、6431705375；原始对齐基线§0。
- 置信度：HIGH（已列记录），MEDIUM（项目全局地图完整性）。
- 未解决项：未认证所有历史分支、每个旧任务状态字段均已回写；main不是全项目最新事实快照。Issue44独立实验项目的权威交接不由Issue46替代，见evidence/ISSUE46_COMMENTS.json。
- 对ChatGPT现有理解的修正：不能只依据main、任务号或一个旧状态页判当前科学状态；补充证据与替代结论分开登记。

### 问题编号：2

- 答案：原基线§2数值基本成立，但①Task102需引用补充版本65b33de；②10/26十五页本地HTML及讲稿确实存在，不能仅称会话附件；③DEV评估seed是311/313，17是训练seed。§3需补④Task115真实训练发生，原合同失败；⑤token_mean的全局解释需按Episode microbatch收窄；⑥U2两个比例不能直接共用分母，精确调和仍缺。§4需改⑦Task39两臂均已完成三更新的训练收据；⑧两run-state仍RUN_STARTED，不能当活跃进程；⑨Task40有磁盘/科学分析两项重名；⑩Task43已回帖，仍RCA_PARTIAL。§5需补⑪Task121事后裁决、⑫Task16和早期Formal v1负面结果、⑬本地审查收据的独立来源标签。另据Issue46新评论补⑭本稿仅属硕士开题工作流，不能替代Issue44阿里实验项目的目标/状态对齐。
- 状态：OUTDATED（上述条目），其余数值保留相应限制。
- 证据：S01/S05/S08–S13/S20/S23–S31；L01/L02；H01–H04；[修订基线](SHARED_FACT_BASELINE_REVISED.md)。
- 置信度：HIGH。
- 未解决项：完整环境/Verifier等价、旧启动R0身份、U4因果、附件逐字节同一性不因此补齐。
- 对ChatGPT现有理解的修正：以上是逐项差异，不是笼统宣布旧基线“全部正确”或“全部推翻”。

### 问题编号：3

- 答案：[任务注册表](TASK_REGISTER.md)逐项给出Task16、18/19、Issue22/Task102、35/36/37/39、两个Task40、41、Issue43/Task43及Issue45/Task44的版本、路径、状态。Task18/19是交付编号，对应实现任务99/100；Task16报告文件名带Task15；旧Task43 harness和旧Task44代码合同不是现在的研究Issue。Task39执行代码6941a1a与后来审查checkout6b82e69也分开记录。
- 状态：CONFIRMED（所列权威入口），PARTIAL（所有远端原始资产的当前可读性）。
- 证据：[TASK_REGISTER.md](TASK_REGISTER.md)及S01–S26、S29–S31、S34；Issue快照归档。
- 置信度：HIGH。
- 未解决项：不把有结果报告等同于本轮重验全部原始模型；个别旧短commit仅作历史入口。
- 对ChatGPT现有理解的修正：引用必须带日期/Issue/commit/路径，尤其不能把“Task40是磁盘审计”作为唯一解释。

### 问题编号：4

- 答案：本轮服务器快照2026-10-27 16:06:44 +08:00：Task39 A/C两个训练Claim均CLAIM_CONSUMED、retry=false，exit均0；本用户匹配Task39的进程及tmux为空；GPU compute-app查询为空。该claims目录只看到两训练Claim，没有评估Claim。此前15:40:57训练审查记录两臂四rank各completed3、各48Episode。历史Task37为NOT_STARTED_PRECLAIM_BLOCKED/no training claim；Step3 R4已完成，R1–R3保留原NOT_RUN与消费状态；Task98三claim消耗但未评估；Task120失败/one-shot消耗而事后数据接受。
- 状态：CONFIRMED（两个指定快照及历史合同状态）；PARTIAL（未扫描服务器所有任务）。
- 证据：`evidence/LIVE_STATUS.json`；L02；S01/S08/S14/S30。
- 置信度：HIGH。
- 未解决项：没有对全服务器其他用户进程、导师容器状态作认证；快照之后的状态未知；run-state字段未正式收尾。
- 对ChatGPT现有理解的修正：不能再写“无法SSH所以当前状态全部未知”，也不能把已退出却状态字段RUN_STARTED写成正在训练。

### 问题编号：5

- 答案：10/26十五页存在本地`/Users/yaowenjia/Documents/读研/实习/outputs/2026-10-26_rlsd_weekly_html/`，实际为HTML汇报、数据、生成器、模板、SVG和讲稿。在本轮检查的Git引用中没有找到这些原文件的既有入库记录，也未找到可确认的十五页PPTX。原index.html SHA256为`955eacf5c272f3f77946c6c67645152a442442d3de518b115f2d192b6ce7d8be`；讲稿为`b99766d316c348a7495c3547d021a5d038b515e797f516e70c764556c13d64e0`。本交付归档H01–H04并登记原文件hash，不声称早已入库。
- 状态：PARTIAL。
- 证据：H01–H04；[HTML原文件目录与hash](evidence/HTML_ORIGINAL_FILE_MANIFEST.json)。
- 置信度：HIGH（本地存在与hash），MEDIUM（已检查引用之外的入库情况）。
- 未解决项：与ChatGPT上传联系表/讲稿附件是否字节一致；是否另存PPTX尚无证据。
- 对ChatGPT现有理解的修正：“未确认GitHub入库”正确，“仅为ChatGPT附件”不完整，交付形态也不能自动写成PPTX。

### 问题编号：6

- 答案：Task39 A/C均有三次训练完成证据、最终HF索引399keys/7shards，目录标号global_step_4不能解释为四次更新；正式新池64+64评估仍NOT_EVALUATED。当前替代池只数到5个SIF文件；历史记录为冻结snapshot源502/503、#6构建apt exit255。实时磁盘可用461,493,792,768 bytes，8卡显存0MiB，无compute apps；不是持续资源预留承诺。Issue39历史授权是保留替代16项、受冻结源边界约束续接及交接，本轮只读对齐，没有执行这些动作。
- 状态：PARTIAL。
- 证据：L01/L02；LIVE_STATUS；S15/S16/S34；Issue39评论6431151415/6431705375/6435124386。
- 置信度：HIGH（已列快照），MEDIUM（最终模型完整验收）。
- 未解决项：step保存命名映射、最终模型封存与加载验收、源恢复与余下构建状态；账户切换交接要求不等于已完成交接。
- 对ChatGPT现有理解的修正：训练已完成有证据、评估尚无；原primary16与当前替代16不能混称。本轮不干扰独立执行窗口，不把对齐任务当作续建/推理授权。

## B. 论文目标与科学问题

### 问题编号：7

- 答案：保存记录显示早期目标是RLSD迁移到Terminal后，检验显式Turn结构是否比向全部Action广播Episode优势更有用。9/16 Supervisor决策明确乘法方案不解决全0/全1组，先做Turn pilot再决定组合。用户当前明确要求先做真实原因分析，区分工程、能力、结构局限，再选研究缺口；这比早期目标更聚焦信号来源。暂定论文题目不能当作已证创新。
- 状态：PARTIAL。
- 证据：S25/S26；当前用户消息；原始基线§1；S20。
- 置信度：HIGH（任务决策及用户本轮目标），LOW（未取得的导师逐字原话）。
- 未解决项：本轮未找到完整原始导师聊天记录；不能确认曾经所有师生表述和日期。
- 对ChatGPT现有理解的修正：可以继承用户的明确要求；不能回答“我能看到当时全部原始聊天”，也不能把当前焦点倒写为最初已完全确定的目标，或以开题目标覆盖另一个阿里实验工作流。

### 问题编号：8

- 答案：v12四批×每批四任务组=16个task×update组，涉及10个不同任务、64条Episode：混合6组，全成功5组，全失败5组；10/16全同。各批混合组1/4、2/4、3/4、0/4；成功11/16、11/16、9/16、0/16。非零Episode优势24/64，前三批24/48。该现象从U1存在，非U4独有。Task16/早期Formal结果提供其他训练阶段的效益边界，但不能直接冒充相同口径的零优势发生率。
- 状态：CONFIRMED（该运行），PARTIAL（普遍发生程度）。
- 证据：S10/S18/S21；S23–S25；机械核验`FACT_CHECKS.json`。
- 置信度：HIGH。
- 未解决项：没有跨模型、跨采样G、跨任务分布/训练seed的同口径发生率。16组存在重复任务，不能当16个独立题估总体概率。
- 对ChatGPT现有理解的修正：最强结论是“真实运行中出现且当前结构保零”，不是“所有长程Agent普遍学习不了”。

### 问题编号：9

- 答案：本轮没有找到控制模型、奖励、G、采样、预算、Teacher信息后，数学与Terminal的直接匹配对照。已有迁移/相关工作提供动机和条件差异，不能据跨论文成绩判定领域原因。outcome-GRPO在任何领域的全同组都可零优势；数学有参考答案时，独立蒸馏目标可能提供另一来源，但这不等于数学的GRPO不会退化。
- 状态：UNKNOWN（领域差异的因果结论），CONFIRMED（当前证据不足）。
- 证据：S26/S33；L01的迁移边界；本轮已核验实验目录。
- 置信度：HIGH（不足以直接对照的判断）。
- 未解决项：旧数学迁移尝试不能自动算作匹配对照；“IRSD”准确论文身份未明确。本轮不开展新文献/实验比较。
- 对ChatGPT现有理解的修正：不要把“为什么数学不消失”当作已知前提；应保留监督来源与领域条件的区别。

### 问题编号：10

- 答案：项目GRPO来自终局reward的组内相对差；Hindsight来自完成后Critic分数，只乘现有Episode优势；RLSD来自合法TRAIN guideline条件下Teacher与Student对同一原始Action IDs的logp差，只作Token倍率。Teacher为即时Actor no-grad评分，Critic为冻结后见打分，二者角色不同。SFT以已有Action标签形成独立监督，Task115真实做过；当前C没有另加独立OPSD loss。按Task40冻结文献核验，OPSD的分布蒸馏、SIPO的额外Teacher项可以在其信息前提成立时绕开部分outcome零点；这是论文条件，不是本项目已复现结果。局部exit0只证明某个执行事实，不证明任务进展。
- 状态：CONFIRMED（项目实现），PARTIAL（已有论文对照，非本轮复现）。
- 证据：S27/S28/S33；L01/L02；`src/terminal_rlsd/task86_turnwise.py`、生产trainer@6941a1a；[实验目录§4](EXPERIMENT_REGISTER.md)。
- 置信度：HIGH（代码机制），MEDIUM（跨方法适用性）。
- 未解决项：Teacher是否提供正确独立方向、真实过程信号质量及OPSD在本环境效果；IRSD不可擅自映射。
- 对ChatGPT现有理解的修正：密集Teacher评分不等于独立蒸馏loss；当前RLSD不因“逐token”而自行恢复零优势。

### 问题编号：11

- 答案：已观察到①全同reward组，②这些组逐Episode优势全零，③当前乘法Turn优势全零，④相应Action-token策略优势项为零，⑤U4门禁在第四次optimizer前拒绝。尚不能据此断言全部总gradient为零，因为KL另在；也不能用中心化优势总和零或标量policy loss接近零证明无梯度。训练完成计数来自wrapper正常返回，已有CPU负控表明它不等价于底层optimizer一定applied；Task39未证该异常实际发生。某些历史模型分数下降是描述事实，不是U4零信号导致能力下降的因果证据。
- 状态：CONFIRMED（①–⑤及限制），PARTIAL（底层实际参数更新的最强认证）。
- 证据：S09/S10/S20/S27/S28；L01/L03；Task39 L02中非零/有限梯度及更新收据。
- 置信度：HIGH。
- 未解决项：没有逐token梯度方向、底层applied/skip全量收据或U4后的独立能力对照。
- 对ChatGPT现有理解的修正：六个层次不可用“激励消失”一词互相替代；U4没有更新是门禁事实，不是总loss恒零的直接测量。

### 问题编号：12

- 答案：可稳妥保留的目标是：解释项目中有效学习信号在哪个环节退化，区分来源不足与分配方式限制，检验在合法监督条件下是否存在可靠的改进方向。当前只支持问题候选，尚未证明中间反馈存在可识别的正确学习方向、影响范围普遍，或某种分层方案优于简单过程奖励/SFT/蒸馏基线。
- 状态：PARTIAL。
- 证据：S19/S20/S26/S33；用户本轮要求。
- 置信度：HIGH（边界），MEDIUM（候选问题最终适合作为论文主线）。
- 未解决项：上游根因、普适性、可靠信号依据和方法收益；研究方案须等交叉对齐之后讨论。
- 对ChatGPT现有理解的修正：不提前承诺“解决零优势”“Hindsight+RLSD必然更好”“首次密集信号”或已经达到硕士论文完整创新要求。

## C. 历史实验与奖励/信用系数

### 问题编号：13

- 答案：[EXPERIMENT_REGISTER](EXPERIMENT_REGISTER.md)登记了请求中的全部路线、初始化、预算、分母和结果，并补充Formal v1与Turn pilot。核心DEV结果为M0 20、旧M2 9、旧M3 24、Task88 15、Task89 17、Task96 8、扩展SFT 28、Step3 28、Qwen16、Flash31、Pro36（各/40）；Task90同M3，Task98未评估。Task16是每臂/48的另一池；Task39只有训练结果、尚无新池评估。
- 状态：CONFIRMED（列出的历史交付），PARTIAL（非全仓库所有attempt的重新审计）。
- 证据：S01–S05/S08/S23–S25/S29–S31；L01/L02。
- 置信度：HIGH。
- 未解决项：不将工程smoke、失败启动、数据/环境资格检查填进模型能力表；完整所有attempt审计属于已暂停的Task44范围。
- 对ChatGPT现有理解的修正：已有历史远多于Step3，不可遗漏正式负结果，只选组合pilot的正向数字。

### 问题编号：14

- 答案：两份70%的逐维对照见[实验目录§2](EXPERIMENT_REGISTER.md)。扩展SFT是M0+Task115 LoRA后处理候选，34steps/265Action样本，tree56cf…075e；Step3是重建初始化后3次RL更新，权重文件SHA2f4e…c88a8、export manifest dbae…7758e。评估manifest分别abe545…96d4与2f51…3f5c；已有结果报告核对同40键及顺序。数值同为28/40但20同成、各独有8、4同败。完整历史SIF/Verifier/端点运行条件等价本轮没有重新逐槽认证；旧v12启动R0字节仍未证。
- 状态：PARTIAL。
- 证据：S08/S11–S13/S29–S31；H01/H02；FACT_CHECKS。
- 置信度：HIGH（已列身份/配对），LOW（缺失的旧启动字节等价）。
- 未解决项：不能拿tree hash与单文件hash比较判同；也不能以相同任务键补上初始化/环境因果控制。
- 对ChatGPT现有理解的修正：“同分”成立，“同一个起点上组合训练提高到70%”尚不能成立。

### 问题编号：15

- 答案：[实验目录§4](EXPERIMENT_REGISTER.md)分开登记二元reward、GRPO标准化、beta0.5/Turn z clip1、RLSD lambda0.5/clip0.2、PPO clip0.2、k3 KL0.001、Action-only mask及token_mean。Hindsight倍率0.5–1.5；RLSD实际倍率0.9–1.1，联合0.45–1.65。GRPO底层std与报告的总体reward方差是不同统计对象；KL是loss项，不在reward里。生产每microbatch一条Episode，不能解释成全16条token共用一个分母。
- 状态：CONFIRMED（对应固定代码与配置）。
- 证据：S27/S28/S32；L01；生产trainer@6941a1a `_apply_task86_turn_credit`、Task86 objective。
- 置信度：HIGH。
- 未解决项：helper和生产Turn归一化不完全相同；旧日志microbatch/rank比例到唯一token总数的精确调和未完整保存；修改配置属于后续独立事项。
- 对ChatGPT现有理解的修正：不存在一个统一“奖励系数”同时控制终局判分、优势、Teacher强度与KL；相同0.2也不是同一参数。

### 问题编号：16

- 答案：U1–U3奖励/任务/group身份来自provenance和日志；Task43补齐U4四任务与16个reward文件SHA及目录身份，14份journal仅证明对应执行记录存在。16组pattern及总体方差由逐奖励派生；Episode/Turn覆盖、Action-token覆盖由既有provenance/credit派生。前三次更新有trainer块与梯度记录；U4只有采样/credit与拒绝，没有第四次更新。U4credit101、81/19/1直来自诊断；旧S10的U4聚合证据标签保持原样，由新S21覆盖其已知范围。
- 状态：CONFIRMED（上述来源分类），PARTIAL（执行语义）。
- 证据：S09/S10/S20–S22；S18；Task43原`EPISODE_RUNTIME_METADATA.csv`入口见固定commit90dddff。
- 置信度：HIGH。
- 未解决项：U4完整Observation、stdout/stderr、终态、独立Verifier断言未恢复；有journal不等于16条正常完成，也不能由0奖励定因。
- 对ChatGPT现有理解的修正：不再重复“U4身份未知/只有聚合”；也不把新找到的reward文件说成已经查明失败原因。

### 问题编号：17

- 答案：旧M0/M2/M3、Task88/89/90/96、扩展SFT、Step3、Qwen/Flash/Pro覆盖固定40键，可描述性配对，DEV已反复看过。历史manifest字节不全相同，不代表40键不同；同键也不保证全条件等价。Task16六个checkpoint在其冻结盲评池各24槽、合计144，不是DEV40。Task39是新的16题×4槽/臂，当前未评估，旧primary16已隔离、替代16保留；不能继续笼统称从未发生暴露风险的“严格盲池”。
- 状态：CONFIRMED（池身份和已有结果边界），PARTIAL（完整条件等价与盲性）。
- 证据：S01–S05/S08/S23/S30；S15/S16/S34；Issue39评论6431151415。
- 置信度：HIGH。
- 未解决项：API模型精确revision、全历史环境字节与运行条件；新池尚无数字可配对。
- 对ChatGPT现有理解的修正：不能把Task16、DEV40、Task39新池画成一个成绩排名或累积改进曲线；64槽也不是64道独立题。

### 问题编号：18

- 答案：Task102补充S07已经有十任务的用户可见题面目标、验收摘要及prompt/SIF/source-tree hash，不能仍说题面全部缺失。S06保留代表Action、部分returncode、turn及最终reward。能够确认某段文本如何构造命令/产物、部分工具返回非零，以及该槽最终是否成功；没有为这些失败案例建立“完整Action→模型可见反馈→最终文件→本次Verifier失败断言”的全链。没有一个应仅据当前摘要升格为完整因果归因。
- 状态：PARTIAL。
- 证据：S04/S06/S07；S29案例限制；Task102补充commit65b33de，不仅初始c9c0c8b。
- 置信度：HIGH（已有/缺失字段）。
- 未解决项：shell stdout/stderr、逐轮observation、终态快照和本次判分断言；哈希存在不是内容可见，更不是动作贡献标签。
- 对ChatGPT现有理解的修正：104条是历史失败记录分类，不能归因于信用分配；题面合同已补部分缺口，但根因链仍不完整。

## D. 10/26 汇报与当前对齐材料

### 问题编号：19

- 答案：六模型20/24/28/28/31/36来自Task102矩阵、Task121候选表及Step3固定报告。SFT对Step3为20/8/8/4；Step3-only6/Flash-only9、共同成功22/共同失败3；Pro对Step3额外8槽（6943a3e3、bee558b4各4），反向0。18次length/parser来自S08原结果报告，非18失败槽。101个U4credit及Turn优势0来自S10；U4逐Episode全0后来由S21补证。H02把Step3任务级0/4或4/4扩成唯一逐槽值，未读取Step3原始轨迹；本轮离线复核该派生与其他表键一致。
- 状态：CONFIRMED（数值与派生关系），PARTIAL（原始逐槽文件的本轮重验）。
- 证据：S05/S08/S10/S21/S31；H01/H02；FACT_CHECKS。
- 置信度：HIGH。
- 未解决项：H01训练曲线source字段原为“本会话Supervisor接受”，不能单靠它作原始日志来源；本稿补链到S10/S20。
- 对ChatGPT现有理解的修正：数字可以保留，必须说明事件/轨迹、原始/派生之别，不能把汇报图本身当作第二份独立实验。

### 问题编号：20

- 答案：现有Action可支持具体文本层的差别，例如bee558b4是否构造“路径:行号:原始行”，a539b78a是否生成要求的报告字段，以及a01cdd99是否意图复制/写manifest。它们能说明该Action与题面目标的对应关系；若缺后续恢复动作、环境返回与最终文件，就不能说整条轨迹因此必败。952b8148的yq/sed returncode与流程可作执行线索，但stderr缺失，不能确定sed失败原因。所有代表例都要保留PARTIAL标签。
- 状态：PARTIAL。
- 证据：S06/S07/S29；H03对应案例页；题面与实际动作摘要相互参照。
- 置信度：HIGH（文本差异），LOW至MEDIUM（作为失败机制）。
- 未解决项：逐步反馈/终态/独立失败断言；汇报中代表slot标签未在本轮补成每条动作完整追溯链。
- 对ChatGPT现有理解的修正：可以说“可疑偏差/与合同不符的动作片段”，不能说“已证实模型失败的唯一根因”或“多粒度信用分配会修好”。

### 问题编号：21

- 答案：10/20是已入库三页PPT（Task19，commit6924848），配合Task18统计，范围截至旧M3和Task98等；10/26是本地十五页HTML汇报，增加扩展SFT、Step3、Flash/Pro配对、案例及v12更新曲线，配单独中文逐页讲稿。后者不是前者仅改日期，也没有已核实的十五页PPTX身份。
- 状态：CONFIRMED（两份现存资产）。
- 证据：Task19固定路径；S01；H01–H04；HTML原始文件manifest。
- 置信度：HIGH。
- 未解决项：ChatGPT上传联系表究竟对应本地HTML哪个导出版，尚无附件hash。
- 对ChatGPT现有理解的修正：两个日期/页数/来源不能混用；10/20“当前最好60%”是当时叙述，不能推成10/27最新最好仍60%。

### 问题编号：22

- 答案：来源登记分三层：①本地原文件绝对路径+hash+本轮归档；②已取得的Git报告commit；③用户在ChatGPT中称上传的联系表/讲稿作为会话来源，标USER_REPORTED_ATTACHMENT，未读到原文件则不登记伪造hash/commit。本轮H03是真实本地讲稿，本轮起可随响应入库；不反向声称此前从GitHub取得。原HTML及资产仅登记hash，未重建/渲染。
- 状态：CONFIRMED（登记规则及本轮归档），UNKNOWN（附件同一性）。
- 证据：SOURCE_LEDGER；HTML_ORIGINAL_FILE_MANIFEST；H01–H04；原始基线§2的会话转述。
- 置信度：HIGH。
- 未解决项：若必须引用用户上传版的具体页码/字节，需要其版本或原文件标识。
- 对ChatGPT现有理解的修正：真实本地资产和用户口述附件不能混为“GitHub已读原件”。

## E. 对 ChatGPT 的具体反馈

### 问题编号：23

- 答案：最重要三项纠正：①Task39 C仍无optimizer更新的旧状态已失效，两臂有三更新训练收据，但还没有正式评估收益；②Task115“合同失败”不等于SFT没发生，“事后数据接受”也不等于原合同完成；③当前已证的是一条运行中的信号退化及乘法限制，U4主因、可靠中间信息和普适性仍缺证，不能从它们直接推出新算法创新/有效。
- 状态：CONFIRMED。
- 证据：L01/L02/LIVE_STATUS；S20/S29/S30；修订基线§3–5。
- 置信度：HIGH。
- 未解决项：上述更新不填补正式模型验收、根因和泛化缺口。
- 对ChatGPT现有理解的修正：讨论应以更新后的实际状态和分层结论为起点，不从旧摘要继续派发任务。

### 问题编号：24

- 答案：三个最重要的遗漏资产/决策：①早期五seed Formal v1负面结果与Task16两seed组合pilot，二者共同限制方法叙事；②Task121后处理裁决、Task36模型树来源及本地10/26汇报数据/生成器链条，已经能回答不少“材料在哪里”的问题；③9/16 Supervisor明确记录乘法不解决全同组，以及最新本地生产审查对归一化、Teacher finite、optimizer计数的边界提醒。它们应登记后复用，不能重复审计替代真正缺失证据。
- 状态：CONFIRMED。
- 证据：S23–S26/S29–S31；H01–H04；L01–L03。
- 置信度：HIGH。
- 未解决项：本地审查尚未在原执行分支形成已接受的最终closeout；本轮归档其收据不等于接受所有建议。
- 对ChatGPT现有理解的修正：资产地图应包括负结果、旧科学决策和posthoc裁决，不只包括最近Issue标题。

### 问题编号：25

- 答案：强证据：固定报告/CSV的结果与配对、v12信号覆盖、Task43补回U4奖励、当前两训练Claim与退出/进程快照、本地汇报存在。仅口述/摘要：导师在完整原对话中的措辞、ChatGPT附件版本、个别历史原始运行细节。当前无法核验：U4唯一主因、逐步可靠学习方向、旧启动R0完整身份、全部环境/Verifier运行等价、Task39未发生的评估成绩及普适方法收益。本轮明确继承L01/L02既有审查，没有伪称重跑其CPU探针或服务器训练审计。
- 状态：PARTIAL。
- 证据：SOURCE_LEDGER各kind及原始证据路径；修订基线§7；LIVE_STATUS。
- 置信度：HIGH（分层登记）。
- 未解决项：本轮GitHub中途刷新曾传输失败，后续恢复并取得Issue46两条新评论，已归档；成功快照之后仍可能有新评论，不把读取失败当作空状态。
- 对ChatGPT现有理解的修正：区分“文档引用”“本轮实时核验”“既有本地收据”“用户转述”，不要统一冠以“已独立验证”。

### 问题编号：26

- 答案：恢复Task44前至少确认八点：M0已有SFT来源；两份70%身份不同且历史启动同一性未证；旧DEV反复观察、Task16/Task39不同池；Task39两臂训练有完成证据、正式评估尚无；零相对优势不等于优势总和零或总梯度零；U4reward与任务已恢复但根因未知；非零Critic/Teacher评分不证明独立可靠方向；导师完整原话及附件同一性尚缺直接来源。应先由ChatGPT对这份26项回复与候选基线交叉审查，保留分歧，不自动推进新的原因分析或开题方案。
- 状态：PARTIAL（Codex已提交核验，双方共识待审）。
- 证据：[修订基线](SHARED_FACT_BASELINE_REVISED.md)、[任务地图](TASK_REGISTER.md)、[实验目录](EXPERIMENT_REGISTER.md)及全部固定来源。
- 置信度：HIGH（所列最小事实与边界）。
- 未解决项：精确引用导师原话所需的原始对话/日期；IRSD准确标识；若需确认上传版则补附件版本。已有材料足够完成本轮回复，无须为对齐启动实验。
- 对ChatGPT现有理解的修正：Issue46回帖是Codex回复交付，不是“已经完成双方认知对齐”，也不是新实验或Task44恢复授权；还须确认Issue44实验项目与Issue46硕士开题的范围分开，避免跨工作流改变目标或安排。
