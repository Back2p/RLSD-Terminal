# Task132｜单任务环境资格报告

**最终状态：`TASK132_SINGLE_ENV_QUALIFIED`**  
**范围：Task122 index 134 的单任务环境恢复资格验证；不是模型能力评估。**

## 结果摘要

Task132 使用冻结 Docker 镜像，按同一生产 runner 状态机完成了 Pristine、Reference-positive、Reset-01、Reset-02 四阶段。正式 Claim 已关闭，Summary 回读复验通过。

| 阶段 | 真实结果 | 裁定 |
|---|---|---|
| Pristine 初态 | 初态检查 3/3 通过；1 条 warning | PASS |
| Pristine Verifier | 4 项用例全部执行；4 failed、0 errors、0 skipped；其中 2 个断言失败、2 个为经 Task130 语义审计的预期目标输出缺失 | `VALID_NEGATIVE / reward=0` |
| Reference 初态 | 操作前初态检查 3/3 通过；1 条 warning；与 Pristine 快照一致 | PASS |
| Reference-positive | 冻结参考脚本 SHA 匹配；文件模式 `0600`，通过 bash 启动；退出码 0；Verifier 4/4 passed、0 errors、0 skipped | `VALID_POSITIVE / reward=1` |
| Reset-01 / Reset-02 | 两个独立新容器；规范化快照均与 Pristine 一致 | PASS |
| 最终回执 | 四阶段顺序、阶段事件、Summary 写入及独立回读验证均通过 | `TASK132_SINGLE_ENV_QUALIFIED` |

所有阶段的规范化快照 SHA256 均为 `8247b404662210d446aed571c460e7a3fb8d2466af3021b706713b2a703b084a`；原始快照文件 SHA256 均为 `a42b21f82afef89598a7fc8fcaa0c97060e5b62405c622e05b4d56d0283f5b01`。Reference 比较的是执行参考操作前的初态，不是操作后的任务状态。

## 执行身份与门禁

- Task132 执行代码提交：`84ce71bada55e6e76c92bf0273842b35f0681d59`；工作树干净。
- 工程基线：Task131 执行提交 `6e15404c2e15bc6029378b76c0f5300a8a379879`，最终交付提交 `ff04f77b9824b6a7108c9978315fd59094287676`。
- Task ID：`task_000000_f592bd63`，冻结顺序 index 134。
- 任务源树 SHA256：`354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245`。
- Docker Image ID：`sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`；本任务没有 build 或 pull。
- 冻结 Verifier 源 SHA256：`52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298`；测试 SHA256：`4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15`。
- 冻结参考脚本 SHA256：`c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef`。
- Runtime bundle manifest SHA256：`73be81ff20891696f98c840fcbc72b2839c58bd330ca81ab2762f71309dd67df`；runtime tree SHA256：`6d5b07748d8cee8f4cceb22a3e35785f296c035383c7a856792cc0aedf5a0fe6`。
- Docker 约束：每容器 1 CPU、2 GiB 内存、256 PIDs，`network=none`；GPU=0、无 privileged、无 Docker socket。
- Docker 根盘可用空间：运行前 `50,957,828,096` bytes，运行后 `50,957,815,808` bytes，净减少 `12,288` bytes；高于 40 GiB 下限。没有清理共享资产，Task132 容器最终残留数为 0。
- Task125 不可变证据与 Task130 历史运行目录均经回读确认未变化。

## 工程验证与预检迭代

正式 Claim 前，最终代码在服务器固定 Python 3.12.14 下通过 Task126–131 回归 174/174，以及 Task132 专项测试 10/10。随后使用同一提交重新完成真实 Docker 合成四阶段 E2E 和实际 Docker 装配探针；两份回执均绑定提交 `84ce71b…`，正式 preflight 也验证其身份一致。

早期预检发现并修正了两个工程问题：容器允许路径范围遗漏 `/home/user` 根路径，以及 Task132 调用参数改变导致旧 Task130 mock 回归不兼容。它们都发生在正式 Claim 创建前；没有启动正式阶段，也没有消耗 Task132 Claim。最终 preflight、E2E 与装配探针通过后，才创建唯一正式 Claim。

## Claim 与证据

- 唯一 Claim：`task132-20261022T082445Z-855ddce48933`，schema `TASK132_ENV_QUALIFICATION_CLAIM_V1`；`TASK132_FINAL_CLAIM_V1` 记录 `closed=true`。
- 正式 run root：`/mnt/data/ywj/task132_f592bd63_20261022/run`。该受控服务器目录保留原始 Docker 日志、快照及敏感测试输出；这些原文没有上传 GitHub。
- 最终 Summary 状态：`TASK132_SINGLE_ENV_QUALIFIED`；Summary SHA256：`6993629301067e305d737a2d803e3059bd0923a58b18e4a1a9caf4157861c8f6`。
- 事件链：`run_started=1`、`phase_started=4`、`phase_validated=4`、`run_completed=1`；events SHA256：`7263ced84cf31a0ee99fafd0d930ce15797dcdeff56ff3190dd2e3595f3002f9`。
- 最终 Claim 收据 SHA256：`fbea92d6be710983c2b2a9d1735cf2a054f8e61101c66e73f6bdd911eaefaecd`。
- 机器可读阶段结果见同目录的 Pristine、Reference、Reset 和 Claim 文件；`TASK132_CODE_AND_E2E_IDENTITY.json` 汇总代码、环境、preflight、E2E 与原始服务器证据身份。

## 结论边界与后续

Task132 证明的是这个被恢复的单一 Terminal 环境可重复启动、冻结 Verifier 能正确区分 Pristine 负例与参考解正例，且两次新实例能恢复一致初态。它不证明任何模型能力、迁移效果或 benchmark 泛化。

`f592bd63` 已用于多轮环境恢复、Verifier 语义审计和参考解验证，应继续标记为 **environment recovery canary**，从未来模型主评估集合排除。即使本次通过，也不能将其回填为独立测试分数。本任务不授权扩建其余环境，也不授权模型、GPU、训练、Merge、GRPO 或评估。

## 文件索引

- [执行代码与 E2E 身份](TASK132_CODE_AND_E2E_IDENTITY.json)
- [Pristine 阶段结果](TASK132_PRISTINE_RESULT.json)
- [Reference 阶段结果](TASK132_REFERENCE_RESULT.json)
- [Reset 阶段结果](TASK132_RESET_RESULT.json)
- [最终 Claim 收据](TASK132_FINAL_CLAIM.json)
- [交付文件 SHA256](SHA256SUMS.txt)
