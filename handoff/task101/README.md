# Task101｜服务器磁盘只读盘点

Issue #21 交付包。快照来自 `lh4090-node031`，2026-10-20 17:47:51 Asia/Shanghai。

文件说明：
- `DISK_USAGE_AUDIT.md`：df/du快照、差异解释、结论和清理边界。
- `DISK_TOP_PATHS.csv`：一级目录与根目录apparent大小；扫描因权限受限而不完整。
- `PROTECTED_ASSET_DEPENDENCIES.md`：模型、训练结果与10个SIF的依赖和SHA核验。
- `PROPOSED_CLEANUP_MANIFEST.csv`：清理候选；全部 `NONE_NOT_AUTHORIZED`，预计可立即释放0 B。
- `TASK101_HOTSPOT_DEEP_DIVE.md` / `.csv`：Task03/Task04/N36的checkpoint、export、compat与stage路径级细分。Task04两个约32.78 GB stage仅列人工复核，不是删除建议。
- `READ_ONLY_COMMANDS.md`：复核用只读命令。

本交付没有执行任何删除或清理。磁盘总量、df已用和du部分统计口径不同；不得把差额推定为可释放空间。
