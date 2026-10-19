# Task93 preclaim 门禁报告

状态：`READY_FOR_CONDITIONALLY_AUTHORIZED_TASK93_EVALUATION`。这只是 Issue #8 的阶段 A closeout，不表示 Task93 claim 已创建或评估已开始。Task92 原 claim 已消耗并永久封存；Task93 claim、Task93 evaluator run root 均 absent。

## 绑定身份

- GitHub repo/branch：`Back2p/RLSD-Terminal` / `codex/task93-core-disk-gate-20261019`。
- 运行源码 commit：`beb8ee52be211543885145a493948c8b70d39218`（从该 commit 反向读取的 adapter/test 与本机及服务器 bytes 一致）。
- Task93 adapter SHA256：`74d7fce2f209d43f6fb6e03188063f92dc1ad709427ace660eff4dbbfff6927f`。
- 真实 core regression SHA256：`b3309898439872ce28e0389b7414ca90384eb4c8ca0279049f984a747d5edeea`。
- N20 core SHA256：`bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`；Task86 harness SHA256：`3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`。
- 候选 tree SHA256：`da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0`；40-slot manifest SHA256：`abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`。
- Task92 aborted claim SHA256：`cb7c6657ba97dea4f12c5ecaae861e71efd9d29adb2ea912c8f5904796795e0e`。

## Phase A 门禁

| 门 | 结论 | 证据 |
|---|---|---|
| Task92 真实失败链与 Task90 对照 | PASS | 真实 core `run_base()` 的持久字段缺失复现；Task90 同 core/64 GiB guard 原 preflight 正控通过 |
| Task93 真正下游 resource predicate | PASS | 相同 `run_base()` 在真实值下通过到 line 427 前的安全 trace 边界；低磁盘/身份错配均拒绝 |
| candidate/token/prompt/model | PASS | tree/config/tokenizer SHA 与冻结一致；10-task prompt IDs 等于 M3；CPU native Qwen3 load pass |
| runtime/source binding | PASS | Python 3.12.14、SkyRL `fc591709...` clean；Task93 source commit 与 server file SHA 对齐 |
| 资源门 | PASS（需 launch 前刷新） | 780532932608 B free；128 GiB reserve；643093979136 B projected；64 GiB floor；RAM 526736039936 B；8 GPU 0 MiB、compute PID 空 |
| one-shot/run-root | PASS | Task93 claim/run root absent；Task92 claim 原样保留；无 RUN_STARTED |

## 评估边界（若进入 Phase B）

唯一候选仍是 `FP32(0.75*M3+0.25*M0)`，不重新插值、不搜索 alpha。只复用 Task86 冻结 40 slots、seed 311/313、H8、原 SIF/source/verifier、原 prompt 和解码设置；最多 40 trajectories / 320 generation requests。训练、optimizer、critic、teacher、checkpoint、额外 endpoint 均为 0。达到 ≥25/40 才称为这批重复观察 DEV 上超过 M3 24/40；不是 blind、泛化或 RLSD 方法证据。

## Launch 前最后检查与停止规则

在同一个 Task93 launcher 中，claim 前将重新检查：代码与 preflight SHA、候选/manifest/SIF/verifier身份、8 个冻结 GPU UUID、GPU 显存与 compute PIDs、RAM、`free >= 128 GiB + 64 GiB`、Task93 run root 与 claim absent、Task92 claim unchanged以及 dispatch 截止时间。失败则不写 claim；通过则 exclusive+fsync 创建一次 Task93 claim，紧接着调用同一冻结 evaluator。claim 后任何失败都保留现场并停止，不重试、不 resume、不重 dispatch。

执行时间边界：2026-10-20 02:00 CST 后不启动；07:00 CST 停止实验。CPU 阶段计数：Task93 claim=0，GPU model calls=0，generation=0，optimizer=0，evaluation trajectories=0。
