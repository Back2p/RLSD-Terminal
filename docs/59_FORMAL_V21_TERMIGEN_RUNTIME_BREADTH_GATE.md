# Formal v2.1 TermiGen Runtime Breadth Gate

## 判定

**READY_FOR_V21_PREREGISTRATION**

本 gate 在不调用模型、不进行 reward screening、不训练、不做 critic/teacher forward、不进行正式 evaluation 的前提下，验证了四类 TermiGen runtime family：

- R / package dependency：既有 canary，PASS；
- Python / ML：PASS；
- Android / Java / SDK：PASS；
- bundled EDA binary：PASS。

三个新增任务均完成：

`local linux/amd64 Docker build → archive relay → offline Apptainer SIF import → persistent multi-turn adapter smoke`

完整机器可读证据见 [termigen_runtime_breadth_results.json](evidence/formal_v21/termigen_runtime_breadth_results.json)。

## 冻结与代码身份

- TermiGen source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- breadth manifest commit: `06021bfa045557e2ad1980dfc85d3b8c67ce8731`
- breadth manifest SHA256: `3ea5c4debb8ea13fa2f52c12df7f4461741c380e25efea522cdd628ac31dca37`
- execution code commit: `da3d6bc264f4bf081ffe98a19c113451baf4dd54`
- server source: `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local`
- server execution checkout: `/mnt/data/ywj/formal_v21_runtime/repo_sync_breadth`
- Apptainer: project-owned 1.5.3, root-mapped `--ignore-subuid --fakeroot`

三个 task 在 manifest 中预先 allowlist，且已永久排除未来 confirmatory pool；未根据模型结果挑选。

## 结果摘要

| task | runtime family | archive | SIF | verifier | persistence/reset/teardown |
|---|---|---:|---:|---|---|
| `a_b_testing_models_medium` | Python/ML | 304,792,576 B | 277,618,688 B | reward `0`, runnable | PASS / PASS / 0 |
| `aar_android_library_packaging_medium` | Android/JDK/external SDK | 809,397,760 B | 774,516,736 B | reward `0`, runnable | PASS / PASS / 0 |
| `abc_synthesis_optimization_medium` | bundled EDA/tool binary | 288,397,312 B | 261,328,896 B | reward `0`, runnable | PASS / PASS / 0 |

所有 archive 在本地和服务器的 bytes/SHA256 一致；所有 SIF 均由本地 `docker-archive:` 离线导入，import 过程没有服务器网络依赖。

每个 smoke 都验证：

1. 同一 Apptainer instance 内多个 turn 可看到 action 写入的 marker；
2. 同一 episode verifier 可执行并返回 numeric reward `0`；
3. 新 reset 后旧 marker 不存在；
4. teardown 后 adapter-owned Apptainer instance 为 `0`；
5. provenance bridge 的 turn/action/observation 数量和 synthetic `loss_mask` 保持；
6. 真实 Qwen tokenizer alignment 未被声称或测试。

## 工程恢复记录

第一次 Python/ML SIF import 使用了普通 `--fakeroot`，服务器返回：

`newuidmap was not found in PATH`

这次失败没有产生 SIF。原始失败 result/log 保留在服务器项目目录中。随后按仓库已验证的用户态路径，在独立 retry 目录中对**同一 archive、同一 manifest、同一 source**重跑：

`--ignore-subuid --fakeroot`

三项 import 均 PASS。该恢复只改变 Apptainer root-mapped invocation，不改变 task、Dockerfile、archive、source、adapter、smoke command、模型或科学输入；没有 sudo、系统修改或其他用户影响。

## 安全与范围

- 服务器写入仅位于 `/mnt/data/ywj/formal_v21_runtime/`；
- 未修改旧 dirty checkout；
- 未访问 GHCR/apt/pip 进行服务器侧 import/smoke；
- 未删除文件；
- 未 kill 进程；
- 未调用 Qwen/tokenizer；
- model calls = 0；
- reward screening = 0；
- critic/teacher forwards = 0；
- optimizer updates = 0；
- formal evaluation = 0；
- 新 task identities consumed = 0；
- breadth 完成后服务器 Apptainer instance = 0；
- 最终 `/mnt/data` 可用空间：`534,243,438,592` bytes。

## 下一步边界

本报告只证明 TermiGen 的四类环境 family 可通过离线容器与多轮 adapter runtime gate。它不证明：

- Qwen tokenizer/action-token alignment；
- SkyRL rollout engine 接线；
- GRPO/Hindsight/Hierarchical credit 的训练效果；
- Formal v2.1 的 task qualification、blind materialization 或统计结果。

因此下一步可以进入 Formal v2.1 preregistration design；在 preregistration 完成并冻结前，不启动正式训练或 evaluation。

