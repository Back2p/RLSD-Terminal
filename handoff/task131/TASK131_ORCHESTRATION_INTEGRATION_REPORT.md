# Task131｜宿主编排全链路工程验收报告

**最终状态：`TASK131_FULL_ORCHESTRATION_ENGINEERING_PASS`**

**范围：工程验证；未创建正式 Claim，未运行冻结任务 Verifier 或冻结参考解。**

## 结果摘要

Task131 修复并验证了 Task130 暴露的宿主阶段编排接口问题。正式 runner 与合成 E2E 现在共用同一个 `orchestrate_four_phases()` 状态机：按固定顺序执行阶段、校验实际返回身份和结果、先持久化阶段结果再写 `phase_validated` 事件，并且只有四阶段及 Reset 比较全部通过后才能写入并重新读取校验 summary。

| 验收项 | 结果 |
|---|---|
| Task130 封存 Pristine 证据只读回放 | PASS：生产 `validate_stage()` 接受完整证据为 `VALID_NEGATIVE / reward=0` |
| Task126–130 + Task131 固定服务器 CPU 回归 | PASS：Python 3.12.14，6 个套件，174/174，全部返回码 0 |
| 真实 Docker 合成四阶段 E2E | PASS：Pristine → Reference → Reset-01 → Reset-02 |
| 宿主阶段验证和事件链 | PASS：4 个开始事件、4 个验证事件，顺序一致 |
| 最终合成 summary 写入及回读复验 | PASS：`TASK131_SYNTHETIC_ENGINEERING_PASS` |
| Docker 资源与清理 | PASS：CPU-only、network none、无 build/pull、无残留容器；Docker 根盘增加 8 KiB |
| 正式 Claim / RUN_STARTED | 未创建 |
| 冻结任务 Verifier / 冻结参考解 | 未执行 |
| 模型、GPU、正式环境资格 | 未运行；不在本任务结论范围内 |

固定服务器测试分项为：Task126 22 项、Task127 22 项、Task128 29 项、Task129 38 项、Task130 50 项、Task131 13 项，合计 174 项。原始日志见 [cpu-tests.log](evidence/docker_e2e/cpu-tests.log)，SHA256 为 `7236b1af2e5fd8a1e79904d8fe1d7972743d07233b8127a0cd3f86393504c402`。

## Task130 历史证据回放

回放输入根目录为服务器上的 Task130 原始运行目录。Task131 根据冻结清单先后核对 Claim、RUN_STARTED、PRECHECK、FAILURE、事件、Pristine 初态输出、结构化 Verifier 证据和 reward 文件的 SHA256；调用生产 `validate_stage("pristine", ...)` 重新消费这些只读文件。

回放结果：4 个冻结测试用例身份完整；JUnit、stdout、退出码、adapter receipt 和 reward 文件相互一致；adapter 状态为 `VALID_NEGATIVE`，reward 为 `0`；初态测试为 3 passed、0 failed、0 errors。回放前后受审文件哈希一致。Task130 仍是 `FAILED / ONE_SHOT_CONSUMED`，原始 `summary.json` 仍不存在；没有新增 `phase_validated` 事件，也没有补写 Task130 完成回执。

回放机器结果见 [TASK131_TASK130_EVIDENCE_REPLAY.json](TASK131_TASK130_EVIDENCE_REPLAY.json)。这是 Task131 的离线工程回放记录，不是 Task130 的追认结果。

## 合成 Docker 四阶段 E2E

执行代码提交：`6e15404c2e15bc6029378b76c0f5300a8a379879`。服务器工作树干净，固定 Python 为 3.12.14；容器复用已存在镜像 `sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`，容器 Python 为 3.12.15，pytest 为 8.4.1。pytest 依赖树 SHA256 为 `8093dc52de4da92d1f75ee64ff32bfb661e53be1e8b7e62b8c61ae00914008f8`。

合成阶段结果：

| 阶段 | 实际验证 | 结果 |
|---|---|---|
| Pristine | 真实 pytest 与 adapter 执行 4 个合成用例 | `VALID_NEGATIVE / 0` |
| Reference | 在新容器执行仅含合成输出的脚本，再运行同一合成 Verifier | `VALID_POSITIVE / 1` |
| Reset-01 | 独立全新容器生成规范化快照 | 与 Pristine 相同 |
| Reset-02 | 另一独立全新容器生成规范化快照 | 与 Pristine 相同 |

合成 reward 仅用于验证工程判分链，不是任务成绩。四阶段使用真实 Docker 容器、实际 pytest/adapter、生产挂载构造器、生产 `validate_stage()` 和共享宿主状态机。Docker 容器限制为 1 CPU、2 GiB 内存、256 pids、`network=none`；没有 GPU、`--privileged`、Docker socket、build 或 pull。

E2E 产生 4 个 `phase_started` 和 4 个 `phase_validated` 事件，Reset 三次快照比较全部为 true。最终 summary 以独立文件写入，重新读回后再次调用 summary validator。Docker 根盘空间从 `50,983,514,112` bytes 变为 `50,983,505,920` bytes，净变化 8,192 bytes；任务标签下容器数为 0。

机器结果见 [TASK131_FULL_PIPELINE_E2E_RESULTS.json](TASK131_FULL_PIPELINE_E2E_RESULTS.json)；实际合成阶段 summary、事件、阶段回执、pytest/JUnit、adapter 输出及 Docker 日志保存在 [evidence/docker_e2e](evidence/docker_e2e/)。生产 runner 的 `validate_engineering_e2e_receipt()` 已在服务器固定 Python 下成功消费这份 E2E 回执，并在本地对同一文件再验证一次。

## 工程调试记录

首次合成 E2E 发现返回阶段名为 `engineering-pristine`，与生产状态机要求的 `pristine` 不一致；状态机在验证前拒绝后续阶段。第二次发现合成运行目录没有预建阶段回执的父目录，导致 pristine 阶段验证成功后无法持久化阶段结果。两次均为 Task131 合成工程尝试，没有正式 Claim；均保留在 [engineering_attempts](evidence/engineering_attempts/)，随后修复并增加了阶段身份负向测试。第三次 E2E 在最终执行提交上完整通过。

这两次失败说明工程 E2E 确实覆盖到了之前 CPU 组件测试没有覆盖的真实挂载和宿主落盘边界。它们没有改变 Task125–130 的任何运行记录。

## 身份与证据边界

- 基线：`c6e2732d3f9e559f843b6870b7b68f3d18c6f935`。
- Task131 执行代码提交：`6e15404c2e15bc6029378b76c0f5300a8a379879`。
- E2E 收据记录的 source checkout 干净且精确指向该提交；其 runtime manifest、主机运行时代码、测试源码、服务器 CPU 日志、合成 summary 和 events 均按 SHA256 绑定。
- 最终交付包在执行提交之后仅增加报告和已生成证据；没有修改执行代码。执行收据仍绑定上述执行代码提交。
- Task130 历史运行仍为 `FAILED / ONE_SHOT_CONSUMED`；Task131 的合成通过不代表 `task_000000_f592bd63` 已获环境资格。
- 本结论不授权新 Claim、正式 Pristine/Reference/Reset、其他候选任务构建、模型/GPU、训练或评估，也不自动进入 Task132。

## 文件索引

- [生产接口合同](TASK131_PRODUCTION_INTERFACE_CONTRACT.md)
- [Task130 只读回放结果](TASK131_TASK130_EVIDENCE_REPLAY.json)
- [合成四阶段 E2E 结果](TASK131_FULL_PIPELINE_E2E_RESULTS.json)
- [服务器 CPU 测试结果](TASK131_CPU_TEST_RESULTS.json)
- [原始服务器 CPU 日志](evidence/docker_e2e/cpu-tests.log)
- [文件 SHA256 清单](SHA256SUMS.txt)
