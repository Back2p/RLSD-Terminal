# Task91 — Feedback-Driven Fallback Feasibility Gate

**结论：`NO_GO`。本轮没有足够的 TRAIN 证据支持一次新的 GPU/模型评估。**  
状态：`PAIRED_TRAIN_SUPPORT_ABSENT`；`RESET_SAFE=NO（未证明，按 fail-closed 处理）`；claims / model calls / GPU / endpoint evaluation 均为 0。

## 范围与方法

只读检查服务器 `lh4090-node031` 上三份已有 TRAIN provenance：Task86 M3→GRPO U5、Task88 B-v3（M0 初始化后 GRPO U20）及 Task89（M3 上 LR=3e-7 的 GRPO U5）。不把 B-v3 误称为未训练的 raw M0；本次核查到的三份资产中没有 raw-M0 的 TRAIN 轨迹。没有读取 DEV 轨迹、动作、task ID 或逐槽结果；Issue 中的既有总分仅作为背景，不参与触发器选择或阈值设置。

以冻结字段 `task_id × schedule_update × sample_index` 比较运行覆盖；另分别比较 rollout seed 序列和日志中的 action/observation transcript SHA。信号只从 `turn.observation_text` 的严格错误文本匹配，不把通用工作目录告警中的 “no such file” 误算为 shell 命令失败。`terminal_reward` 仅用于触发器的事后描述性检查，绝不是在线路由输入。

## TRAIN 证据

| 运行 | 更新 / rollout / task | TRAIN terminal reward | Parser 拒绝轨迹 | 其中 reward=1 / reward=0 | Parser 拒绝后有后续非空环境动作 | 严格 shell `command not found` 轨迹 |
|---|---:|---:|---:|---:|---:|---:|
| Task86 M3→GRPO U5 | 5 / 80 / 10 | 53/80 | 15 | 8 / 7 | 14/15 | 4（reward 1: 2；reward 0: 2）|
| Task88 B-v3，M0-init→GRPO U20 | 20 / 320 / 10 | 207/320 | 95 | 54 / 41 | 108/119 个拒绝 turn | 11（reward 1: 7；reward 0: 4）|
| Task89 M3→GRPO U5, LR=3e-7 | 5 / 80 / 10 | 56/80 | 15 | 12 / 3 | 18/18 | 2（reward 1: 2；reward 0: 0）|

三个运行均覆盖相同的 10 个 TRAIN task，且 Task86/89 与 Task88 的前五次更新各有 80 个共同 schedule keys。但它们不是同状态配对：完整 rollout sampling-seed 序列相同的 key 数分别为 Task86↔Task88 26/80、Task86↔Task89 34/80、Task88↔Task89 21/80；日志中的完整 action/observation transcript SHA 相同数仅为 1/80、2/80、1/80。相同 schedule key 或相同 reward 不构成同一状态下“切换策略会救回”的反事实证据。

## 候选信号与恢复安全

1. **Parser rejection：证据不足以作为 fallback 触发器。** 三个运行共记录 125 条包含明确 parser 拒绝的轨迹，其中 74 条最终 TRAIN terminal reward 为 1。拒绝 turn 的 `environment_action_text` 均为空（Task86 15/15、Task88 119/119、Task89 18/18），说明这些 turn 没有记录到实际执行的环境动作；多数拒绝后同一 rollout 仍继续发出动作。它证明 M3/当时策略有机会自行恢复，却没有证明换成另一个模型会更好。
2. **Shell command-not-found：不适合作为回退依据。** 20 个命中 turn 分布在 17 条轨迹中，11 条轨迹最终 reward 为 1；严格匹配例子包括 `jq`、`sudo`、`column` 等缺失命令。没有 exit/return code 字段来判断命令是否在部分副作用后失败；命令输出也不能证明任务状态可回滚。
3. **Permission-denied / invalid-action：本三份 provenance 中严格匹配均为 0。** 无正例可估计检出率或恢复率。

三份 provenance 的 turn 记录均无显式 exit/return-code 字段，且没有轨迹带 `environment_id`、reset receipt 或 environment-reset receipt。观察到 parser turn 后同一轨迹继续，不等于完成过 reset；shell 命令失败更不等于无副作用。因而对“同一环境可安全恢复”的证据门，结论为 **未证明（`RESET_SAFE=NO`）**。

## 判定与研究意义

唯一值得留作未来假设的操作，是在明确 parser rejection 且确认未执行环境动作时，让 alternate policy 接管**同一个会话上下文**。本轮拒绝将其升格为 GO：没有同一 prompt/state 下 M3 与 M0/Task89 的可比输出，没有证明在线切换模型时上下文与工具状态可以保持一致，也没有显示替代策略改善后续行动。raw M0 又缺少本次限定范围内的 TRAIN provenance。任一项都足以阻止授权；合并起来不支持浪费一次 GPU 评估。

**决定：NO_GO，不生成候选执行协议，不进行 GPU/模型评估。** 未来若要重新讨论，最小新增证据应是：在 TRAIN 环境中保留独立的环境实例/重置身份、逐命令 exit code 与副作用状态；对同一个冻结 TRAIN prompt/状态记录原策略与一个 alternate policy 的只读分支结果；明确证明 fallback 前后会话/工具状态一致。所有规则仍须 task-ID、reward、verifier、答案盲化。

本结论只是否定“现有证据足以批准该反馈回退评估”，不是断言回退机制永远无效，也不是 GRPO/RLSD 算法结论。Task86/88/89 旧训练现场均未改写；未启动模型、未调用 GPU、未评估 DEV/blind。

## 证据来源与完整性

| 只读输入 | 字节 | SHA-256 |
|---|---:|---|
| `/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/metrics/provenance.jsonl` | 4,173,276 | `84a846973b38ffd93d2325cafdf348491b67cc8ecbead9a9a2371e53fb28bb3c` |
| `/mnt/data/ywj/task88_grpo_20261018/runs/task88_m0_direct_grpo_u20_v3/metrics/provenance.jsonl` | 20,904,815 | `dfd0310e714f8bbd9d3669d6bc3f9fff32261c00ce9ef9d24c9a7ff19da9bbca` |
| `/mnt/data/ywj/task89_m3_lr3e7_20261019/runs/grpo_m3_lr3e7_seed17_u5/metrics/provenance.jsonl` | 3,870,850 | `0cce7b42d4763fbf2559d3f9a13d0f9903633821d76a690f3ff5cd499199d6f2` |

可复算聚合见同目录 `TRAIN_AUDIT_SUMMARY.json`；严格匹配实现及 CPU 负例测试分别见 `task91_train_feedback_audit.py`、`test_task91_train_feedback_audit.py`。测试为 **3/3 PASS**，只验证聚合/排除误匹配行为，不代表真实环境 reset 或 fallback 已验证。
