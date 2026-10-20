# Task102｜固定 DEV40 模型能力差距与失败机制审计

日期：2026-10-20（Asia/Shanghai）  
范围：只读整理 Task86 固定 DEV40 的六个模型结果、任务级结果、轨迹元数据和环境日志。未启动 GPU、模型、API、训练或新评估；未修改服务器原始记录。  
证据标签：VERIFIED=由冻结槽位键/summary/trajectory/journal字段直接支持；PARTIAL=行为线索可见但关键交互证据缺失；UNKNOWN=现有记录不足。

## 摘要

六个模型都覆盖同一组40个 `(task_id, eval_seed, eval_slot)` 键、10个任务、每题4槽：标准本地 Qwen3-8B 16/40（40%）、M0 20/40（50%）、M2 9/40（22.5%）、M3 24/40（60%）、DeepSeek Flash 31/40（77.5%）、DeepSeek V4 Pro 36/40（90%）。这是被多次观察的固定任务池，不是盲测或外部泛化集。

逐槽配对显示：M3的24个成功槽全部包含在V4 Pro成功槽中；V4 Pro另有12个成功槽是M3未成功的，反向独有成功为0。Flash与M3有明显互补：18槽同成、6槽仅M3成功、13槽仅Flash成功、3槽同败。这些是本固定40槽上的描述性观察，不证明模型间因果或任务外能力。

可恢复日志记录命令、动作类型、turn索引、部分return code和最终reward，但缺stdout/stderr、逐轮observation、环境状态快照及verifier failure receipt。因此，大多数“为什么失败”只能列为候选机制，不能定因。

## 统一结果

| 模型 | 路线/身份 | DEV40 | 备注 |
|---|---|---:|---|
| Qwen3-8B | 服务器标准 Qwen3-8B checkpoint | 16/40（40%） | 不是Qwen3-8B-Base；上游revision未固定 |
| M0 | Task83 merged-SFT初始化模型 | 20/40（50%） | 本地训练基线 |
| M2 | M0 → Terminal SFT | 9/40（22.5%） | 旧SFT模型 |
| M3 | M2 → GRPO，5 updates | 24/40（60%） | 当前已完成本地训练模型中最佳 |
| DeepSeek Flash | 外部API模型 | 31/40（77.5%） | 262 requests；账本上界估算约¥1.33 |
| DeepSeek V4 Pro | 外部API模型 | 36/40（90%） | 168 requests；账本上界估算约¥16.14 |

M2→M3差异不能解释成纯GRPO的独立因果效应；API模型分数也不意味着蒸馏后本地模型必然可达该水平。

## 任务级结果（每格成功数 / 4）

| 短ID | 任务族 | Qwen3-8B | M0 | M2 | M3 | Flash | V4 Pro |
|---|---|---:|---:|---:|---:|---:|---:|
| 952b8148 | DATABASE_OPERATIONS | 0 | 4 | 0 | 0 | 4 | 4 |
| 08d6deda | SYSTEM_TOOLING_OTHER | 0 | 0 | 0 | 4 | 2 | 4 |
| a01cdd99 | ARCHIVE_COMPRESSION | 0 | 0 | 0 | 0 | 2 | 0 |
| 1d4e5ca1 | SYSTEM_TOOLING_OTHER | 4 | 4 | 4 | 4 | 4 | 4 |
| 665388ba | DATA_PROCESSING | 0 | 4 | 4 | 4 | 4 | 4 |
| 3e3b1919 | ARCHIVE_COMPRESSION | 4 | 4 | 0 | 4 | 3 | 4 |
| 4b4baeb2 | SYSTEM_TOOLING_OTHER | 4 | 4 | 1 | 4 | 2 | 4 |
| 6943a3e3 | DATA_PROCESSING | 0 | 0 | 0 | 4 | 3 | 4 |
| a539b78a | ARCHIVE_COMPRESSION | 0 | 0 | 0 | 0 | 3 | 4 |
| bee558b4 | ARCHIVE_COMPRESSION | 4 | 0 | 0 | 0 | 4 | 4 |
| **合计** |  | **16** | **20** | **9** | **24** | **31** | **36** |

## 精确逐槽配对

四元组顺序为“两者都成功 / 仅左侧成功 / 仅右侧成功 / 两者都失败”；按完整冻结槽位键连接。

| 左 / 右 | 都成功 | 仅左成功 | 仅右成功 | 都失败 |
|---|---:|---:|---:|---:|
| M0 / M2 | 9 | 11 | 0 | 20 |
| M0 / M3 | 16 | 4 | 8 | 12 |
| M0 / Qwen3-8B | 12 | 8 | 4 | 16 |
| M0 / Flash | 17 | 3 | 14 | 6 |
| M0 / V4 Pro | 20 | 0 | 16 | 4 |
| M2 / M3 | 9 | 0 | 15 | 16 |
| M2 / Qwen3-8B | 5 | 4 | 11 | 20 |
| M2 / Flash | 9 | 0 | 22 | 9 |
| M2 / V4 Pro | 9 | 0 | 27 | 4 |
| M3 / Qwen3-8B | 12 | 12 | 4 | 12 |
| M3 / Flash | 18 | 6 | 13 | 3 |
| M3 / V4 Pro | 24 | 0 | 12 | 4 |
| Qwen3-8B / Flash | 13 | 3 | 18 | 6 |
| Qwen3-8B / V4 Pro | 16 | 0 | 20 | 4 |
| Flash / V4 Pro | 29 | 2 | 7 | 2 |

## 轨迹元数据概览

Parser failure为事件数，不是失败轨迹数；nonzero rc为记录到非零return code的turn数。

| 模型 | 轨迹 | 成功 | 平均turn | parser事件 | 含parser轨迹 | 成功且含parser | 失败且含parser | 失败但无parser | timeout轨迹 | requests |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M0 | 40 | 20 | 5.275 | 19 | 15 | 5 | 10 | 10 | 0 | 211 |
| M2 | 40 | 9 | 4.250 | 5 | 5 | 0 | 5 | 26 | 0 | 170 |
| M3 | 40 | 24 | 3.850 | 10 | 6 | 0 | 6 | 10 | 0 | 154 |
| Qwen3-8B | 40 | 16 | 6.500 | 26 | 17 | 4 | 13 | 11 | 0 | 260 |
| Flash | 40 | 31 | 6.550 | 75 | 30 | 23 | 7 | 2 | 1 | 262 |
| V4 Pro | 40 | 36 | 4.200 | 55 | 19 | 15 | 4 | 0 | 0 | 168 |

Flash/V4有较多parser事件，但很多含parser事件的episode最终成功；parser计数不能直接代表失败轨迹。M2有26条失败轨迹无parser事件，因此“修parser就能解决M2退化”不受数据支持。对话较短也不等于失败原因。

## 六个优先案例

### `952b8148`｜数据库操作：训练后行为丢失（PARTIAL）
M0/Flash/V4均4/4，M2/M3/Qwen均0/4。一个对齐样例中，M0的`yq`调用rc=127、安装动作也rc=127，随后改用`sed`并reward=1；M3遇到`yq` rc=127后尝试`sed`，之后又回到`yq`，最终reward=0；V4读取文件并用一次`sed`成功。能观察到fallback/重复选择差异，但无stdout、observation和verifier receipt，不能证明模型理解了报错或失误原因。

### `a539b78a`｜归档压缩/路径假设（PARTIAL）
M0/M2/M3/Qwen均0/4，Flash3/4、V4 4/4。一个M3样例将路径写到`/mnt/data/ywj/home/user/verification.log`并返回非零；API样例使用`/home/user/...`并成功。支持检查工作目录/挂载假设，不足以定因；缺cwd、mount、stderr及verifier receipt。

### `bee558b4`｜归档压缩/输出契约（PARTIAL）
Qwen/Flash/V4 4/4，M0/M2/M3 0/4。代表性M3动作使用`find ... -exec sed ...`，文本未明显保留文件名/行号；Qwen用`awk`输出FILENAME/NR，V4用`grep`成功。可能是输出结构不符合verifier要求；最终文件内容和断言未知。

### `a01cdd99`｜归档压缩/解析边界（PARTIAL）
除Flash 2/4外均0/4。一个V4代表槽8 turns、8次parser failure、turn结束原因均为`length`、无可解析动作；Flash代表槽检查历史后执行`cp/cmp`和sha256校验并成功。提示长生成/动作协议问题，但不能推广到该题其余槽。

### `08d6deda`｜系统工具/探索失败（PARTIAL）
M3/V4 4/4，Flash 2/4，M0/M2/Qwen 0/4。一个Flash槽先`command -v ss`返回1，后试`netstat/lsof`及`/proc/net/tcp`，最终reward=0；环境输出和最终verifier状态缺失，故机制待证。

### `665388ba`｜数据处理/正向控制（VERIFIED结果）
除Qwen 0/4外，其余模型均4/4。结果一致性已证实，但成功由任务容易、预训练知识还是训练带来，当前未知。

其他4个任务档案见 `TASK102_TASK_CASEBOOK.md`。

## 研究含义与下一步

目前有价值的问题是失败位于哪一环：理解任务→选命令/参数→根据工具反馈修正→满足verifier状态/输出契约→正确终止。当前仅能部分观察命令和return code，无法还原完整反馈闭环。

1. 新采集必须保存精确prompt、每轮observation/stdout/stderr、原始动作、parser结果、return code、cwd/mount身份、终态状态、verifier断言和receipt。为模型训练另建TRAIN-only任务集，不能把重复观察的DEV40教师轨迹用于训练后仍以原DEV40宣称泛化。
2. 先复核 `952b8148`、`a539b78a`、`bee558b4`、`a01cdd99`、`08d6deda` 的完整环境证据，再判断是命令知识（SFT）、错误反馈修正（Hindsight）还是动作内部关键token credit（RLSD）。
3. 能力保持/遗忘要用新任务级留出和明确replay对照；机制方法必须报告各自中间机制指标，不只看最终分数。
4. 当前每任务仅4槽、单一已观察池，结论为描述性，不能当作盲测或泛化证明。

## 判断状态

| 判断 | 状态 | 对科学结论的影响 |
|---|---|---|
| 六模型相同40个槽位键 | VERIFIED（键清单核对） | 支撑同槽比较 |
| 总分、逐任务分数、配对四格 | VERIFIED（summary/reward按键连接） | 仅限已观察DEV40 |
| M3成功槽是V4成功槽子集 | VERIFIED | 不能外推任务池外 |
| 命令与记录到的return code差异 | PARTIAL | 可提出候选机制，不能定因 |
| stdout/stderr/下一轮观察/最终verifier断言 | UNKNOWN/缺失 | 阻断因果归因 |
| Qwen结果代表纯预训练Base | 不成立：standard Qwen3-8B；revision未固定 | 阻断“纯Base”比较说法 |
| API教师分数可蒸馏到本地模型 | UNKNOWN | 未进行蒸馏实验 |

原始完整assistant文本不随交付包发布；原始路径与哈希索引见 `TASK102_EVIDENCE_INDEX.md`。
