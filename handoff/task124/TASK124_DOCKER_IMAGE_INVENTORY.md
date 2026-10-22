# Task124｜共享 Docker 历史镜像只读盘点

## 结论

在 2026-10-22 02:10–02:12 UTC 的只读快照中，没有找到能够可靠归属于 RLSD-Terminal / Task87、或可直接服务于 Task123 四个固定任务的现成镜像。

四个目标任务的镜像状态均为 `NO_MATCH`：

| Task123 index | Task ID | 镜像判断 |
|---:|---|---|
| 134 | `task_000000_f592bd63` | `NO_MATCH` |
| 135 | `task_000000_77c55706` | `NO_MATCH` |
| 149 | `task_000000_d1b8653e` | `NO_MATCH` |
| 150 | `task_000000_6c29145d` | `NO_MATCH` |

没有发现 `ubuntu:22.04` 或其已知镜像别名。现有 Ubuntu 基础镜像为 24.04 和 26.04，不能代替冻结构建配方中的 22.04，也不能据此认定任务环境等价。

## 范围与方法

- 基线：Task123 commit `3560102fed3eccd2f235a4d1474c2678fe6391b3`。
- Docker context：`default`；Docker Engine `29.7.1`；Docker 根目录 `/var/lib/docker`；存储驱动 `overlayfs`。
- 只读检查完整镜像列表、容器列表、Docker 存储汇总、daemon 根目录和对应文件系统余量；随后只对项目关键词候选及 Ubuntu 候选读取镜像元数据/构建历史，并将候选 Image ID 与容器引用关系交叉核对。
- 完整原始清单和可能含非项目名称/命令的历史只保存在本机权限受限的临时目录；本报告不列其他用户镜像名、容器名或原始构建命令。

## 发现

| 候选类别 | 数量与证据 | 分类 | 可否作为 Task123 环境直接复用 |
|---|---|---|---|
| `local/terminal-bench-2-*` 命名族 | 15 个带标签条目。标签/镜像历史没有找到 RLSD-Terminal、Endless Terminals、Task87、clean-pool 或四个目标短 ID 的来源标记；没有关联容器 | `POSSIBLE_MATCH`（仅可能属于更广义 Terminal-Bench 工作；项目归属未证实） | 否。没有任务级来源绑定，不能代替四个冻结任务环境 |
| 无标签镜像 | 5 个不同 Image ID；检查元数据与构建历史，目标项目关键词命中均为 0 | `NO_MATCH`（在本次可观测证据范围内） | 否 |
| Ubuntu 24.04 | 检出上游版本标记和 digest；`ubuntu:24.04` 与镜像站别名指向同一 Image ID | `EXISTING_IMAGE_IDENTIFIED`（仅识别为通用 Ubuntu 24.04 基础镜像，不是项目任务镜像） | 否。版本与冻结的 Ubuntu 22.04 配方不同 |
| `ubuntu:latest` | 镜像版本标签为 26.04；存在本地别名，但本报告不公开该别名 | `EXISTING_IMAGE_IDENTIFIED`（通用 Ubuntu 26.04 基础镜像） | 否。版本不同 |
| Ubuntu 22.04 | 完整镜像列表未出现 `22.04` Ubuntu tag/别名 | `NO_MATCH` | 否 |

Docker 镜像列表有 43 行、35 个不同 Image ID（包含未标记/中间镜像视图）；`docker system df` 汇总报告 30 个镜像。两者统计口径不同，不能把镜像列表行数当作唯一可复用任务镜像数。列表中的 15 个 Terminal-Bench 候选和 Ubuntu 候选均未关联到已列出的 7 个容器；容器名不在此披露。

Task123 已在其限定搜索路径中找不到四个目标任务的历史 SIF，并记录构建配方使用 Ubuntu 22.04。Task124 的 Docker 盘点没有改变 Task123 的资格结论：四个环境仍未完成 pristine、reference-positive、Verifier 和 reset 资格验证。

## 建议

如 Supervisor 后续批准单任务构建，建议按冻结顺序优先选择 index 134 / `f592bd63`，保持任务集合不变。现有 Terminal-Bench 命名族不能因名称相似而复用；Ubuntu 24.04/26.04 也不能冒充 Ubuntu 22.04。下一次构建前应固定基础镜像 digest 和外部依赖来源，并为 `/var/lib/docker` 单独设定可执行的增量预算与停止余量门槛。当前 Docker 根文件系统只有约 47.5 GiB 可用，Task123 的 60 GiB 总预算不能原样视为当前可用空间。

本任务仅盘点：未执行 `docker build`、`docker run`、`docker pull`、删除、清理、Verifier、模型或 GPU 操作。Task123 的环境状态仍为 `ENV_NOT_QUALIFIED`；Task122 测试池仍为 `INDEPENDENT_POOL_NOT_READY`。
