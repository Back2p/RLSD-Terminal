# Step3 DEV40 R4 结果

状态：`DEV40_COMPLETE`

## 结果

R4 在冻结的 Task86 DEV40 上完成 **28/40（70.0%）**。40 个目标槽位全部到达 `environment_done`，与冻结 manifest 中的 40 个 `(task_id, eval_seed, eval_slot)` 按顺序逐项一致，40 个槽位唯一。固定 Verifier 汇总与轨迹文件一致。

| Task ID | 任务族 | 成功 |
| --- | --- | ---: |
| `task_000000_952b8148` | DATABASE_OPERATIONS | 4/4 |
| `task_000000_08d6deda` | SYSTEM_TOOLING_OTHER | 4/4 |
| `task_000000_a01cdd99` | ARCHIVE_COMPRESSION | 0/4 |
| `task_000000_1d4e5ca1` | SYSTEM_TOOLING_OTHER | 4/4 |
| `task_000000_665388ba` | DATA_PROCESSING | 4/4 |
| `task_000000_3e3b1919` | ARCHIVE_COMPRESSION | 4/4 |
| `task_000000_4b4baeb2` | SYSTEM_TOOLING_OTHER | 4/4 |
| `task_000000_6943a3e3` | DATA_PROCESSING | 0/4 |
| `task_000000_a539b78a` | ARCHIVE_COMPRESSION | 4/4 |
| `task_000000_bee558b4` | ARCHIVE_COMPRESSION | 0/4 |

汇总：28 个成功槽位、12 个未通过 Verifier；153 次模型调用；18 次 parser failure；0 次 runtime failure、0 次 timeout。R4 退出码为 0，运行结束后授权的 4 张 GPU 均为 0 MiB、0% 利用率，未见 compute process。

## Token 截断说明

18 个生成响应以 `finish_reason=length` 在冻结的 4096-token 上限结束；这些原始响应都没有闭合 `<command>` 或 `<action>` 标签，并与汇总中的 18 次 parser failure 对应。它们没有被当成有效 Action；部分 episode 随后继续交互并由 Verifier 判为成功。最终 28/40 是冻结协议下的 episode 级 Verifier 结果，但应同时报告这 18 次截断，不能解释为无截断条件下的模型能力上限。

## 科学解释边界

- Step3 的 28/40 与历史扩展 SFT 的 28/40（70%）数值相同；历史旧 M3 参考为 24/40（60%）。后两者是历史参考，不是本次重新配对运行。
- `INIT_IDENTITY_UNPROVEN` 保持不变：重建初始化权重尚未证明与历史 70% 扩展 SFT 字节身份相同，因此这些差值不能归因为 Hindsight+RLSD 的因果增益。
- 这是被反复观察的 Task86 DEV40 开发集，不代表盲测或外部泛化。
- R1/R2/R3 的 `NOT_RUN` 与已消费状态不变。R4 已完整完成，授权不允许因分数或截断结果重跑，也未创建 R5。

## 冻结身份

- Run ID：`task117-v12-step3-dev40-r4-20261026`
- 执行提交：`ca33cac2224bdec532294a05450dba55fa9727ae`
- 分支：`codex/step3-autonomous-dev40-r4-20261026`
- Runner SHA256：`7a902d6aea733f51f6f5fbd8109bca9e4f5a642d9d3db995fee492554df7cd49`
- Config SHA256：`a313e2fadad774e69721b8ab659bf52b0c41639c3516961a0809e7091e2f8a06`
- DEV40 Claim SHA256：`409798dda29a6268d468ab764d7d026f737428127a71fae8039d1c88c74dcdf7`
- 评估 manifest SHA256：`2f51bf2ff5cc17ba27eac5a9834395e9e3c700fa8a04ff835ce9201acb073f5c`
- Step3 权重 SHA256：`2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`
- Step3 导出 manifest SHA256：`dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e`
- GPU Runtime Qualification：Q4，BF16/TP=4；R4 使用其已核验的 GPU UUID ↔ worker/rank 映射。

## 原始证据

服务器运行目录：`/mnt/data/ywj/task117_v12_step3_dev40_r4_20261026`

| 证据 | SHA256 |
| --- | --- |
| `run/summary.json` | `d2ac9ff9e23e5f5c523b9dd9061b2580f828391136b3d100473dac15c6971100` |
| `run/trajectories.jsonl` | `4080b718ac4444e403b6eb5c608a6fb4f30c2855302772978e34344ace9f8b06` |
| `run/assistant_outputs.jsonl` | `7606bdb27df0b11cd64adbd197d6060a9e01d3b632274db6527416a72fe57c30` |
| `run/events.jsonl` | `c0b71914a784aef285b96442046b6752a5605ce3d3917bc2563125602261f67a` |
| `run/RUN_STARTED.json` | `25d4a4e25bb93175be799bcc7e2ef38e2491f1b509994ce202c4a696e6daa781` |
| `status/DEV40_CLAIM.json` | `409798dda29a6268d468ab764d7d026f737428127a71fae8039d1c88c74dcdf7` |
| `status/STEP3_DEV40_MANIFEST.json` | `2f51bf2ff5cc17ba27eac5a9834395e9e3c700fa8a04ff835ce9201acb073f5c` |

Launcher log：`/mnt/data/ywj/task117_v12_step3_dev40_r4_launcher_20261026.log`；退出码文件：`/mnt/data/ywj/task117_v12_step3_dev40_r4_launcher_20261026.exit_code`（`0`）。
