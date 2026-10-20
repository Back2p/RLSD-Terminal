# Task107｜最小修复报告

## 修复状态

**`ROOT_CAUSE_VERIFIED_AND_FIXED`（代码缺陷与复现路径已确认并修复；真实 TermiGen 仍未重新运行）。**

基线为 Task106 commit `4348ab689b31fcbc783184626968a1e01ab9e99c`，其运行代码提交为 `b160049e7d226d49a200b50f263e3fc0e547c0e7`。Task107 在独立分支上修改该执行器的未来候选，不改写 Task106 的服务器现场或历史交付。

## 代码改动

1. 新增确定性 `_control_paths()`。每组的 `termigen_runtime`、`receipts`、私有 UV cache、私有 relay logs、`runtime_assembly` 及 Apptainer cache/tmp/config 均位于 `controls/<control>/` 下；运行身份记录 control 与 assembly 根路径。
2. 在任何 control 目录副作用前校验 run root、control 身份和所有目标路径。为 control root、assembly root 使用独占创建；已存在或并发占用时 fail closed，不把 `exist_ok=False` 放宽为允许覆盖。
3. `_assemble_pinned_generator()` 接收明确的 assembly 目录，而不再从共用 run root 推导路径。资格装配使用 qualification 自己的目录；两个 control 各有自己的 assembly。
4. 每个 control 使用独立 Apptainer 缓存、临时和配置目录，且 `_run_control()` 结束后恢复进程原有环境变量，避免控制组之间复用或泄漏。
5. 增加阶段标签：如 `certified_reference_positive.runtime_assembly`。失败 marker 仍独占创建、仍只存异常消息摘要、不覆盖既有 failure/claim/receipt，也不改变 one-shot/no-retry 语义。

## 改动边界

- 未改科学配置、任务、参考操作、Verifier、seed、控制组顺序或预算。
- 未修改 Task106 运行目录、claim、failure marker、receipt、Pristine 结果或任何历史实验文件。
- 本轮没有调用真实 Apptainer、Ray、生产模型、GPU、训练或评估；没有创建或消费新的实验 claim。
- Task106 的 `RUNTIME_SHA256SUMS.txt` 仍准确绑定旧版本，未被篡改。新执行器哈希与旧 qualification 不同；任何后续新试点必须另行授权，并重新绑定/审核新版本身份。本报告不授权该试点。

## 交付代码

- `scripts/task106_real_env_smoke.py`
- `tests/test_task106_real_env_smoke.py`
- `handoff/task107/TASK107_ROOT_CAUSE.md`
- `handoff/task107/TASK107_FIX_REPORT.md`
- `handoff/task107/TASK107_CPU_TEST_RESULTS.md`
- `handoff/task107/evidence/` 中的最终及初次 CPU 测试日志
- `handoff/task107/SHA256SUMS.txt`
