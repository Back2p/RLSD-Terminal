# Task107｜Task106 FileExistsError 定向 RCA

## 结论

**根因：`VERIFIED`（确定的代码缺陷）；Task106 历史异常与该路径的精确绑定：`PARTIAL`。**

Pristine 与 Positive 控制组各自创建了控制组目录，但两者调用 pinned generator 装配器时传入同一个 `run_root`。装配器又把固定目录命名为 `run_root/runtime_assembly`。第一次装配创建 `skyrl-train/skyrl_train/generators`；第二次以默认 `exist_ok=False` 再创建同一路径，确定会抛出 `FileExistsError`。这是可由 Task106 原始代码直接复现的目录碰撞，不是根据异常消息摘要推断出来的。

历史 `TASK106_FAILURE.json` 没有 traceback 或 phase 字段，故无法声称观察到了运行时异常的确切栈帧。保留现场的阶段顺序与代码路径相符，并把失败定位到 Positive 控制组的 runtime assembly 阶段；精确历史调用点仍记为 `PARTIAL`。

## 证据

| 证据 | 观察 | 等级 |
|---|---|---|
| Task106 原始代码，commit `b160049e7d226d49a200b50f263e3fc0e547c0e7`，`scripts/task106_real_env_smoke.py:732–738` | `_assemble_pinned_generator(repo_root, run_root, ...)` 将 `assembly` 固定为 `run_root/runtime_assembly`，随后创建 `skyrl_file.parent`，调用未指定 `exist_ok`（默认拒绝已存在目录）。 | VERIFIED |
| 同一 commit，`:919–991` | `_make_control_generator` 已按 control 创建 `controls/<control>/...`，但仍把公共 `run_root` 传给装配器。 | VERIFIED |
| 远端现场身份 | Claim SHA256 `27748d01413a1334c00178ee072573e5279032adca25be3843d8a37c6da8ff19`，状态 `CONSUMED`；Failure SHA256 `ce65c12af8c3167a9a7a2d3509a53724555df8832549a6e2dbdcd23b43ab570d`，类型 `FileExistsError`，时间 `2026-10-20T14:42:12.557652Z`。 | VERIFIED |
| 现场阶段文件 | 公共 `runtime_assembly/skyrl-train/skyrl_train/generators/skyrl_gym_generator.py` 已存在；Pristine `CONTROL_RESULT.json` 存在（reward 0、7 events）；Positive 的 runtime、receipts、cache、relay-log 目录已创建，但其 `CONTROL_RESULT.json` 不存在；顶层 summary 也不存在。 | VERIFIED |
| 元数据顺序 | 公共 assembly 建于约 `14:42:06.860Z`；Pristine 结果约 `14:42:10.516Z`；Positive 私有 runtime/receipts 约 `14:42:11.524Z`、cache 约 `14:42:11.856Z`、logs 约 `14:42:12.552Z`；failure marker 的记录时间为 `14:42:12.557652Z`。 | VERIFIED（时间顺序） |
| 精确异常栈帧 | 原 marker 只保存异常类型和异常消息 SHA256，没有 traceback、phase 或原始消息。没有使用消息 SHA256 反推路径。 | UNKNOWN |
| 隔离的 CPU 复现 | Task107 测试在临时目录执行原来的共享路径 `mkdir(parents=True, mode=0o700)` 序列，第二控制组确定得到 `FileExistsError`；新路径下两组顺序装配通过。 | VERIFIED |

## 排除与边界

- Positive 的 `termigen_runtime`、`receipts`、私有 cache 和私有 relay-log 目录均位于 Positive 自己的 control root；这些目录不是已证实的共享路径碰撞源。
- 不能由当前证据断言真实容器已启动；该失败发生在 generator 组装/启动调用之前，Task106 没有完成 Positive 结果。
- Task106 claim、failure marker、Pristine receipt/result、Positive 的部分目录均未改写、删除或恢复。Task107 CPU 测试写入了独立目录 `/mnt/data/ywj/task107_task106_fileexists_rca_20261020`。
- Task106 既有 qualification 绑定旧 runtime bundle SHA。修复代码不能沿用该旧资格作为未来运行凭证；本任务不授权重新资格检查或真实环境执行。
