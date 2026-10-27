# Task102｜10个任务能力案例档案

来源：同一固定DEV40的逐任务summary及可恢复trajectory/journal字段。数值为成功槽数/4；四槽不是四个独立任务。除特别注明外，机制解释因缺完整observation及verifier失败receipt，均为候选。

| 短ID | 任务族 | Qwen3-8B | M0 | M2 | M3 | Flash | V4 Pro | 观察与可检验问题 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 952b8148 | DATABASE_OPERATIONS | 0 | 4 | 0 | 0 | 4 | 4 | M0/API成功，M2/M3/Qwen失败；样例有缺少`yq`后的fallback差异（PARTIAL），检查工具不可用后的替代与状态校验。 |
| 08d6deda | SYSTEM_TOOLING_OTHER | 0 | 0 | 0 | 4 | 2 | 4 | M3/V4成功；Flash有成有败。某Flash槽先探测`ss`再找替代（PARTIAL），检查工具发现与fallback。 |
| a01cdd99 | ARCHIVE_COMPRESSION | 0 | 0 | 0 | 0 | 2 | 0 | 仅Flash 2/4；一个V4槽有8次`length`终止及8次parser事件（PARTIAL），检查生成上限/动作协议。 |
| 1d4e5ca1 | SYSTEM_TOOLING_OTHER | 4 | 4 | 4 | 4 | 4 | 4 | 六模型全4/4（VERIFIED结果），作为共同成功控制；为何易解仍未知。 |
| 665388ba | DATA_PROCESSING | 0 | 4 | 4 | 4 | 4 | 4 | 除Qwen外均4/4（VERIFIED结果）；适合作正向控制，不能倒推算法机制。 |
| 3e3b1919 | ARCHIVE_COMPRESSION | 4 | 4 | 0 | 4 | 3 | 4 | M2为0/4，其他本地策略M0/M3/Qwen为4/4；Flash3/4、V4 4/4。M2与后续策略在本题差异明显，失败机制未知。 |
| 4b4baeb2 | SYSTEM_TOOLING_OTHER | 4 | 4 | 1 | 4 | 2 | 4 | M2为1/4，M0/M3/Qwen/V4为4/4，Flash2/4（VERIFIED结果）；强API也非逐题必胜。 |
| 6943a3e3 | DATA_PROCESSING | 0 | 0 | 0 | 4 | 3 | 4 | M3/V4 4/4、Flash3/4，其他0（VERIFIED结果）；值得查M3有效行为是否可迁移。 |
| a539b78a | ARCHIVE_COMPRESSION | 0 | 0 | 0 | 0 | 3 | 4 | API成功，本地为0；M3代表样例路径前缀不同并rc非零（PARTIAL），需核验真实工作目录与verifier目标。 |
| bee558b4 | ARCHIVE_COMPRESSION | 4 | 0 | 0 | 0 | 4 | 4 | Qwen/API成功，本地M0/M2/M3失败；样例命令输出格式不同（PARTIAL），需比对终态文件和断言。 |

## 代表轨迹核查清单

### 952b8148：工具缺失后恢复（PARTIAL）
M0代表槽：`yq`返回127，安装动作同样返回127，随后改用`sed`，最终reward=1。M3样例：`yq`返回127后用`sed`，之后再选`yq`，最终reward=0。V4代表槽检查文件并用一次`sed`成功。需补模型看到的stderr/observation、文件内容、 verifier要求和receipt。

### a539b78a：路径根假设（PARTIAL）
M3一个命令路径含`/mnt/data/ywj/home/user/verification.log`且rc=1；Flash/V4样例使用`/home/user/...`。需核对容器pwd、mount、任务cwd、stdout/stderr及verifier目标路径；单凭路径形状不能定因。

### bee558b4：输出结构契约（PARTIAL）
M3代表命令为`find ... -exec sed -n ...`；Qwen样例用`awk`输出文件名/行号；V4用`grep`。尽管分数明显不同，缺最终文件和verifier断言，故是否是输出格式问题未知。

### a01cdd99：生成与解析边界（PARTIAL）
一个V4槽8 turns、8次parser event、turn均以`length`结束且无可解析动作；一个Flash样例查看历史后用`cp/cmp`和sha256成功。需对齐原始输出、token上限、parser跨度和其余槽位，不能把代表槽推广到整题。

### 08d6deda：替代工具探索（PARTIAL）
一个Flash槽`command -v ss`返回1，随后尝试`netstat/lsof`与`/proc/net/tcp`，reward=0；M3本题4/4。缺实际工具输出、环境状态与verifier判定。

### 665388ba：正向控制（VERIFIED结果）
M0/M2/M3/Flash/V4均4/4、Qwen 0/4。可用于对照共同成功，不足以判断成功来源。

## 归因约束

- “未根据错误反馈修正”需保存模型可见的具体反馈及其后续动作。
- “命令执行成功但任务失败”需终态文件/状态和verifier receipt；rc=0不等于任务完成。
- Parser事件可能在后续turn恢复，不得把事件数当失败轨迹数。
- 每题4个槽用于定位，不应冒充4个独立任务。
