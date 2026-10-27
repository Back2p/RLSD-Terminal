# 数据表口径、缺失字段与来源冲突

## 数据层次

| 文件 | 一行是什么 | 主要边界 |
|---|---|---|
| EXPERIMENT_CATALOG.csv | 一项run/工件、双seed汇总、批次或阻断attempt的登记 | record_level分开；共50条不等于50个独立实验，不可直接求和。COMPLETE的扩展SFT行仅指事后评估数据，原合同仍失败 |
| MODEL_RESULT_MATRIX.csv | 680条已接受结果的(cohort, model, task, eval_seed, slot) | DEV12种模型/包装器×40；N20五条件×40。不跨cohort比较排名；Formal/pilot不虚构单槽身份 |
| MODEL_TASK_SUMMARY.csv | 一个模型在一个cohort的一道任务 | 220行；parser_events_sum_known只加已知行，known_rows小于slots时不是完整总数 |
| PAIRED_MODEL_COMPARISONS.csv | 同池两模型的描述性四格配对 | DEV66组、N20十组；原Task102十五组独立复核。相同键允许描述配对，不补齐初始化、预算或runtime因果可比性 |
| TRAIN_SIGNAL_COVERAGE.csv | v12一个任务组成会变化的批次 | U4 reward用新S21补证；旧S10原件不覆盖。系数覆盖不是有效梯度/语义标签 |
| FORMAL_V1_UPDATE_SIGNAL_PROXY.csv | 一个旧Formal run的一批 | 200条，四组/批；masked优势L1阈值代理，不是直接reward同质化数据 |
| FORMAL_V1_RUN_SUMMARY.csv | 一个旧Formal run | 十条，每run20批；终点评估64槽，五训练seed/臂 |
| FORMAL_V1_TASK_RESULTS.csv | 一个旧Formal run的一道heldout题 | 80行、每行8次评估；可用聚合未保存有序eval_seed映射，不伪造640条精确槽键 |
| TASK16_TASK_SUMMARY.csv | 一题一臂、跨两个训练seed汇总 | 18行，每行8次；由原报告百分比与固定分母唯一换算，不是恢复出每条轨迹 |
| U4_HISTORICAL_TASK_REFERENCE.csv | U4一题在旧N20一个条件的结果 | 20行；只参考历史可解性与任务身份，不当当前成功概率/前后反事实 |
| MODEL_FIELD_AVAILABILITY.csv | 一模型一cohort的字段已知行数 | 区分完整、部分和根本没有保存的逐行字段 |

源任务族沿用Task102提供的family/prompt_type或N20 primary_family，`category_schema`区分来源，不能跨池当成同一套能力分类。

算法更新列不是串行预算：Hindsight或RLSD在同一次GRPO更新中作用时，不能把两列各5相加成10次optimizer。Action样本、Action tokens、RL Episode和生成请求是不同单位。Formal v1的320训练行/run由20个记录批次与原解析器16行几何对应，不是本轮重新核验唯一Episode ID的计数。

## 缺失值和身份

- NOT_RECORDED：本轮可用记录里没有该字段；不填0、不用其他模型或失败行均值补成功行。
- UNKNOWN：实际事实未识别，例如原v12启动R0字节身份、API上游revision。
- NOT_EVALUATED：未有被接受的该次endpoint，不能写0/40或0/64。
- NOT_APPLICABLE：对该登记条目不适用。

Step3逐槽reward是由原报告每题0/4或4/4唯一推出，label_evidence明确标派生；若任务只有2/4，脚本拒绝扩成猜测的具体slot。Task88原事件未单独保存seed，既有closeout按完成序号映射冻结manifest，本表保留重建身份标签。不同CSV原行序可不同，join只用三元键；重复/不匹配键直接拒绝。

reference_sif/student_prompt hash来自任务合同或旧ledger，不认证每次运行实际载入的字节。M0 tree54d03d…由C07复核历史receipt；初始化字段同时注明没有在本轮重验每次启动。它不能补上v12重建初始化的缺口。树hash、单权重文件hash、导出manifest hash不是同一对象，不能直接判等。

DEV成功行的turn/request等部分缺失；Task102失败104行保存的元数据不能当全部240行元数据。Step3的153请求/18length、扩展SFT的172请求/7parser为汇总，不分摊成逐槽事件。Catalog里的0runtime/timeout在部分模型来自汇总证明，不等于本轮逐行取回原文件。

U4缺完整finish/parser、工具结果、终态与Verifier receipt。Critic的rollout_id与环境episode_id不同，不能按顺序将101条Credit分配给16个runtime样本。X06的effective_seed是journal可见元数据，不替代模型请求独立性。

## 来源冲突与更新

| 来源 | 处理 |
|---|---|
| Formal v1文字“总计100更新”与10run各20 | F01有200个编号记录；按记录数登记，保留原文冲突；未重新认证200次物理参数应用 |
| Task18“Task89各有12单方成功” | 原CSV为M3-only12、Task89-only5；Task19原PPT/QA已改正，不重复指控PPT |
| Task18 seed17与DEV seed311/313 | 17为训练seed；评估按原CSV和P02冻结manifest，二者不混用 |
| Task35 U4逐行reward缺失 | Task43补齐四任务/16个0，作为后续证据补充，不重写旧文件 |
| 10/26第7页“6943四次parser” | Step3可用固定报告只支持总18；S29的同题四次属于扩展SFT。暂不确认为Step3逐题事实，也不直接判假 |
| 10/20“当前最好M3=60%” | 仅当时范围；后续70%是新工件新时点，不构成原稿造假 |
| 旧资源快照 | 所有资源时间均为历史；16:30GPU超时按基线保留UNKNOWN，本轮没有重新查询 |

## 全量的实际范围

本轮覆盖Issue45指定的主要性能路线、旧N20、Formal v1与两个pilot、Task97/98工程边界、v12四批和当前已接受非隔离汇总。没有把每次安装、smoke、过期preclaim或所有历史失败尝试重新逐字节审一遍，也没有穷尽所有私人/服务器文件。关键字段永久缺失时保持UNKNOWN，不能为完善表格重跑历史实验。
