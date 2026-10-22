# Task129：Verifier 网络启动阻断根因

## 裁定

`curl` 阻断位于冻结 `tests/test.sh` 的依赖安装引导步骤，不属于四项评分断言。Task129 的离线适配器绕过了下载/安装步骤，但保留了冻结测试文件、测试路径、工作目录、Python/pytest 版本和 `-v` 参数。Task129 没有修改 Task128 的现场、Claim 或结果。

## 证据

- Task128 冻结 `tests/test.sh` 的 SHA256 为 `52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298`。Task128 的根因报告记录该脚本先通过 `apt-get` 安装 curl，再下载/安装 uv，最后以 `uvx` 启动 `pytest /tests/test_final_state.py -v`。
- Task128 冻结 `tests/test_final_state.py` 的 SHA256 为 `4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15`。Task128 的静态审查记录其只导入标准库和 pytest，没有网络库或外部进程调用。此结论来自已提交的 Task128 证据；Task129 没有改写冻结测试。
- Task128 的受控离线合同将被去掉的部分限定为 apt/curl/uv 下载与临时环境引导；保留原测试文件、Python 主次版本、pytest 版本、工作目录和 verbose 参数。依赖差异（Task125 历史 pluggy 1.7.0，Task128/129 隔离运行 pluggy 1.6.0）已在 Task128 合同中披露；原 `test.sh` 未锁定 pluggy，因此不声称依赖树字节级相同。
- Task129 服务器固定 Python 环境中，Task128 历史 stdout 文件为 6,312 bytes，SHA256 与冻结值 `a08247cd55e2836c0e483b2ac9fb26bdf15665ea901731ad732ebc33f52f709a` 一致。结构化解析识别到唯一结果摘要：0 passed、4 failed、0 errors、2 warnings、0.08 秒。该解析仅为 Task129 阶段 A 的离线证据检查，不追认 Task128 reward，也没有启动容器或重写旧记录。
- Task129 合成 Docker E2E 在 `--network none` 下使用容器 Python 3.12.15 / pytest 8.4.1 成功运行离线 pytest，且没有包下载。故本次已验证离线适配路径不依赖运行时 curl。

## 证据边界

Task127 的现有记录支持“安装器等待下载阶段超时”，但不能从已封存材料确认当时 curl 的具体网络端点为何失败；不能把该问题进一步归因于 DNS、代理或 Docker 网络配置。Task128 后来绕过下载引导并成功启动 pytest，但因旧摘要解析器拒绝输出而未取得有效 reward。Task129 的失败则发生在 Pristine 判分合同，不是 curl/pytest 启动失败。

Task128 永久保持 `FAILED / ONE_SHOT_CONSUMED`。Task129 对其只读，不修改历史证据。
