# Task103｜TRAIN-only 数据来源与身份审查

## 判定

**部分通过，整体准入仍为 BLOCKED。** Task86 的既定 TRAIN10 与认证轨迹可以在任务 ID 和文件身份层面与 DEV40 隔离；但它们只覆盖 10 个任务，DEV40 已反复观察。更大候选池 Task87 虽有冻结身份和资格记录，当前 82 个合格候选的 SIF 均缺失，因此不能作为现成可运行的新 TRAIN / blind 池。

## 1. Task86 冻结分割和可用数据

冻结依据：

- N20 survivor manifest：`/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/n20_common_survivor_manifest.json`；file SHA256 `6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea`。
- 执行 manifest：`.../training/seed17_n20_controlled_20260927/manifests/n20_execution_manifest.json`；SHA256 `c5d9770377fd320c9771a415905ae19ed49820a8f8b6d3f07c1c1d37df5bf3c4`。
- Task86 split manifest：`/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_split_eval_manifest.json`；SHA256 `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e`。
- 训练 Parquet：SHA256 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`。

Task86 split 规则是基于 task ID 哈希、与 reward 无关，且在成功轨迹审计前冻结。10 个 TRAIN ID 与 10 个 DEV ID 完全不相交；CSV 列出每个任务的 source-tree SHA、冻结 SIF SHA、现场 SIF SHA和 `tests/test_final_state.py` SHA。现场核对结果：20/20 SIF 与冻结哈希一致；TRAIN/DEV 的 source-tree 和 verifier 文件哈希均无交集。全部任务属于同一 `termigen_formal_v23_h8_screen` 环境类；没有 family stratification，所以只能证明当前任务对象/文件身份不重叠，不能证明更广泛的语义任务族或外部来源完全独立。

TRAIN10 的完整 ID：

`86043975, 1ae11682, 7a8866ec, d4f2a584, 15ad2bda, f4786414, 4ad2b6d1, 99eebca3, ed4f1aa3, cc48ff40`。

DEV10 的完整 ID：

`952b8148, 08d6deda, a01cdd99, 1d4e5ca1, 665388ba, 3e3b1919, 4b4baeb2, 6943a3e3, a539b78a, bee558b4`。

## 2. Task97 扩展 SFT 数据候选

位置：`/mnt/data/ywj/task97_expanded_sft_grpo_20261019/preflight_20261019T1500Z/selected_dataset/`。

| 项目 | 只读核验值 |
|---|---|
| 数据集 manifest | `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8` |
| `task97_sft_examples.jsonl` | `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6` |
| 唯一认证成功轨迹 | 48（此前认证 24 + 新增认证 24） |
| Action 样本 / Action token | 265 / 26,654 |
| 任务覆盖 / 截断 | 10 个冻结 TRAIN 任务 / 无截断 |
| 预检状态 | `MODEL_FREE_SFT_DATA_PREFLIGHT_PASS` |
| 模型加载、生成、optimizer、评估 | 均为 0 |

新增 24 条来自 Task36 9 条、Task83 run02 7 条、Task86 M3 TRAIN 轨迹 8 条。固定选择规则按 Task86 TRAIN 顺序轮转、来源排序及 rollout ID 稳定排序，并以 task + 有序 action/observation 序列去重；manifest 声明没有使用 DEV outcome。Task87 历史审计的 127 个额外正例候选中，Task97 统一审计后选入 24 条新增记录；其余候选不应仅凭正 reward 视为已认证样本。Task53 候选审核通过数为 0。

**边界：**这 48 条是同一 10 个 TRAIN 任务中的成功轨迹，不是 48 个独立任务；Task97 只完成数据预检，之后 SFT→Merge→GRPO 链路未接通，未生成 M2′，不能作为新训练结果。API/DeepSeek DEV40 轨迹不在此 SFT 数据集中，也不得因其高分直接挪入训练。

## 3. Task87 更大候选池与环境状态

Task87 身份计划 commit：[`a451f2f2b6d61deb544e0c3824470ceb0c567c66`](https://github.com/Back2p/RLSD-Terminal/blob/a451f2f2b6d61deb544e0c3824470ceb0c567c66/handoff/task87/TASK87_HELDOUT_PLAN.md)。计划记录 dataset revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`、ordered universe SHA `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2e2a7281c34cc1dfc`、qualification runner commit `99f4c74b75faacf21e53d3dc01df170902e924cb`。

固定角色是 58 个候选（DEV 8、TRAIN 40、RESERVE 10）及 24 个 blind 候选（PRIMARY 16、ALTERNATE 8）。资格尝试中，96 个 training proposals 只尝试前 62 个，其中 58 个通过；其余 34 个没有资格证据，不能列为合格。blind 24 条在 model-free qualification 中模型调用数为 0。Task87 plan 同时声明这只是身份角色计划，不代表当前可运行或训练授权。

现场只读核对 `/mnt/data/ywj/formal_v23_clean_pool_qualification_20260921/evidence/per_task/`：86 条记录中，82 条 `RUNTIME_QUALIFIED`、3 条 `RUNTIME_QUALIFICATION_FAILED`、1 条 `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`。82 条合格记录的 SIF 路径全部位于该目录的 `sif/`，当前 82/82 不存在。两个样本环境曾完成容器启动和参考解执行，但 Verifier reward 均为 0 且失败断言未记录；它们不构成 verifier 通过的可运行新增任务。

附带 `TASK87_CANDIDATE_POOL_INDEX.csv` 提供 82 个已冻结角色的 task ID、source-tree SHA、历史 SIF SHA、qualification source commit 和当前 SIF 路径状态。Task87 资格记录没有独立的 verifier 文件 SHA 字段：task tree SHA 可绑定整体任务目录，但不能冒充单独 verifier 代码 SHA。新环境恢复/重建须另行授权并新建 SIF 与 verifier 身份收据，不可把历史 SHA 说成现存镜像 SHA。

## 4. 对已观察 DEV40 的排除规则

Task86 的 DEV10 任务 ID、source-tree SHA 与 verifier 文件 SHA 均与 TRAIN10 不相交；这是当前可证明的任务级隔离。旧 DEV40 已反复用于模型比较、Debug 和能力分析，必须定义为**已观察开发集**，不得用于训练后再宣称独立泛化。

后续若要声称跨任务泛化，必须以任务级身份（含 task tree、SIF、verifier）冻结新的 blind 集，并在任何模型/方法选择前核验训练源的 task/source family 不交叠；如不能证明来源隔离，应保守标记为 `UNKNOWN` 并排除。Task87 新池在当前 SIF 缺失状态下不能填补此准入条件。
