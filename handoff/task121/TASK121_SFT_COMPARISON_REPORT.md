# Task121：Task120 事后 DEV40 数据裁决与模型差异分析

## 裁决

`TASK121_POSTHOC_DEV40_VERDICT_V1 = POSTHOC_EVAL_DATA_ACCEPTED`。

这表示 Task120 封存的 40 条评估轨迹、身份顺序和汇总指标彼此一致，28/40（70%）可作为事后重建的开发集观察结果。Task120 的执行合同状态仍为 **`FAILED / ONE_SHOT_CONSUMED`**：没有正式 completion receipt，不追认成功、不恢复、不重跑。

## 数据复核

Task120 `trajectories.jsonl` 共 41 行：首行是 `{"event":"file_created"}` 元数据，后续才是 40 条真实轨迹。40 个 `(task_id, eval_seed, eval_slot)` 唯一，顺序与冻结 DEV40 manifest 及冻结 Task118 `_historical_baselines()` 的有序键完全相同。所有 reward 都是二值整数，求和为 28。

三种请求计数相等：summary `model_calls=172`、event ledger 中 `target_model_generation_request_attempt=172`、40 条轨迹的 request 字段合计 172。轨迹聚合为 parser failures 7、runtime failures 0、timeouts 0；summary `mean_turns=4.3`。

Task121 重新核对了 Task120 的 Claim、RUN_STARTED、summary、trajectories、events、failure receipt SHA256；同时在服务器固定 Python、`CUDA_VISIBLE_DEVICES=""` 的只读进程中调用了源码 SHA 匹配的 `_historical_baselines()`。该 helper 验证了真实冻结 manifest、M0/M2/M3 历史结果及其身份后，返回的 key 容器确为 `list[list]`。没有加载模型、发起生成、执行容器或调用 Verifier。

## 固定 DEV40 汇总

| 模型 | 结果 | 与候选的任务级比较 |
|---|---:|---|
| M0（Task83 merged-SFT 初始化） | 20/40（50%） | 候选新增 12 槽、丢失 4 槽 |
| 旧 M2（Task86 SFT） | 9/40（22.5%） | 候选新增 19 槽、旧 M2 独有 0 槽 |
| M3（旧 M2 + GRPO） | 24/40（60%） | 候选新增 4 槽、M3 独有 0 槽 |
| M2_POSTHOC_CANDIDATE（扩展 SFT） | **28/40（70%）** | 事后观察，不是 Task120 正式完成结果 |

四格配对如下：

| 对照 | 两者成功 | 仅对照成功 | 仅候选成功 | 两者失败 |
|---|---:|---:|---:|---:|
| M0 | 16 | 4 | 12 | 8 |
| 旧 M2 | 9 | 0 | 19 | 12 |
| M3 | 24 | 0 | 4 | 12 |

候选相对 M3 保留了 M3 的全部 24 个成功槽；新增的 4 个槽全在 `bee558b4`。另外 9 个任务的四槽汇总与 M3 完全相同。因此“60% 到 70%”是 10 个任务中 1 个任务从 0/4 到 4/4 的变化，不是 10 个百分点在任务池中均匀扩散。40 个槽位还嵌套在 10 个任务内，不能当作 40 个独立任务样本。

## 十任务结果

| 任务短 ID | 任务类别 | 候选 | M0 | 旧 M2 | M3 | 候选 parser failures |
|---|---|---:|---:|---:|---:|---:|
| `952b8148` | DATABASE_OPERATIONS | 0/4 | 4/4 | 0/4 | 0/4 | 0 |
| `08d6deda` | SYSTEM_TOOLING_OTHER | 4/4 | 0/4 | 0/4 | 4/4 | 0 |
| `a01cdd99` | ARCHIVE_COMPRESSION | 0/4 | 0/4 | 0/4 | 0/4 | 3 |
| `1d4e5ca1` | SYSTEM_TOOLING_OTHER | 4/4 | 4/4 | 4/4 | 4/4 | 0 |
| `665388ba` | DATA_PROCESSING | 4/4 | 4/4 | 4/4 | 4/4 | 0 |
| `3e3b1919` | ARCHIVE_COMPRESSION | 4/4 | 4/4 | 0/4 | 4/4 | 0 |
| `4b4baeb2` | SYSTEM_TOOLING_OTHER | 4/4 | 4/4 | 1/4 | 4/4 | 0 |
| `6943a3e3` | DATA_PROCESSING | 4/4 | 0/4 | 0/4 | 4/4 | 4 |
| `a539b78a` | ARCHIVE_COMPRESSION | 0/4 | 0/4 | 0/4 | 0/4 | 0 |
| `bee558b4` | ARCHIVE_COMPRESSION | **4/4** | 0/4 | 0/4 | 0/4 | 0 |

完整 40 行配对矩阵见 `TASK121_PAIRED_TASK_ANALYSIS.csv`。

重点任务的学生 prompt SHA256 / `test_final_state.py` SHA256：

| 任务 | prompt SHA256 | verifier 源码 SHA256 |
|---|---|---|
| `952b8148` | `19297ed75b35783be84a1565c841b640d8a919f23a83164bccb677b19654764d` | `c2af933494d266be14d93227a2629ffb9a25e42a546ee4ea8b2b62cc7e75adc5` |
| `bee558b4` | `5f6e31fc8b97945793028fa9d466a6c03f743a250890d8c5c6ccb962c44e9579` | `8affce1d603784eeaee4fdbe4f6f89bfeeb86c9b69066fa6f3aa14030fc744f6` |
| `a01cdd99` | `2bd195eec483fc98ec688afd61f070c211842398c6ebb000dff98f596d087975` | `a0561071ed28f36593983a5a1b08fd76d6db0473a6367d9624126611a621dfda` |
| `a539b78a` | `b8a98fa0a7525d6f96397abb269e8f8420c980cc97ecf82c2c91c650bfcc1251` | `1df4409ebb2af0e55a41bcd025dab5ac92928bcc996cf6b97454e31e439d8a17` |

## 重点行为差异与证据边界

### `bee558b4`：新增成功与“搜索后形成正确报告”一致，但因果未完全证实

任务说明要求递归扫描 Markdown 文件，找到行尾空格/制表符，并将每条结果写成 `完整路径:行号:原始整行`；Verifier 要求严格格式。

只读检查的动作摘要显示：M3 在每个槽位执行一次以 `find` 启动的命令后即 `done`，reward 0；候选在每槽运行多轮搜索，最终动作使用 `find` + `awk` 生成 `FILENAME:NR:$0` 形式，再 `done`，reward 1。所有已记录 shell return code 均为 0。候选动作模板与任务要求更吻合，是结果差异的可信解释。

但轨迹没有保存 shell stdout、stderr、下一轮模型可见 observation，也没有保存本次 Verifier 的断言差异。因此不能证明候选确实观察到哪些行、生成文件的字节内容是什么，或哪一步导致 M3 失败。原始 assistant 输出仅在受控服务器只读处理；本报告和仓库不包含其原文。

### `952b8148`：候选与 M3 均未恢复；M0 完成了多文件 fallback

任务要求修改 YAML 新增服务器、更新 TOML 两个阈值，并创建固定格式的报告。提示正文写“six lines”，但展示内容及 verifier 实际要求均为五行；这是任务指令中的计数不一致，不能据此单独解释失败。

动作/returncode 记录显示：M0 的 `yq` 和 `sudo` 均返回 127，随后一次 `sed` 复合命令返回 0 并完成该槽；M3 多次回到 `yq`，夹杂 `sed`，最终均失败。候选尝试 `yq`（127）后转向 `sed`，但后两次 `sed` 返回 1，随后结束；其复合命令依赖 `&&`，首段非零会阻止后续 TOML 和报告写入。这个执行顺序与其 0/4 结果相符，也表明候选没有复现 M0 的有效 fallback。

由于没有保存真实 stderr/终端 observation 与最终文件快照，不能断言 `sed` 返回 1 的具体原因，也不能确认各次动作之后的文件状态。可证明的是命令程序序列、returncode 和最终 verifier reward；路径/表达式错误属于基于 action text 的推断。

### 其他持续失败任务

`a01cdd99` 要求复制两个包、构造具有精确键顺序和格式的 JSON manifest，并核验日志；候选 0/4，4 槽中 3 槽出现 parser failure。`a539b78a` 要求按参考 SHA256 检验两个文件，并写入三行精确报告；候选反复调用 `sha256sum`，命令文本中出现把 digest 写入状态位、或直接写入 `OK` 的不同尝试，但 0/4。两者也都是严格多产物/精确格式任务。

这些证据提示候选的失败集中在少数需要多文件状态与精确产物核对的任务；但这只是描述性模式，不足以证明“格式遵循”是唯一共同根因。尤其 `6943a3e3` 的候选 4/4 同时出现 4 次 parser failure，说明 parser failure 本身既非必然失败条件，也不能直接当作能力失败标签。

## 数据量与训练预算的混杂

候选源于 265 个 Action 样本、Task115 记录 34 个 Trainer global steps；旧 M2 使用 135 个 Action 样本，Task86 Recovery-03 记录 17 个 SFT 更新。两者均关联 M0 起点，但新旧数据量和更新预算同时变化，此外还有执行路径与训练运行差异。故本次不能将候选相对旧 M2/M3 的提升单独归因于“样本从 135 增至 265”。Task115 仍是训练合同失败作业；候选身份来自 Task116 的独立事后 Adapter 核验和 Task117 post-hoc CPU merge。

## 可支持的结论

1. 扩展 SFT 候选在这批反复使用的固定 DEV40 上为 28/40，事后核验高于 M3 的 24/40。
2. 对 M3 的四槽净增益全部来自 `bee558b4`；其余九题任务级结果相同。
3. 候选仍在三个任务上 0/4，包括 M0 4/4 的 `952b8148`；并非整体能力均匀提升。
4. 现有交互记录能支持少数动作序列对比，但缺少 stdout/stderr/observation/最终文件快照，不能完成逐步因果归因。
5. 这组 in-pool DEV 结果不能证明独立泛化，也不能单独证明扩展样本数的因果效果。

## 证据边界与执行边界

- Task120 原始封存文件没有修改；正式失败状态和已消费 Claim 不变。
- Task121 只读复核现有证据、读取历史 task prompt/verifier 源文件及服务器上动作文本作摘要，并运行本地 CPU-only 合同测试；没有运行任务命令、容器、Verifier、模型、生成、Merge 或评估。
- `TASK121_POSTHOC_DEV40_VERDICT.json` 是独立事后裁决，不是 Task120 completion receipt。
- 本地 Python 3.14.6 CPU 回归：Task121 12/12、冻结 Task118 24/24、冻结 Task120 27/27，合计 63/63 PASS；完整日志见 `evidence/TASK121_CPU_TEST_RESULTS.log`。
