# Task126 执行后代码修正

本次真实容器使用提交 `46517bcaa8271a9a5570a6a0cb29e1869b0e8be7`。该提交的 bundle 装配文件名为 `task126_snapshot_initial_state.py`，但三个容器入口脚本引用 `snapshot_initial_state.py`，导致 Pristine 在快照前以 21 退出。

在保留远端 `RUN_STARTED.json`、`FAILURE.json`、日志和 Task126 失败终态后，代码修正为让 Pristine、Reference、Reset 均调用实际装配的 `/task126/task126_snapshot_initial_state.py`。新增 CPU 回归检查三个入口路径与 bundle 清单一致；重算 bundle SHA256，并运行 22/22 CPU 测试、Python 编译和 Bash 语法检查。

此修正仅是后续代码准备，不是对本次失败运行的恢复或重试。修正后的脚本没有再次启动容器，Task126 仍为 `FAILED / ONE_SHOT_CONSUMED`，Reference/Reset 仍未执行。
