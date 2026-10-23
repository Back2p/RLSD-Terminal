# Task153｜容器环境与 pytest 发现审计

## 本地会话观测

本轮工作区位于 macOS 本地 checkout，而不是授权服务器：

- Docker context：`desktop-linux`。
- Docker daemon：不可达；本地 Unix socket 不存在。
- `/mnt/data` 与 `/mnt/data/ywj`：本地不存在。
- 本地 Python：3.12.13；Task153 服务器门槛是 3.12.14。
- Task152 标签容器：未能在服务器 daemon 查询；本机 daemon 不可用，故不能断言服务器上无残留。

没有尝试启动本机容器，也没有在服务器执行任何命令。

## Task153 生产路径中的容器预检

Task153 从 Task152 已冻结的 verifier 环境合同继承以下容器变量：

- `CUDA_VISIBLE_DEVICES=`
- `PYTHONPATH=/task132-deps`
- `PYTHONNOUSERSITE=1`
- `PYTHONDONTWRITEBYTECODE=1`
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`
- `NO_COLOR=1`

Task153 使用独立 `task153` 容器名及 `org.rlsd.task153*` ownership labels。其容器仍固定为 CPU-only、1 CPU、2 GiB、256 PIDs、`network=none`、cap-drop ALL 并只增加 `DAC_OVERRIDE`；Task132 runtime 与 pytest dependency tree 只读挂载，evidence/logs 专用可写挂载，无 Reference、Docker socket、GPU 或 privileged。

在任何 action 或 pytest 之前，Task153 adapter 使用真实容器内的 `python3 -S -c` 检查：

1. Python 必须为冻结镜像中的 3.12.15。
2. `sys.path` 确实包含 `/task132-deps`。
3. `importlib.metadata` 能发现 pytest 8.4.1、pluggy 1.6.0、iniconfig 2.3.0、packaging 25.0、pygments 2.19.2。
4. 每个 distribution metadata 路径及 pytest 模块路径均在只读 `/task132-deps` 下。

CPU 测试证明解析器拒绝错误版本、系统路径 metadata 和缺失的 pytest import 证据；它们不证明真实容器已通过该检查。

## 尚未验证

- Task132 pytest dependency tree 的服务器 SHA、文件数量和实际挂载。
- 服务器 Docker Image ID、Docker root 剩余空间及 44/40 GiB 门槛。
- Task152 标签残留容器数量及所有权。
- `python3 -S` 在目标容器中是否发现真实 `.dist-info` 并成功导入 pytest。
- 冻结 pytest 的实际启动与四个 testcase 的有效分类。
- Task153 容器的真实退出/清理状态。

这些项目全部标记为 `NOT_VERIFIED`，没有以源码合同或 Task152 历史记录替代。
