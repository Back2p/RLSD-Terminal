# Task123 环境恢复试点报告

状态：`ENV_RECOVERY_BLOCKED`（0/4 完成真实资格验证）

Task123 在容器启动前被安全运行时门禁阻断。四个冻结源树及 Verifier 身份均通过核对；四个历史 SIF 均未找到。但当前服务器没有可用且已配置的用户态构建/运行时。唯一可见的 Docker 连接到共享 rootful daemon；rootless Docker 检查因该 daemon 正在运行且当前用户可访问而拒绝继续。按任务边界，不使用共享 daemon，也不强制绕过检查。

这意味着本次试点没有证明四个任务不可重建；它证明的是，在当前可用权限和工具下，不能安全地开始构建。依据 0/4 通过的预设裁定，本轮结果为 `ENV_RECOVERY_BLOCKED`，不扩建剩余 20 个候选。

## 固定范围与身份核对

基线：Task122 commit `5692ebac12b605cf7ada3c0f51c820f05d7cb7cd`。任务来源为 Task87 冻结源树，位于已知 Endless source batch 路径。四个源树按 Task122 使用的目录哈希算法重新计算，均与冻结摘要一致。四个 `tests/test_final_state.py` SHA 也与 manifest 一致。核对值见 `TASK123_ENV_BUILD_MANIFEST.json`。

只读检查了 Task87 clean-pool 和 Endless 两个已知资产根目录。四个任务的历史 SIF 精确路径均不存在；两个根目录下也未发现这些任务 ID 对应的 SIF，或 `container.def` 引用的 `ubuntu_22.04.sif`。没有扫描 `/mnt/data` 全盘，也没有查询共享 Docker daemon 的镜像列表；后者可能暴露或触碰其他用户的资产。

## 执行前资源与隔离情况

- `/mnt/data` 可用空间：712,268,222,464 bytes（约 712.3 GB / 663.4 GiB）。这是文件系统余量，不是用户配额；服务器没有可用的 `quota` 命令，配额状态未知。
- 主机可用内存快照：526,071,726,080 bytes；没有启动容器或模型。
- Task123 远端输出路径在预检时不存在；没有创建该目录、claim、构建缓存或运行根目录。
- 试点预算上限 60 GiB 未消耗。`task.toml` 为每个任务声明 `storage_mb = 10240`，但这只是环境运行存储配置，不能证明最终镜像和构建临时空间总量；在无安全构建器时无法测量。
- 用户命名空间 `unshare -Ur` 的临时能力探针通过，但它不等价于可用的容器构建器。

## 阻断证据

服务器未安装 Apptainer/Singularity、Podman 或 Buildah。Docker 29.7.1 可用，但其 daemon 使用 `/var/lib/docker`，安全选项未显示 rootless；当前用户处于 `docker` 组。因共享 rootful daemon 的隔离及资源影响无法得到保证，本任务没有用它构建镜像。`dockerd-rootless-setuptool.sh check` 明确因 rootful Docker 正在运行且可访问而终止；同时缺少 `newuidmap`、`newgidmap`、`fuse-overlayfs`、`slirp4netns` 和 `vpnkit`。`nerdctl` 客户端存在，但未发现活动的用户级 Docker/containerd 服务；不将其指向共享 daemon。

构建配方也不是完全封闭的离线输入：四份 Dockerfile 使用 `ubuntu:22.04` 标签，并在构建时运行 apt/pip 安装；`container.def` 引用本地 `./ubuntu_22.04.sif`，已知路径中未找到该基础镜像；`tests/test.sh` 会通过网络安装 uv 并运行 pytest。未来如获得独立用户态运行时，需先固定并记录基础镜像 digest、外部依赖来源及构建输出身份，再判断能否在 60 GiB 总预算内构建。此项是后续需要解决的可复现性/预算问题，不是本次实际构建失败，因为没有启动构建。

## 每任务资格结果

| Index / task | 源树与 Verifier 身份 | 历史 SIF | 本次 build | pristine / reference Verifier | reset | 结果 |
|---|---|---|---|---|---|---|
| 134 `f592bd63` | PASS | 不存在 | 未启动 | 未运行 | 未运行 | `ENV_NOT_QUALIFIED` |
| 135 `77c55706` | PASS | 不存在 | 未启动 | 未运行 | 未运行 | `ENV_NOT_QUALIFIED` |
| 149 `d1b8653e` | PASS | 不存在 | 未启动 | 未运行 | 未运行 | `ENV_NOT_QUALIFIED` |
| 150 `6c29145d` | PASS | 不存在 | 未启动 | 未运行 | 未运行 | `ENV_NOT_QUALIFIED` |

没有读取或执行参考解，没有调用 Verifier，也没有把 Task87 的历史 reward 当作本次资格结果。没有生成可被误认作验证结果的构建或运行日志；只读预检记录见 `evidence/TASK123_READONLY_PREFLIGHT.txt`。

## 后续门槛

若要恢复这条路线，需要先提供一个经授权的、专属于该用户且不会使用共享 rootful daemon 的用户态容器构建与运行环境，并确认配额/磁盘预算。Task123 不会自动安装系统包、配置共享 Docker、设置新的 daemon 或重试。满足这些外部条件后，应另行决定是否开启新的有界任务；本次 0/4 结论和所有输入身份保持不变。

本次没有 GPU、模型推理、训练、正式评估、Task122 24 任务批量构建或生产 Claim。
