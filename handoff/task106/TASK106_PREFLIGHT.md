# Task106 Preflight 与源码资格记录

日期：2026-10-20
状态：`PREFLIGHT PASS`；这不代表两个真实控制都通过。

## 绑定身份

| 对象 | 身份 |
|---|---|
| Task106 代码提交 | `b160049e7d226d49a200b50f263e3fc0e547c0e7` |
| Task105 已验收父提交 | `abd2ff4f7eaff4613d5f29098c9ffc402bbc7b43` |
| 固定 Python | Python 3.12.14；调用入口 `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` |
| 实际 Python 解释器 | `/mnt/data/ywj/rlsd_terminal_server_unblock/tools/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12` |
| Apptainer | 1.5.3-3.el8，非 SUID 安装 |
| pinned SkyRL | `fc591709e31e215c0147db748cb03208bb1c9e8b` |
| 原始 pinned generator SHA256 | `1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b` |
| Task105 补丁后 generator SHA256 | `6d4e9063f96cfd32b89555c1a5ef2f16d23149ebac551aa462b2cbb625888fe5` |
| Task106 runtime bundle SHA256 | `e7d799f5033cd770b228a9c64b83c5a596f0dd786808379e1cb9e1eb58fefe08` |

代码分支为 `codex/task106-real-train-env-smoke-20261020`，提交已推送。服务器 staging 中的运行时代码逐项通过 `RUNTIME_SHA256SUMS.txt`；CPU 源码资格装配报告 `PASS`，启动环境实例 0 个、模型加载 0 次、推理 0 次。

## 冻结任务、环境与参考轨迹

| 项目 | 结果 |
|---|---|
| 冻结 split manifest | SHA256 `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e` |
| 冻结 schedule | SHA256 `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c` |
| 选定任务 | `task_000000_1ae11682`，冻结 TRAIN 顺序第 2/10；与 heldout 集无重叠 |
| Task source commit / tree | `99f4c74b75faacf21e53d3dc01df170902e924cb` / `99f84e1450bca0660b8a3b2e01a5fd0e22f1b1681bd01d8a486f4e51451ec474` |
| Verifier tree | SHA256 `0dde61d9e798453881eb4c0ce7e00bd0e94aefdc758cae7b62898f0d969c21e0` |
| SIF | SHA256 `083d7d4285ecfaa7f17d6ff021a4c7bd184dffbf064ebe6f14fc4cee008bc2ee`，实测大小 `110,850,048` 字节 |
| SIF 容器运行时 | `/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer` |
| 认证参考轨迹 | Task83 rollout `d28d81d96c75444db9af87095a1865e1`，global step 1、sample index 3、2 turns、终态 reward 1.0 |
| 参考记录身份 | Task83 provenance SHA256 `2c8b1f89edaec6b4a8437261bd6f1dd8ef14c1586e617c05fd172d22b40e6b30`；command SHA256 `fabe6531b35b9ef9671530e3fce86dcf1526be972a320799d295ef583da218b0` |

原始参考动作、stdout/stderr 和轨迹文本没有写入 GitHub；这里只记录哈希和身份。

## 资源及写入隔离

初始只读门禁时，`/mnt/data/ywj` 可用空间约 `730.164 GB`，`MemAvailable` 约 `490 GiB`；任务运行后现场快照分别约 `730.073 GB` 和 `490 GiB`。独立运行根为 `/mnt/data/ywj/task106_real_train_env_smoke_20261020`，资格目录为 `/mnt/data/ywj/task106_real_train_env_smoke_20261020_qualification`。运行前两个目录均不存在。

冻结 bind 中识别出两个 `rw` 来源（UV cache、relay logs）。执行器在每个控制组的 Task106 私有运行根内创建 cache/log 副本，并校验 cache 副本内容；没有把容器写入指向历史共享路径。SIF、任务 source、tests、schedule、历史模型与旧实验目录只读；未删除、迁移或覆盖历史资产。

## CPU 验证

固定 Python 下运行了 `py_compile`，并对 Task104/105 回归及 Task106 测试执行 pytest：最终显示 `39 passed in 0.50s`。其中包含真实 pinned SkyRL `agent_loop()` 的 CPU fake-inference 测试；不包含 Ray 子进程、生产模型或真实模型推理。该终端摘要没有作为原始 pytest stdout 单独存档，因此这里按执行时观察到的结果记录，不声称有独立日志文件。

## 门禁边界

只读 preflight 与 CPU qualification 均通过，但这只授权脚本进入本次有限环境 smoke 的执行入口，不能替代真实反馈链验收。preflight 确认模型/API/GPU/训练/正式评估均为 `NOT_USED`；未使用 DEV40。
