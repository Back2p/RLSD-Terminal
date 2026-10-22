# Task128：Verifier 离线执行合同

## 固定输入与依赖

| 项 | 冻结/实际值 |
|---|---|
| 任务源树 SHA256 | `354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245` |
| 原始 `tests/test.sh` SHA256 | `52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298` |
| 原始 `tests/test_final_state.py` SHA256 | `4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15` |
| 容器 Python | 3.12.15 |
| pytest | 8.4.1 |
| pluggy / iniconfig / packaging / pygments | 1.6.0 / 2.3.0 / 25.0 / 2.19.2 |
| uv / uvx（镜像内，仅探针核验） | 0.9.5 / 0.9.5 |

依赖来自服务器固定 Python 3.12.14 环境，并以纯 Python 文件只读挂载进镜像内 Python 3.12.15。抽取时拒绝本机扩展模块。pytest 8.4.1 的声明依赖允许 pluggy `>=1.5,<2`；Task125 运行时解析到 pluggy 1.7.0，而 Task128 冻结隔离层为 1.6.0。原始 `test.sh` 没有锁定 pluggy，因此本合同明确记录该差异，不声称依赖树字节级复现。隔离层禁用 pytest 外部插件自动发现，且不挂载服务器环境中其他插件。

## 评分语义保持

Task128 不修改或复制评分断言。执行器核对冻结 `test_final_state.py` 的 SHA 后，在 `/home/user` 工作目录调用：

```text
python3 -S -m pytest /tests/test_final_state.py -v
```

`-S` 与专用只读依赖挂载确保不会加载镜像中 pytest 9.1.1 或服务器全局插件。断言文件路径、Python 主次版本、pytest 版本、工作目录和 pytest 参数与历史 `uvx` 命令一致。Task128 去除的仅是 `apt-get`/curl/uv 下载与临时环境创建步骤；这些步骤不属于测试断言。

奖励合同更严格地区分测试结果和启动错误：只有完整 `4 passed` 且 pytest rc=0 才写 reward=1；只有完整 `4 failed` 且 pytest rc=1 才写 reward=0；collection/import/setup error、混合结果、数量不符、其他退出码或缺少唯一 summary 均不写 reward，判为 Verifier 执行无效并 fail-closed。这样不再把启动错误冒充正常负例。

Task128 所有 Docker 阶段使用 `--network none`。真实容器装配探针仅检查文件、权限、哈希、Python/pytest/uv 版本和语法；不执行任务快照、参考动作或 Verifier。实际四条断言只在正式 Pristine 和 Reference 阶段各运行一次。

## Task128 单次执行后的解析器修正（未在正式容器重跑）

实际正式运行发现，旧解析器会把 pytest 的等号框 session banner 和 summary 标题也计入摘要候选。本次 Pristine 因找到 5 个候选而 fail-closed，未写 reward，Task128 Claim 已消费。正式运行状态不因后续修复而改变。

当前分支中的修复先筛选完整匹配结果正文的等号框行，再要求恰有一条，并校验测试数量、`passed/failed` 类型、warnings 格式和预期退出码。服务器 Python CPU 合成 transcript 回归覆盖 pytest banner、多项失败行、short-summary 标题和最终计数行；修复版本没有在 Docker 中执行冻结 Verifier。后续若继续环境资格试点，必须申请独立任务和新 Claim；本合同不授权重用 Task128。

## 不变项与差异

- `tests/test_final_state.py` 和 `tests/test.sh` 都从冻结任务源只读挂载；Task128 不修改原件。
- 测试路径、工作目录、pytest `-v` 参数、四条断言及二值 reward 定义不变。
- Task128 adapter 替代了 `test.sh` 中的在线安装/启动包装，不冒充原始冻结包装器。
- Task128 adapter 在完整、可解释的 pytest summary 之后才写 reward；基础设施错误不产生伪 reward。
- Task127 仍为 `FAILED / ONE_SHOT_CONSUMED`；Task128 独立 Claim 和运行目录，不复用历史执行资格。
