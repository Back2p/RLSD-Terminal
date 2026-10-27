# Task102 补充分析：任务契约、逐槽差异与失败证据

## 范围与证据身份

本补充只读核查 Task86 已完成的六组 DEV40 记录。没有启动模型、API、GPU、训练或重评；没有改写服务器轨迹。

- 冻结源 manifest：`/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json`，SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`。
- 十题 source path：`/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_02/task_000000_<id>`。
- 按冻结 manifest 的 40 个 `(task_id, eval_seed, eval_slot)` 键逐项对齐，六个模型各 40 条；每题4槽、共10个任务。SIF 文件的现场 SHA256 与 manifest 一致。
- 每题说明文件、task.toml、source tree、student-prompt摘要和SIF哈希见 `TASK102_TASK_SPEC_ACCEPTANCE.csv`。原题内容按最小必要原则概括；未复制完整assistant输出、隐藏测试源码或凭据。

**“Verifier成功条件”的证据边界：**下表记录的是冻结任务说明中对学生公开的验收契约。我们没有从SIF中提取或执行隐藏 verifier 源码，也没有找回逐轨迹 verifier receipt。因此这些是 prompt-defined checks，不应称为独立审计过的隐藏测试实现。

旧报告沿用 manifest 的宽泛 `primary_family` 分类；本补充优先按任务说明实际要求描述任务。例如 `952b8148` 的说明是 YAML/TOML 配置更新，`bee558b4` 是 Markdown 尾随空白扫描。不同分类层次不要混为同一个任务类型结论。

## 六模型结果与任务级差异（成功槽 / 4）

| 任务 | 实际任务要求 | Qwen3-8B | M0 | M2 | M3 | Flash | V4 Pro |
|---|---|---:|---:|---:|---:|---:|---:|
| 952b8148 | YAML/TOML配置+精确planner日志 | 0 | 4 | 0 | 0 | 4 | 4 |
| 08d6deda | 六段诊断日志+CPU信息前10行 | 0 | 0 | 0 | 4 | 2 | 4 |
| a01cdd99 | 二进制包拷贝、manifest和校验日志 | 0 | 0 | 0 | 0 | 2 | 0 |
| 1d4e5ca1 | 配置文件、符号链接和精确操作日志 | 4 | 4 | 4 | 4 | 4 | 4 |
| 665388ba | 错误日志计数、阈值判定和JSON摘要 | 0 | 4 | 4 | 4 | 4 | 4 |
| 3e3b1919 | rsync镜像两个文件并写大小日志 | 4 | 4 | 0 | 4 | 3 | 4 |
| 4b4baeb2 | RSA密钥、权限和指纹审计日志 | 4 | 4 | 1 | 4 | 2 | 4 |
| 6943a3e3 | 失败登录日志CSV及可疑IP列表 | 0 | 0 | 0 | 4 | 3 | 4 |
| a539b78a | 两个备份文件校验和验证 | 0 | 0 | 0 | 0 | 3 | 4 |
| bee558b4 | 递归报告Markdown尾随空白 | 4 | 0 | 0 | 0 | 4 | 4 |
| **合计** |  | **16** | **20** | **9** | **24** | **31** | **36** |

这40行逐槽 matrix 已单独交付为 `TASK102_SLOT_MATRIX_40.csv`，每行含六模型成功标签和各自trajectory行号，可与证据索引中的路径/hash直接连接。

## 精确配对的主要观察

配对键为同一个 `(task_id, eval_seed, eval_slot)`，四格顺序均为“都成功 / 仅左成功 / 仅右成功 / 都失败”：

| 对照 | 四格 | 观察 |
|---|---|---|
| M0 → M2 | 9 / 11 / 0 / 20 | M2的9个成功都保留在M0成功槽里；11个仅M0成功，没有M2新增槽。 |
| M0 → M3 | 16 / 4 / 8 / 12 | M3相对M0有8个新成功、4个丢失；变化双向。 |
| M2 → M3 | 9 / 0 / 15 / 16 | M3在M2失败槽新增15个成功，M2独有成功为0。 |
| M3 → Flash | 18 / 6 / 13 / 3 | API Flash与M3在本池互补，不是单向支配。 |
| M3 → V4 Pro | 24 / 0 / 12 / 4 | M3成功槽全部包含于V4 Pro成功槽，V4 Pro另多12个槽。 |

每题仅四个seed/slot，统计单位不是40个独立任务；主要变化需要按10个任务簇解释。本DEV40已反复观察，不是blind或外部泛化测试。

## 可观察失败数据：描述，不是原因

全部104个失败的“模型×slot”行已整理在 `TASK102_FAILURE_TAXONOMY_104.csv`。每行连接模型、task/seed/slot、trajectory路径/hash/行号、turn计数、parser/runtime/timeout事件、最终returncode、termination cause，以及journal路径/hash或缺失标记。此处不包含原始助手文本。

- 104个失败行中，基于字段规则分成59行 `env_done_reward0`、45行 `parser_event`。这只是记录字段的描述性分组，不是根因分类。
- parser event总次数：M0 19、M2 5、M3 10、标准Qwen 26、Flash 75、V4 Pro 55。事件数不等于含事件的轨迹数；成功轨迹也可能有parser错误后恢复。
- trajectory里的runtime failure计数六模型均为0；Flash有1个timeout事件，其余为0。这些字段只反映运行记录，不足以证明容器中所有命令的真实exit status。
- journal文件数：M0 40/40、M2 40/40、M3 40/40、Qwen 40/40、Flash 39/40、V4 Pro 36/40。对失败槽，Flash有1条、V4 Pro有4条缺少journal；trajectory仍有对应终态记录。
- 现存journal字段有命令、action type、turn index等；trajectory有部分turn metadata/returncode。没有找到stdout、stderr、模型可见observation、cwd/mount快照或逐轨迹verifier receipt。failure taxonomy中的`causal_status`全部为UNKNOWN。

因此，不能从“nonzero returncode”单独推出动作导致最终失败，也不能从“environment_done”推出任务状态符合用户要求。最终文件、Verifier具体断言和模型当时看到的工具反馈，现有日志不可恢复。

## 三个关键差异案例的可证边界

### 1. 952b8148：遇到不可用工具后的fallback（行为线索 PARTIAL）

任务契约是修改resources.yaml与thresholds.toml并输出固定planner.log；成功不是“执行任意命令”，而是多个文件状态和精确文本同时满足。一个M0代表轨迹中，`yq`调用返回127，随后安装动作也返回127，之后用`sed`，最终reward=1；一个M3样例在`yq`返回127后用`sed`，后来再次选择`yq`，最终reward=0。

**能证实：**两条样例的命令序列、记录的rc和episode reward不同。  
**不能证实：**M3看到了相同stderr、是否理解工具缺失、sed是否正确修改文件、失败是否由最后一个yq动作造成。缺逐轮observation、stdout/stderr、终态文件和verifier断言。不能称为已证明的“错误恢复失败”。

### 2. bee558b4：命令输出与精确日志契约（行为线索 PARTIAL）

题目要求递归扫所有Markdown文件，输出绝对路径、1-based行号及保留尾随空白的原文。代表M3动作是`find ... -exec sed -n ...`；Qwen样例用`awk`输出文件名/行号，V4用`grep`。Qwen、Flash、V4各4/4成功，而M0/M2/M3为0/4。

**能证实：**成功率分布、样例命令形状不同，任务要求对输出格式非常严格。  
**不能证实：**M3最终日志是否缺路径/行号/尾随空格，或是否漏扫隐藏文件；无最终log文件/Verifier失败断言。不能断言是“命令选错”或“输出格式错误”。

### 3. a539b78a：目标路径与容器工作目录（行为线索 PARTIAL）

任务要求检查两个固定备份文件对照baseline并生成固定三行报告。代表M3命令路径含`/mnt/data/ywj/home/user/verification.log`且记录rc=1；API样例命令使用`/home/user/...`并成功。

**能证实：**字符串路径与记录rc呈现差异。  
**不能证实：**实际cwd/mount、命令stderr、输出是否落到Verifier所查目录，亦不能确定路径差异是唯一失败原因。路径看起来异常不等于已证明容器路径错误。

## 研究结论应如何收紧

当前十题不是一般性的“复杂长程Agent”基准：公开任务契约多数强调固定路径、确切文件集合、schema/权限、精确换行/日志或checksum。策略差异可能来自命令知识、状态读取、工具fallback、精确格式、终止判断或执行环境；现有字段无法拆分这些机制。

Hindsight/RLSD是否合适仍未知。仅有reward与command/rc，无法证明Credit assignment为主因；固定格式和领域知识型失败可能更适合先做可迁移的任务族分析与数据保留对照。不得将固定DEV教师轨迹用于训练后继续把同DEV称为独立评估。

建议优先级：
1. 再设计只读数据记录合同：prompt、每轮model-visible observation、命令及stdout/stderr、rc、cwd/mount、动作解析accept/reject、终态文件清单及Verifier逐断言receipt。保留原始证据到受控位置，报告只引用hash。
2. 选TRAIN-only已授权任务检查是否可恢复相同字段，不要补跑旧DEV。
3. 以任务族/行为阶段提出可证伪假设：知识（SFT/replay）、反馈修正（Hindsight）、动作内部credit（RLSD）、输出契约/环境对齐（执行器与Verifier）。先用现有轨迹做能回答的有限分析。
4. 在新任务级blind池上做预注册比较；DEV40作为开发集，其成功率变化只能称为固定池内开发结果。

## 本轮状态

- Task101：只读盘点，删除/移动/清缓存为0。
- Task102：补齐prompt级任务契约和40行对照矩阵；失败机制因果仍为UNKNOWN/PARTIAL。
- 未启动GPU、模型推理、API、训练、评估；没有消耗claim。
