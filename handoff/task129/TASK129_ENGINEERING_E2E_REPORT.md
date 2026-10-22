# Task129：Verifier 结构化判分与 Docker 工程端到端报告

## 结论

`TASK129_ENGINEERING_E2E_PASS`。阶段 A 的历史输出校验、阶段 B 的结构化判分合同、阶段 C 的真实冻结 Docker 镜像合成端到端测试，以及正式运行前的实际装配探针均通过。工程门禁没有解决正式 Pristine 的判分有效性问题；正式资格运行已按条件授权启动，但因 Pristine 无合法 reward 而停止。

## 冻结身份

- Task129 最终代码提交：`7bf72a46045a93010fe086f209a21d02483f03b6`，独立分支 `codex/task129-structured-verifier-20261022`。
- Task128 基线：`7c96a8dd5f5ecd6f0396347c60db6f993d29abbf`。
- Docker 镜像：`sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`，Ubuntu 22.04 / amd64；未 build、未 pull。
- Task 源树 SHA256：`354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245`。
- Runtime bundle manifest SHA256：`1c31fcf7dd88e82dc694b7d3606df724eae6440c9edc4d1f1b76b58d6d716df2`。
- pytest 依赖树 SHA256：`49797191ffced4c21c1132327f8771c73ab68d6c3db54cc2afcb47cea481a1af`。

## 固定服务器 CPU 回归

固定 Python 3.12.14 下共运行四套回归，全部 PASS：Task126 22 项、Task127 22 项、Task128 29 项、Task129 38 项，合计 111 项。原始日志为 [`TASK129_FIXED_PYTHON_CPU_TESTS.log`](evidence/TASK129_FIXED_PYTHON_CPU_TESTS.log)，SHA256 `5b07b26139a771621a7b4aefff81e57ca00bf42df80967eaca9a6bb4dd220222`。

## 真实 Docker 合成 E2E

十个场景均在冻结镜像中经实际挂载参数、真实 Python 3.12.15、pytest 8.4.1、Task129 adapter 和 reward 输出路径执行。每个容器 `--network none`、CPU 1 核、内存 2 GiB、PID 上限 256、无 GPU、无 privileged、无 Docker socket；所有容器均已移除。

场景覆盖：全通过→1、全 AssertionError→0、collection error、import error、用例数不足、JUnit 缺失、JUnit 损坏、warning、退出码不匹配、摘要不匹配。无效场景均未写 reward。完整的脱敏结构化结果见 [`TASK129_DOCKER_E2E_RESULTS.json`](TASK129_DOCKER_E2E_RESULTS.json)。

Task128 历史 stdout SHA 在服务器固定 Python 下再次匹配，唯一摘要得到 4 failed / 2 warnings / 0 errors。该检查没有更改 Task128 原始文件或结果。

## 正式运行前装配探针

生产挂载构造器生成的实际容器参数已在新容器中验证：阶段脚本、初态脚本、测试文件、只读依赖挂载和 0600 参考脚本均存在且可读；所有冻结哈希和 Python/pytest/uv 版本匹配。探针没有运行任务快照逻辑、参考解或 Verifier，容器已退出且无残留。探针 receipt SHA256：`9d10b40073f5daae3709eddc7a71a80d66ea4df0f6893ba97a9998f320ab5b04`。

## 资源与隔离

工程 E2E 前后 Docker 根盘可用空间分别为 50,983,845,888 与 50,983,825,408 bytes，净减少 20,480 bytes；高于 40 GiB 硬门槛。没有构建或拉取镜像、没有 GPU/模型、没有评估 Claim。正式阶段结束后 Task129 名下容器为 0；Task128 stdout SHA 仍与冻结值一致。

## 不能据此推出的结论

CPU 回归与合成 Docker 结果只验证工程判分接口，不证明冻结任务环境已通过资格验证。Task129 的正式运行状态见 [`TASK129_ENV_QUALIFICATION_REPORT.md`](TASK129_ENV_QUALIFICATION_REPORT.md)：Claim 已消费，Pristine 结果无效，Reference 和 Reset 未运行。
