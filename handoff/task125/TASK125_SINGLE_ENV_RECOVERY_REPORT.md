# Task125｜单任务 Docker 环境恢复报告

状态：`ENV_NOT_QUALIFIED`

## 结论

Task125 成功构建了专用 Ubuntu 22.04 / `linux/amd64` 镜像，并在修复版镜像中实际运行了冻结 Verifier。Pristine 负向控制的四项断言均执行，reward 为 0；但 Reference-positive 在调用 Verifier 前因参考脚本不可执行而以 126 退出。按 fail-closed 规则，未运行 Reset，不能将该环境列为合格。

本报告保留 `reference` 阶段失败，不重跑、不修正权限后补跑。Task125 没有创建模型评估 Claim，也没有运行模型或 GPU。

## 冻结输入与环境身份

- 任务：`task_000000_f592bd63`，Task123 index 134；来自 Task122 预注册候选，不依据 reward 选择。
- Task123 冻结源树 SHA256：`354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245`。
- 关键任务、Verifier 和参考文件 SHA256 见 `TASK125_ENV_IDENTITY.json`。
- 原 Dockerfile 的 `ubuntu:22.04` 标签解析为镜像站 `docker.m.daocloud.io/library/ubuntu@sha256:0a9887931b0e38af2e3487ed39e29436b0535c4f3f52e57745baaf79d1898956`，平台 `linux/amd64`。这是镜像站提供的 digest；本轮没有证明 Docker Hub 与镜像站的 registry digest 关系。
- 初版任务镜像：`sha256:a1c6eff816534879fdc906d334f8d9c089fbb67953f625e69947b750490ed7af`，50,011,903 bytes。
- 定向修复镜像：`sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`，182,215,002 bytes。镜像标签、依赖和差异见构建回执。
- 该镜像是新建环境，不能冒充已丢失的历史 SIF，也不继承旧镜像资格。

## 阶段结果

| 阶段 | 结果 | 证据与边界 |
|---|---|---|
| 初版构建 | 成功 | Docker build 退出码 0；镜像 50,011,903 bytes。 |
| 初版 Pristine | 无效尝试 | 初态自检 3/3；Verifier 依赖安装遇到 GitHub 下载错误，`uvx` 未运行。脚本仍写 reward=0，因此该 reward 不作为验证结果。 |
| 一次定向运行时修复 | 构建成功 | 在隔离构建阶段编译官方 Python 3.12.15 源码，并从 PyPI 安装 `uv==0.9.5`；冻结 `tests/test.sh` 和 Verifier 断言未修改。 |
| 修复版 Pristine | 负向控制已由原始输出核实 | 实际使用 Python 3.12.15、pytest 8.4.1；4 项 Verifier 断言均执行并失败，2 条 pytest cache 只读警告，reward=0。包装器因 pytest 汇总行含 `2 warnings` 而留下 `NOT_QUALIFIED` 标记。该标记和原始日志均保留；只读复核原始 stdout 后确认结果符合预期，没有重跑。 |
| Reference-positive | 失败，停止 | 冻结参考脚本以可执行文件方式启动；受控副本权限为 `0600`，容器返回 126：`Permission denied`。Verifier 没有运行，reward 不存在。 |
| Reset 两实例 | 未运行 | Reference 未通过即按 fail-closed 规则停止。 |

### Reference 失败定位

冻结源文件 `solution/solve.sh` 的模式为 `0644`；为保护参考材料复制到服务器后的模式为 `0600`。容器 runner 执行 `/task125/solve.sh`，而非 `bash /task125/solve.sh`，因此 shell 未能启动该文件。内容 SHA 与冻结参考文件一致，失败发生在参考操作执行前。没有用 chmod 或替代命令补跑，因为本任务的一次定向修复额度已使用，且该 Reference 控制已经消耗。

这是 Task125 执行器/权限装配失败，不证明任务环境或 Verifier 不可用；但由于 Reference-positive 未完成，整体资格仍是 `ENV_NOT_QUALIFIED`。

## 资源与共享 Docker 影响

- Docker 根盘执行前基线：约 50,996,224,000 bytes 可用（约 47.5 GiB）。最终快照：50,994,438,144 bytes 可用（约 47.5 GiB）；相对基线减少约 1.70 MiB，仍高于 40 GiB 下限约 7.49 GiB。
- 磁盘守护器在构建和容器运行期间监测根盘；没有触发 2.25 GiB 停止阈值或 44 GiB 预警下限。任务没有调用任何 prune、删除、迁移或共享缓存清理。
- 两个任务镜像分别为约 50 MB 和 182 MB。Docker 全局 `system df` 从任务前的 30 个镜像 / 383 个缓存对象 / 77.81 GB 缓存，变化到当前 33 个镜像 / 400 个缓存对象 / 79.35 GB 缓存。共享 daemon 的聚合缓存增量不能完全归属到 Task125；没有删除任何缓存。
- `/mnt/data` 当前可用约 709.97 GB；Task125 私有目录约 55.6 MB。与较早快照相比的文件系统总量变化不能归因于 Task125，也不能推断个人配额。此前未发现可查询的用户/项目配额工具或挂载配额标记。
- Task125 专属容器均已退出/自动移除；没有运行模型、GPU、训练、生成请求或评估。

## 交付边界

原始 build、容器 stdout/stderr、参考解和逐项测试输出仍保存在受控服务器目录 `/mnt/data/ywj/task125_f592bd63_20261022/`；其 SHA256 列于 `TASK125_PRIVATE_EVIDENCE_SHA256.txt`。本分支交付文件的 SHA256 列于 `SHA256SUMS.txt`。Git 分支不上传参考解、Verifier 真值文件或原始任务输出，避免泄漏候选测试池内容。

本次只证明：固定候选可基于 Ubuntu 22.04 构建；修复后的镜像可执行真实 Pristine Verifier。它没有证明 Reference-positive、reset 稳定性或模型 held-out 评估可用。Task122 的整体独立测试池状态继续为 `INDEPENDENT_POOL_NOT_READY`。
