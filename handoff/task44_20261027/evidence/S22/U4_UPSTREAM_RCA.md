# U4上游排查：任务已识别，主因仍未定

流程：schedule → sampling/action protocol → env/reset/SIF → Verifier/reward → aggregation → GRPO。CONFIRMED表示直接证据，SUPPORTED表示有限支持，NOT_SUPPORTED表示当前数据不支持该具体说法，UNKNOWN表示不能区分。

| 假设 | evidence_for | evidence_against | unobserved_required | verdict |
|---|---|---|---|---|
| 任务组成变化 | schedule固定每批前进2个任务；U4新出现ed4f1aa3、cc48ff40 | 另两题U3已出现，也从合计3/8变0/8；新题难度没有独立估计 | 新题在同策略、同环境历史基准 | 组成变化CONFIRMED；难度解释UNKNOWN |
| U4全部换成首次新难题 | 两题首次出现 | 4ad2b6d1、99eebca3重复 | 无需补证即可否定“全部首次” | NOT_SUPPORTED |
| 三次更新导致能力崩溃 | U3后保存checkpoint和完成权重同步；重复题成功下降 | U2→U3有题2/4→4/4、1/4→2/4；非所有重复表现单调变坏 | 相同任务/seed/环境、更新前后冻结策略对照 | UNKNOWN |
| 采样配置突然变化 | 存在随机采样，G=4 | 冻结配置全程temperature0.7、top_p0.95、max4096；未找到U4特有配置变更 | 每请求实际参数与response finish reason | UNKNOWN（未见突变证据） |
| 采样相关/多样性不足 | 小组、共同策略；日志有FlashInfer per-request generator fallback提示 | 独立seed、命令不同并不证明独立；重复命令指纹也不能证明跨轨迹相关性 | 按请求seed与原始输出、条件重复采样 | UNKNOWN |
| 全部根本未执行 | 2个样本缺journal | 14个样本有命令journal，16个各有唯一episode和reward文件 | 缺journal两个的完整执行日志 | NOT_SUPPORTED作为整批解释 |
| parser/length导致部分失败 | 两个99eebca3样本无命令journal；生成上限4096 | 没日志不等于parser失败；其他14条有多次命令 | U4逐turn raw finish/parser/exec绑定 | UNKNOWN |
| reset/SIF/工具共同故障 | 缺reset和工具结果receipt | 14条有动作；无缺reward/超时例外终止的直接证据 | reset成功、实际SIF哈希、stdout/stderr、rc、终态 | UNKNOWN |
| reward缺失被默认映射0 | 16个零结果 | 16个reward.txt均为可读数字0；wrapper缺数值reward会raise；并非只见聚合默认0 | 运行时导入实现完整绑定及Verifier输出 | NOT_SUPPORTED为直接默认值解释 |
| Verifier执行异常但写0 | 数值0不能说明断言是否正常判题；缺returncode/输出 | 没有具体故障记录；正常任务失败也写0 | 原有逐episode验证receipt、版本与终态，不读取隐藏测试源码 | UNKNOWN |
| 聚合器把非零结果变零 | 批均值0 | 逐文件16个0与聚合一致；前三批48条与provenance逐键一致 | U4 generator逐row reward绑定 | NOT_SUPPORTED为文件→汇总数值不一致解释 |
| Critic突然失效使奖励全0 | U4正分少 | reward在Critic之前产生；64/64旧评分可解析；负分U1 79.2%、U4 80.2% | Critic语义仍需输入和独立标签，但不能逆向当reward原因 | NOT_SUPPORTED作为奖励上游解释 |

## 模型与采样身份

执行commit `bfd37407f2a6e9772f55cb83cb52cbdb6796e357`，R0为重建M2_POSTHOC_CANDIDATE，不宣称与历史M2同字节。三个optimizer更新、global_step_3保存及后续权重同步日志支持U4在三次更新后采样；没有保存逐请求权重哈希，不提升为逐sample字节认证。读取checkpoint大文件既不必要也不能补出历史推理内存身份，本轮未读取。

LF物理行号下的同步完成：146、991、1827、2734；checkpoint及生成边界见`REMOTE_METADATA.log_excerpts`。训练日志SHA与Task35相同。**必须按字节LF拆分**：Python splitlines会把进度条CR算成新行，曾在初查造成行号偏移；本包采集统一split('\\n')并保留line字段。

log存在多次ActorDiedError，但相关文本说明placement group removed/INTENDED_SYSTEM_EXIT，且前三批成功时也出现。不能仅凭堆栈认定U4运行崩溃。捕获到的告警仅作观测，不是排除了引擎故障的证明。

## 奖励链到底核验了什么

实际历史文件：每sample一个episode，16个`logs/verifier/reward.txt`都为0，SHA为同内容哈希不代表同文件；路径和episode身份仍分别保留。14份journal中task_id与episode_id均与目录一致。文件能证明已有输出，不能证明Verifier逻辑或终态正确。

生产wrapper文本`termigen_skyrl_env.py:141–162`调用adapter.verify并拒绝None；`termigen_env.py:510–581`记录独立reward读取路径，失败会raise，而非静默默认0。源码接口可提供stdout/stderr、rc、timed_out等，但这些未在当前runtime持久化；不能把“类中有字段”写成“本轮已保存”。该底层文件从执行commit提取，与现场SHA相同，但未证明所有进程运行时导入身份。

仅列日志目录文件名，未打开隐藏tests/solution/断言。现存episode日志目录只有verifier/reward.txt；没有受控终态快照和验证receipt。U4 Critic rollout_id与环境episode_id不同，不依赖顺序或Turn数量强行连接，101个Turn不能自动分配到这16个runtime样本。

## 代表轨迹：只能恢复动作形状，不能恢复因果

| task / sample | 观察 | 尚不能判断 |
|---|---|---|
| 4ad2b6d1 / 01 | 7条执行前journal、reward0 | 工具是否成功、路径/参数是否正确 |
| 99eebca3 / 03、04 | episode与reward存在、无journal | 是否length/parser、是否从未执行动作 |
| ed4f1aa3 / 02 | 8条journal、reward0 | 到达轮数上限还是正常结束、是否利用反馈 |
| cc48ff40 / 03 | 4条journal、reward0 | 提前终止或任务状态是否满足 |

详细seed、命令指纹与长度见metadata/CSV；不公开原始命令/assistant内容，不补造返回码或任务内容。原始journal缺Observation，所以目前不能做“反馈理解错误”的语义案例。

## 最小补证（只列协议，不执行）

先找既有、已授权TRAIN的逐Episode生成输出/finish/parser、环境reset/工具结果、Verifier rc及数值读取receipt；若历史没保存则明确不可恢复。未来另行授权后，固定同任务、同环境身份、匹配采样seed，对比R0/step3策略；新旧任务分层，先核验奖励链再分析能力。局部信息研究需独立合法任务进展检查与负控，不能通过隐藏答案给Actor提示。没有这些证据，不给“主因概率百分比”。
