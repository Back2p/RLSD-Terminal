# Task128：curl 阻断根因

## 裁定

Task127 的 curl 出现在冻结 `tests/test.sh` 的 Verifier 安装引导段，不是四条评分断言本身。Task127 在 600 秒阶段上限后停止；没有 pytest summary、Verifier 脚本退出码或 reward。因此 Task127 不能被记为 Pristine reward=0。

根因证据等级：

- **VERIFIED**：冻结 `tests/test.sh` 的 SHA256 为 `52d87e5c…080c3298`。该脚本依次执行 `apt-get update`、安装 curl、下载并安装 uv 0.9.5、载入 uv 环境，再用 `uvx --python 3.12 --with pytest==8.4.1 pytest /tests/test_final_state.py -v` 运行测试。
- **VERIFIED**：冻结 `tests/test_final_state.py` SHA256 为 `4c12e08e…922fd15`；Task127/Task123 身份记录中的同一文件哈希一致。静态 AST 仅见 `os`、`stat`、`pathlib`、`pytest` 导入，没有网络库或外部进程调用。
- **VERIFIED**：Task125 repair1 的历史记录报告 Python 3.12.15、pytest 8.4.1、四项断言执行并得到预期 pristine 的 `4 failed, 2 warnings`。该历史结果仅作为先例，不替代 Task128 新运行。
- **PARTIAL**：Task127 私有 stderr 摘要与进程观察表明安装器正在等待下载 uv；curl 的网络端点/连接为何没有完成，无法从已有证据确定。Task127 的事件网络字段与运行时观察也曾不一致，不能据此断言是 DNS、代理或 daemon 网络故障。

## 结论边界

这次问题是 Verifier 启动依赖下载阶段未完成，而不是已观察到的 pytest 断言失败。现有证据支持移除运行时下载步骤，因为该步骤只为调用 pytest 安装 uv/临时环境；不支持修改冻结断言、参考动作或 reward 规则。

Task127 原始 claim、RUN_STARTED、失败回执及日志均保持不变。Task128 独立运行，不追认 Task127。

## Task128 正式运行结果及适配器根因

Task128 的离线运行时装配预检通过，之后按条件授权创建了独立 Claim 并启动一次正式运行。正式运行没有再次遇到 curl：离线依赖已挂载，容器使用 `--network none`。但 Pristine 在 adapter 解析阶段失败，Task128 最终为 `FAILED / ONE_SHOT_CONSUMED`；Reference 和 Reset 未运行。

已核对的受控元数据：pytest 子进程返回码为 1；adapter 状态为 `PYTEST_EXECUTION_INVALID`；原因是 `expected exactly one pytest summary line, found 5`；`reward_written=false`。这不是有效的 `Pristine=0`，也没有证明冻结 Verifier 的具体四项结果。

解析器实现缺陷由冻结执行代码确认：`parse_pytest_summary()` 先将所有被等号边框包围的行收集为摘要候选，再要求候选数为一；结构化结果确认本次收集到五条。pytest 的 session banner、short test summary 标题和最终计数摘要可能使用同一等号边框格式，足以解释此类多候选拒绝。我们未查看原始 pytest 输出正文，不逐条声称本次五条候选具体是什么。后续 CPU-only 修复只筛选完整匹配 `N passed/failed[, warnings] in Ns` 的正文，并仍拒绝多条真正结果摘要。

这项解析器修复是在已消费的 Task128 one-shot 后提交的，只通过服务器固定 Python 的 29 项 Task128 CPU 回归及 Task126/127 共 44 项回归；未重启 Docker、Verifier、任务或正式运行。因此，curl 下载阻断的解释仍为 `PARTIAL`，而 Task128 adapter 解析缺陷为 `VERIFIED`。两者是不同故障，不应混为一谈。
