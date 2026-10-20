# Task108｜执行前门禁与运行时身份

## 结果

**最终执行前门禁：PASS。** 依据 Task107 的隔离修复，在一个全新的运行根中执行唯一的 `certified_reference_positive` 控制。没有运行 Pristine、模型、API、GPU、训练或 DEV40。

## 冻结身份

| 项目 | 核验值 |
|---|---|
| Task107 基线 | `1c85c63aa651b4b6cbf410a677b4b4001ff5c811` |
| Task108 执行器 commit | `4b59636bae33553aee7754c6f247d172f573b112` |
| Task108 runtime bundle SHA256 | `cb8db592b37bc7d30a98e7a34c5f2e91d931a5c71644deaac4f68b4a6de6f89f` |
| 任务 | `task_000000_1ae11682`，冻结 TRAIN10 顺序 2/10；heldout overlap=false |
| SIF | `083d7d4285ecfaa7f17d6ff021a4c7bd184dffbf064ebe6f14fc4cee008bc2ee`，110,850,048 bytes |
| Task source commit / tree | `99f4c74b75faacf21e53d3dc01df170902e924cb` / `99f84e1450bca0660b8a3b2e01a5fd0e22f1b1681bd01d8a486f4e51451ec474` |
| Verifier tree | `0dde61d9e798453881eb4c0ce7e00bd0e94aefdc758cae7b62898f0d969c21e0` |
| 认证参考 rollout | `d28d81d96c75444db9af87095a1865e1`；两轮响应、一个 command 后 done |
| 参考 command SHA256 | `fabe6531b35b9ef9671530e3fce86dcf1526be972a320799d295ef583da218b0` |

## 运行环境与资源

- Python：固定环境 `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`，3.12.14；解析后的解释器身份也与冻结 3.12.14 一致。
- Apptainer：`1.5.3-3.el8`，非 SUID；`/dev/fuse`、subuid/subgid 与 rootless 配置检查通过。
- pinned SkyRL：commit `fc591709e31e215c0147db748cb03208bb1c9e8b`，原文件 SHA256 `1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b`。Task104/105 三个补丁应用成功；Task108 qualification SHA256 为 `6d4e9063f96cfd32b89555c1a5ef2f16d23149ebac551aa462b2cbb625888fe5`，qualification 阶段启动环境 0、推理 0、模型加载 0。
- Claim 前磁盘可用 `730,070,646,784` bytes，保护线 `5,368,709,120` bytes；MemAvailable `526,158,602,240` bytes，保护线 `2,147,483,648` bytes。
- 冻结的两个 `rw` bind 在 Positive 控制私有目录内复制并校验；共享历史源不被容器写入。运行根与 qualification 根分离，Task107 的逐控制组独立 runtime assembly 保留。
- preflight 时匹配任务的活动 Apptainer 实例数为 0。试点后再次核验为 0。

## CPU 回归

固定服务器 Python 3.12.14、pytest 8.4.1：**62 passed in 0.97s**。覆盖 Task104/105、Task106/107 回归及 Task108 的正向预算、冻结身份、独占路径、run identity 与 one-shot 失败边界。完整日志位于 `evidence/TASK108_CPU_TEST_RESULTS_FINAL.log`。

早期一次集成测试为 60 passed / 2 failed，原因是 CPU 测试 mock 未接受新增 `allow_qualified_directory` 关键字参数；这是测试夹具缺陷，未创建真实运行根或 claim。修正后最终全套 62 项通过；初次日志保留于 `evidence/TASK108_CPU_TEST_RESULTS_INITIAL_FAIL.log`。

## 资格目录更替说明

第一次 model-free qualification 绑定临时 source commit `c6bc8a47ce62727e94793be44f2d0062bb9e4651`。在 launch 前发现其预检逻辑会把已生成 qualification 目录错误地判为冲突。该缺陷在消费 claim 前修复，并改用独立的 `_qualification_v2` 目录重新资格化；旧 qualification 目录被保留、未被 launch 使用或覆盖。最终 claim 只绑定本报告列出的 `4b59636…` commit 与 runtime bundle。

最终运行根 `/mnt/data/ywj/task108_positive_env_smoke_20261020` 在 claim 前不存在；claim 名为 `TASK108_EXECUTION_CLAIM.json`。Task106 原运行根、claim、receipt 和 Task107 证据均未修改。
