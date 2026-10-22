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
