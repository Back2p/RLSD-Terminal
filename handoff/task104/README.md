# Task104 交付索引

Task104 的隔离式 CPU-only 交付，不授权真实环境试点或任何训练/评估。

- 分支：`codex/task104-interaction-recorder-20261020`
- 基线：`origin/main` commit `c4071aa808081a857a6b645006bb60e68add0d0e`
- SkyRL patch target：`fc591709e31e215c0147db748cb03208bb1c9e8b`

- [Closeout](TASK104_CLOSEOUT.md)：实现结果、验证边界与 UNKNOWN。
- [Field contract](FIELD_CONTRACT.md)：episode/turn 身份、事件 schema、缺失字段和 fail-closed 规则。
- [Test results](TEST_RESULTS.md)：测试范围、环境和限制。
- [CPU pytest log](evidence/pytest_task104_cpu.log)：24 项完整测试名与结果。
- [Pinned SkyRL patch check](evidence/pinned_skyrl_patch_check.log)：在冻结 SkyRL commit 上应用补丁并做静态检查的记录。
- [SHA256SUMS](SHA256SUMS.txt)：交付源码、补丁、文档及测试证据摘要。

实现：`src/terminal_rlsd/interaction_recorder.py`、`src/terminal_rlsd/termigen_skyrl_env.py`。
SkyRL generator 接线补丁：`patches/skyrl_fc591709_task104_interaction_recorder.patch`。
CPU 测试：`tests/test_interaction_recorder.py`，并回归 TermiGen wrapper / adapter 测试。
