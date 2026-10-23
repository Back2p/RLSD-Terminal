# Task147｜index138/139 静态资格准备

状态：两项 `STATIC_SEMANTICS_QUALIFIED`；Claim 前完整环境门禁为 `PRECLAIM_BLOCKED`。

执行代码提交：`dfebca9aa3ea97695575ba9ad4a0d00d2aa89468`

## 已完成

在服务器 Python 3.12.14 下，Task144 冻结策略包和三个冻结源树的只读源码身份审计通过。index138（`task_000000_164fd07b`）源树为 10 个文件、132,413 bytes，SHA256 `ffdd1e9f…a21b68d`；index139（`task_000000_8113449f`）源树为 10 个文件、77,828 bytes，SHA256 `6a91a209…f9a2b87`。二者均与 Task122 冻结清单一致。index137 源树也匹配，但其 Reference/Verifier 静态冲突仍维持 `STATIC_PRECLAIM_BLOCKED`，没有放宽合同。

index138 的静态合同包含 9 个测试函数展开出的 11 个实际 Verifier 用例，以及 5 个初态用例。未发现冻结 Verifier 的 UID 断言；Dockerfile 没有声明 `USER`，静态上默认为 root，但实际容器身份、capability 和挂载仍未验证。

index139 的静态合同包含 4 个 Verifier 用例和 2 个初态用例。Dockerfile 声明 `USER user`，目录枚举测试有条件分支并保持 fail-closed。其数值 UID/GID、实际可写路径及有效挂载权限尚未验证，不能从用户名或 Dockerfile 推断运行时权限已经满足。

服务器 69/69 回归覆盖 Task144/145/146/147；Task147 合同测试核验冻结顺序、完整展开用例计数、历史边界与上述权限事实。未执行冻结 Verifier、Reference 或初态测试。

## 阻断与边界

按本轮授权，未运行 Docker build/run。因而没有任务专用新镜像身份，没有真实 UID/GID、capability、挂载读写探针、容器装配探针或真实 Docker 四阶段合成 E2E。缺少这些运行时证据，两项任务均不能标为 `PRECLAIM_PASS`，也没有创建 Claim。

最近一次只读 Docker 存储快照显示根盘可用约 47.5 GiB（高于 44 GiB 警戒线），但这只是单时点容量；没有完成具体构建峰值估算，也没有做构建/运行。下一次若授权 Docker，必须先重新查询根盘和 cache/image 占用，按各自冻结配方估算峰值；不能把该历史快照当作当前保证。

## 候选状态

- index138：`STATIC_SEMANTICS_QUALIFIED`；`PRECLAIM_BLOCKED`（缺真实镜像和容器运行时门禁）。
- index139：`STATIC_SEMANTICS_QUALIFIED`；`PRECLAIM_BLOCKED`（缺真实镜像、数值身份和可写挂载门禁）。
- index137：继续 `STATIC_PRECLAIM_BLOCKED`，原因仍为冻结 Reference 写入行为与 Verifier 预期冲突。
- 现有合格 PRIMARY 数仍为 2（Task140/index135、Task142/index136）；本轮没有增加环境资格。
