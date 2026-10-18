# TASK87_VERIFIER_RCA

日期：2026-10-18（服务器快照 06:47:42 UTC）｜依据：GitHub Issue #2 comment `6246687220`；报告基于 main `c4071aa808081a857a6b645006bb60e68add0d0e`。范围仅为 TRAIN `task_000000_a31a3cdf`；不运行容器/Verifier，不碰旧 claim/SIF，不使用 GPU、网络或模型。

## 结论

**Phase A 只读取证完成；Phase B 在 claim 前 BLOCKED；`reward=0` 的真实失败断言仍 UNKNOWN。** 已确认的是证据链缺口与 verifier bootstrap 风险，不是任务答案或环境根因。未创建新 claim/run root，未启动诊断。

## 已证实

1. **参考解与最终 Verifier 处于同一正向 episode。** qualifier 在同一 `positive_env` 上 `reset → 两个 marker step → run_solution → verify`（`formal_v22_endless_fresh_runtime_qualify.py:219–233`）。Verifier staging 仅重置容器内 `/tests`、`/logs` 并复制测试；未停止/重建实例，也未清理 `/home/user`（`termigen_env.py:431–467, 510–525`）。因此“解题后 reset 或换挂载导致状态丢失”不受现有代码支持。

2. **原始 pytest 证据被 qualifier 丢弃。** `TermiGenSifEnv.verify()` 确实拿到并构造 `VerifyResult.stdout/stderr`（`termigen_env.py:528–575`），但 positive 结果只序列化 status、reward、returncode、timeout（qualifier `:232–239`）；`run_verifier()` 也只保留这四项（`:119–126`）。TRAIN runtime 目录仅有 pristine/positive 两个 `reward.txt`，没有 pytest stdout/stderr、失败断言或正向产物快照。故不能从 `reward=0` 推断哪条断言失败。

3. **`returncode=0` 不能证明 pytest 通过，甚至不能证明 pytest 已运行。** 冻结 `tests/test.sh` 没有 `set -e`：先联网执行 `apt-get update/install curl`、下载 Astral `uv`，再运行 `uvx --python 3.12 --with pytest==8.4.1 ...`，最后只按上一命令状态写 reward（`test.sh:1–15`）。若依赖安装/下载失败，脚本仍会继续并写 `0`；末尾 `echo` 又通常令外层 bash 返回 0。Pilot 的 `returncode=0,reward=0` 因而无法区分依赖失败与 pytest 断言失败。

4. **Phase B 的无网络约束与冻结 verifier 不兼容。** 新 SIF 的 `container.def` 只装系统 Python/pip/pytest，没有冻结 `uvx`/Python 3.12；pilot 使用 `official_tests_direct` 且 `dependency_relay=null`。禁止联网时，按原 SIF/原 test.sh 执行很可能停在依赖 bootstrap，不能取得所需的 task assertion；预先塞依赖或改 test invocation 又超出“仅改日志保留”的授权。故不消耗唯一诊断 claim。

## 证据与边界

| 项目 | 身份/结果 |
|---|---|
| 冻结源树 | SHA256 `b48bb77a3c7ce4262ea9537cff98386b404e1339efad01a02f7809055ae58997`；staging provenance 的 10/10 源文件映射哈希复核通过，`verifier_bytes_unchanged=true` |
| TRAIN 新 SIF | 105,721,856 B，SHA256 `0c8626ef2e138f0d62b1d10e209594abf700b39c8e1046f266aaf5296b5e0403`；冻结旧 SIF SHA `f5272ea5e227eb1dd247c61dba6c0cf36261b9fef554c08467d9d1fd6a063b7f`，不相同 |
| 关键文件 SHA256 | `solve.sh` `1f87c17a86663908deafc458a9268914016899afdc99c4643a88923750713543`；`tests/test.sh` `52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298`；`test_final_state.py` `882174626d8194f7717178aa22bb2e29ca81768f1d7d18b1fc9b98a7bdaa4ec8` |
| 运行证据 SHA256 | TermiGen `termigen_env.py` `88ab88f728084a34fab977a62cd6ca6c91a1de0e3c6856fb25910a3db290590a`；qualifier `0877d2d76236d69d588a7e8667b505b7abf932b173a14b8c9c6c8b1ee6259356`；runtime JSON `2ccfc4d94ddfcdb96800ca053738b9c6739ca34f1f91366271c2d07be9ff0b2d`；closeout `b75a9cbce0cf53f5ad7ec46d2eccb1605ffe663a7bfa1f22994ca8a3bdbfbb55` |
| 2026-09-21 参考 | 冻结 manifest SHA `38b463edf73847fc859494ec9e76681bfbbbdb0109e22bf8e9b4c42d65496ba4`，记载 Apptainer 1.5.3、`--ignore-subuid --fakeroot --userns`、验证时隐藏测试；该 manifest 不含本 TRAIN task，旧 SIF 在记录路径不存在，不能证明本题曾按旧环境通过。当前 adapter 使用 fakeroot/containall/writable-tmpfs；不据此断言 userns 语义必然不同 |

资源快照：磁盘可用 `879,616,659,456 B`，高于 800 GB floor `79,616,659,456 B`；RAM available `527,575,162,880 B`；8 卡均 0 MiB、无 compute PID（GPU7 瞬时 2% util）。资源数值本身足够，但不消除无网络依赖冲突。模型/rollout/optimizer/critic/teacher/evaluation 均为 0；新 forensic root 与 claim 均不存在。

## RCA 分类与下一步

- **A（已确认，运行器/证据契约）：** raw verifier 输出未落盘，且 shell wrapper 将内层失败与外层成功混淆；这解释“为何无法归因”，不等于解释 reward=0。
- **B（高风险假设，未证实）：** 动态安装/下载失败使 pytest 未执行；两任务共享同一 bootstrap 且都 reward=0，但没有输出或 dependency 状态证明。
- **C（历史契约不可用）：** 本题旧 SIF 缺失且未出现在历史 manifest，属于不可回放限制，不是已证明的失败原因。

建议未来采用两角色 model-free qualification：①先在网络禁用条件下验证新版本 SIF 内固定 Python/pytest/uv 依赖可用、版本精确；②再用同一持久实例做 pristine-negative 与 reference-positive，保存完整 stdout/stderr、内层 pytest exit、外层 exit/reward、solution 前后目标文件 hash、namespace/mount 与步骤顺序。若需内置依赖，必须作为**新版本环境**重新封存，不能改称历史 SIF。当前授权到此停止；不扩建、不训练。
