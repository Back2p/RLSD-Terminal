# Task159-P1｜Task86 A/B/C 训练接线与配置冻结

## 裁定

**配置与 CPU 工程门禁通过；真实 GPU 训练仍为 `TRAIN_GO_NO_GO = NO_GO`。**

Task86 TRAIN10、Task117 初始化、三种方法配置及真实 SkyRL 环境注册入口已经接通并冻结。服务器上的实际 `skyrl_gym.make()` 构造探针、SkyRL 配置校验和方法梯度正控均通过。本任务没有加载模型、启动 SIF/任务环境、执行 rollout、运行 Critic/Teacher 前向或进行 optimizer update；没有创建 Claim、正式运行目录或 checkpoint。

执行代码提交：`af6e2bfc192d080672000fe1eccd9ab1790a0906`  
分支：[codex/task159-p1-task86-wiring](https://github.com/Back2p/RLSD-Terminal/tree/codex/task159-p1-task86-wiring)

## 已核验事实

| 项目 | 结果 | 边界 |
|---|---|---|
| 服务器执行身份 | `lh4090-node031`，Python 3.12.14，执行 checkout 干净且 HEAD 精确匹配 | 只确认服务器身份；不代表 GPU 空闲 |
| Task86 数据 | 冻结 Parquet SHA `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c`；20 行、10 个 TRAIN task、5 次 update、每次 4 个 task | 与已记录 held-out ID 无交集不等于盲测；DEV40 已反复观察 |
| 每行环境身份 | 20 行 `env_class` 均为冻结 H8 ID；10 个任务各自的 `sif_path`、`sif_sha256`、`source_path`、`task_tree_sha256` 均原样保留在输入 Parquet；共同 `source_commit=99f4c74b75faacf21e53d3dc01df170902e924cb`，Verifier timeout=300s | 只读检查了身份字段名称/基数与共同字段值，不输出路径、task 内容或答案；没有启动 SIF/Verifier |
| 环境注册 | 冻结 `env_class` 为 `termigen_formal_v23_h8_screen`，entry point 为 `n20_termigen_adapter:N20TermiGenSkyRLEnv` | 真实 Ray CPU worker 中调用 `skyrl_gym.make()` 并解析到正确类；adapter 未启动，未调用 init/reset/step/finalize 或 Verifier |
| resolved-config | A/B/C 三份均通过服务器 SkyRL `validate_cfg()` | 只校验配置结构和静态约束，不加载 tokenizer/权重 |
| 固定服务器回归 | `30 passed` | `tests/test_task86_wiring.py`、`tests/test_terminal_rlsd.py`、`tests/test_turn_credit.py` |
| Task158 梯度正控 | PASS | 实际生产 credit/PolicyLoss 路径上的合成 CPU 张量；非模型 forward 或真实 update |
| Teacher 特权输入 | Task86 20/20 行 guideline 与冻结 Task83 TRAIN 来源匹配；guideline 不进入学生 prompt 或环境 adapter 参数 | C 的 Teacher 实际 forward 未运行 |
| 执行状态 | A/B/C run root 均不存在；未发现 Task159 Claim、`RUN_STARTED` 或消费标记 | 没有训练产物 |

机器结果和固定服务器日志位于 [`evidence/task159_p1_server_af6e2bf`](/Users/yaowenjia/Documents/读研/实习/RLSD-Terminal-task158-worktree/evidence/task159_p1_server_af6e2bf)。完整配置副本位于 [`configs/task159_seed17`](/Users/yaowenjia/Documents/读研/实习/RLSD-Terminal-task158-worktree/configs/task159_seed17)；服务器运行端使用 `/mnt/data/ywj/task159_p1_seed17_20261024/configs_v2/` 中与下列 SHA 一致的原文件。配置绑定执行 checkout 路径及代码 SHA，不能挪到其他 checkout 直接运行。

## 三组冻结配置

| 条件 | 用途 | resolved-config SHA256 |
|---|---|---|
| A `baseline` | 原始 GRPO episode advantage，不启用 Hindsight/RLSD | `92da858875862313d87bac5b608848f65cb9a77863a5a872c735af365446a7a2` |
| B `hindsight` | Hindsight Critic turn credit | `1b52e873a4de04a18205618cb6b5d7ca4c9ea82281a0617b7a56c6c8fd5a57a0` |
| C `hierarchical` | 与 B 相同的 Hindsight 配置，再加 RLSD token credit | `4e27ffc69f0751a9b8dbd7595b7b59ad6371ac42fdc94a950234eafcf0c7557a` |

三组共同使用同一个 `M2_POSTHOC_CANDIDATE` 初始化树（14 个文件、16,397,433,728 bytes，Task117 树 SHA `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`）、同一份 Task86 TRAIN10 顺序、seed 17、H8、4 rollouts/task/update、5 updates、相同生成和 optimizer 设置。每组 80 rollouts；三组独立从同一初始权重开始，互不接续。仅方法选择字段及各组 run/name/证据输出路径不同，详见 [`TASK159_P1_CONFIG_DIFFERENCES.json`](/Users/yaowenjia/Documents/读研/实习/RLSD-Terminal-task158-worktree/docs/TASK159_P1_CONFIG_DIFFERENCES.json)。

该模型必须继续称为 `M2_POSTHOC_CANDIDATE`：这是 Task115/117 的事后候选产物，不是标准完成的 SFT checkpoint。模型树 SHA 匹配不证明模型能够加载，也不修复其训练来源限制。

Task86 的 task-specific SIF/source/tree 字段不被展开重写到新数据；resolved-config 指向原 Parquet，并绑定其完整 SHA256。这里验证的是冻结输入身份仍在，不是这些历史 SIF 能在当前运行时启动。

## Hindsight / RLSD 输入合同

- Task86 TRAIN Parquet 中 20/20 条 guideline 都与冻结 Task83 TRAIN 数据中的唯一 task guideline 匹配；只保存身份摘要，不在报告中公开 guideline 正文。
- guideline 仅进入 C 组 Teacher 专用上下文，不传给学生 prompt 或 TermiGen adapter。Teacher 与 Student 使用同一 Task117 模型身份；Teacher 路径在代码中为 no-grad。
- Teacher 目标直接复用学生采样的 `response_ids`，并在训练输入和 provenance 中再次逐条核对；没有将动作文本解码后重新分词。
- B/C 共用 Critic 模型身份与参数：同一候选模型、inference-only、每组最多 80 次 trajectory scoring、每次最多 128 个输出 token、无效输出比例上限 5%。A 不启动 Critic。
- CPU 梯度正控证明 action-mask 位置能通过生产 loss 路径产生预期梯度变化、observation token 不产生梯度、Teacher tensor 不收 actor 梯度、零方差组仍保持零信号。实际运行中的 tokenizer 对齐、Teacher/Student log-prob 差、token 权重裁剪比例及有效变化比例仍待真实模型前向测量。

## 资源估算与运行边界

服务器只读快照（`2026-10-23T16:36:26Z`）：8 × RTX 4090；系统可用内存约 489.8 GiB；`/mnt/data` 可用约 654.5 GiB；根文件系统可用约 47.5 GiB。这里只读了 GPU 型号清单，没有查询进程、占用者或独占状态，因此不能据此宣称 GPU 可用。

按配置，学生 vLLM TP=4、policy/ref placement=4 GPU；B/C 的 Hindsight Critic TP=2，代码先释放学生推理 engine 再创建 Critic，避免两套推理 engine 同时驻留。保守的运行排期仍应预留整机 8 张卡；实际显存峰值、Ray placement 成功与训练吞吐都没有实测。学生 vLLM `gpu_memory_utilization=0.40`，Critic 为 `0.45`，不是完整训练显存保证。建议 GPU 运行前再单独取得资源持有人确认和空闲快照。

每组预算：5 optimizer updates、80 rollouts，最多 8 turns/rollout、每次生成最多 4096 tokens（上限 640 次学生生成请求/组）；B/C 各最多 80 次 Critic 请求、128 输出 tokens/次。C 的 Teacher 对采样 token 做 no-grad scoring，不另增 generation 请求。三组总计最多 240 rollouts、15 updates、1,920 次学生生成请求及 160 次 Critic 请求；真实停止可能使实际请求更少。

磁盘只作规划估计：Task117 权重树为 15.27 GiB。沿用 Task86 保守预留形式“2 × 模型树 + 80 GiB 运行/cache/log/slack”，约 110.5 GiB/组、三组保留时约 331.6 GiB。该数值不是 Task159 的实测峰值，也不替代每组开跑前的共享盘复核；当前 654.5 GiB 空余不是预留额度。主机可用内存远高于 Task86 既有 64 GiB 运行门槛，但 Task159 实际峰值 RAM 未测。

## 仍未验证 / 唯一放行阻断

配置、CPU 回归、SkyRL 校验及真实注册构造都已通过；当前唯一放行阻断是：**尚无独立 GPU 执行授权/整机资源预留，也没有该候选模型的真实 GPU load + 首次 optimizer-update smoke。**在此之前不能把 `TRAIN_GO_NO_GO` 改为 GO。

尚未执行且不能由本次 CPU 证据替代的链路：真实 SkyRL generator、多轮模型生成、Task86 SIF 启动与 Terminal action/observation、Critic vLLM 推理、Teacher no-grad 前向、policy update、checkpoint/export 恢复验证。这里不是说这些环节已失败，而是它们均为 NOT RUN。

下列命令是被冻结配置对应的生产入口，**仅供另行授权后使用；本次没有执行**。必须按 A→B→C 顺序逐组运行，不能并行。运行前需重新确认 8 卡资源、内存与 `/mnt/data` 余量，并确认服务器 checkout 位于干净的 `af6e2bfc192d080672000fe1eccd9ab1790a0906`。

```bash
# A — baseline；须另行授权，不要在当前 NO-GO 状态执行
cd /mnt/data/ywj/task159_p1_seed17_20261024/project
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 \
PYTHONPATH=/mnt/data/ywj/task159_p1_seed17_20261024/project/src \
RAY_TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/baseline/runtime/ray \
TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/baseline/runtime/tmp \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
scripts/turn_credit_pilot_train.py \
--resolved-config /mnt/data/ywj/task159_p1_seed17_20261024/configs_v2/TASK159_BASELINE_SEED17_RESOLVED.json

# B — hindsight；A 结束并封存后，另行授权才可执行
cd /mnt/data/ywj/task159_p1_seed17_20261024/project
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 \
PYTHONPATH=/mnt/data/ywj/task159_p1_seed17_20261024/project/src \
RAY_TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hindsight/runtime/ray \
TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hindsight/runtime/tmp \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
scripts/turn_credit_pilot_train.py \
--resolved-config /mnt/data/ywj/task159_p1_seed17_20261024/configs_v2/TASK159_HINDSIGHT_SEED17_RESOLVED.json

# C — hierarchical；B 结束并封存后，另行授权才可执行
cd /mnt/data/ywj/task159_p1_seed17_20261024/project
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 \
PYTHONPATH=/mnt/data/ywj/task159_p1_seed17_20261024/project/src \
RAY_TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hierarchical/runtime/ray \
TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hierarchical/runtime/tmp \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
scripts/turn_credit_pilot_train.py \
--resolved-config /mnt/data/ywj/task159_p1_seed17_20261024/configs_v2/TASK159_HIERARCHICAL_SEED17_RESOLVED.json
```

**本任务结论：`CONFIG_AND_CPU_PREFLIGHT_PASS`; `TRAIN_GO_NO_GO = NO_GO`; Claim/GPU/model/update 均未启动。**
