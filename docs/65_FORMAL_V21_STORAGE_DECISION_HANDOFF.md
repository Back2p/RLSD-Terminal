# Formal v2.1 Storage / Runtime Decision Handoff

更新时间：2026-09-18  
仓库 `main`：`fa3b82a8448afa638cdfa81e0f688f54eeb82114`

## 结论摘要

Formal v2.1 training-screen 目前暂停在 ordered index 32。前 18 个 training-screen ranks（index 14–31）已经完成并保持有效；index 32 在本地 Docker BuildKit 磁盘压力下中断，尚未获得结构性结果，因此不能计为失败。index 33 及以后尚未触碰。

当前本机内置盘空间已恢复到约 32GiB，超过此前 25GiB 的恢复门槛，因此可以尝试从 index 32 原位继续。但 Docker Desktop 仍使用内置盘，未迁移到外接 SSD；对于剩余约 30 个 candidate，内置盘方案只能逐个运行并持续监控，不能保证完整 screening window 安全完成。

## 科学状态

| 项目 | 当前状态 |
|---|---|
| Training-screen ranks | 18/48 已完成 |
| 已完成 ordered indices | 14–31 |
| 当前恢复点 | index 32 `memory_leak_training_medium` |
| index 32 | `UNRESOLVED_INFRA_INTERRUPTED`，不是结构失败 |
| index 33+ | 未触碰 |
| Qwen/model reward rollout | 0 |
| training / optimizer update | 0 |
| formal evaluation | 0 |
| blind set | 不变，仍为 primary 0–11、alternate 12–13 |

## 当前资源证据

### 内置盘与 Docker

- 内置盘可用：约 `32GiB`（最近 `df` 读数约 `33,508,320 KiB`）。
- Docker Desktop active VM disk 仍是：

  `/Users/yaowenjia/Library/Containers/com.docker.docker/Data/vms/0/data/Docker.raw`

- `Docker.raw` 主机实际占用约 `16GiB`，表观文件大小约 `245GB`。
- Docker images：约 `4.795GB`，其中约 `1.888GB` 可回收。
- Containers：`0B`。
- Volumes：`0B`。
- BuildKit cache：约 `15.58GB`，当前主要为 shared cache。
- Docker/Buildx：运行正常，builder 支持 `linux/amd64`。

### 外接 SSD

- 挂载点：`/Volumes/WD-1TBSSD - Data`
- 当前可用：约 `492GiB`。
- APFS，`Volume Read-Only: No`，临时写入测试通过。
- 目标目录可写：

  `/Volumes/WD-1TBSSD - Data/DockerDesktopData`

- 但外接目录中没有 active `Docker.raw`；Docker virtualization 进程仍明确指向内置盘。因此 Docker disk image relocation 尚未通过验证。

## 两种可选路径

### 方案 A：继续使用内置盘

可以从 index 32 原位尝试一次。每个 candidate 完成服务器 hash/SIF/结构验收后，立即删除本地 tar 与对应 Docker image；不执行全局 Docker 清理。

风险：index 32 的 Dockerfile 含 `torch/torchvision`，单次 build 会显著增加 BuildKit cache 和临时空间占用。当前约 32GiB 只提供有限余量，无法保证剩余约 30 个 candidate 全部完成。若空间再次下降或 Docker build 卡住，必须停在当前 candidate，不得跳过。

### 方案 B：先完成 Docker Desktop 外接 SSD 迁移

在 Docker Desktop 设置中选择：

`/Volumes/WD-1TBSSD - Data/DockerDesktop`

点击 `Apply & restart` 后，重新检查 `com.docker.virtualization --disk` 参数必须指向外接路径，并确认外接目录出现 active Docker disk image。通过后再从 index 32 原位恢复，长期风险显著更低。

## 建议网页端决策

优先选择方案 B：先完成并验证 Docker active disk image 迁移，再继续 48-task screening。

若不希望继续处理 Docker Desktop 迁移，可批准方案 A 仅尝试 index 32；这不改变科学协议，但应接受可能再次因本地存储压力暂停的运行时风险。

## 安全与完整性边界

- 本轮没有启动 Qwen、reward screening、critic、teacher、训练或评估。
- 没有删除服务器 SIF、structural evidence、blind manifest 或正式实验资产。
- 之前的 BuildKit 清理只使用了 `docker buildx prune --builder desktop-linux --force`；没有执行 `docker system prune -a`，没有删除 volumes。
- 当前不应把 index 32 标记为 candidate failure，也不应从 index 33 开始。

## 关键证据位置

- 当前任务协议：`codex/CURRENT_TASK.md`
- corrected blind manifest：`docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json`
- 本地 structural result cache：`/tmp/formal_v21_materialization/training_results/`
- 服务器 materialization root：`/mnt/data/ywj/formal_v21_materialization/`
