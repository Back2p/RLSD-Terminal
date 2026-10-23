# Task159-P1｜训练放行裁定

**`TRAIN_GO_NO_GO = NO_GO`。**

代码与配置的 CPU/入口前置检查已通过；当前不允许加载模型或启动 A/B/C。唯一剩余放行阻断是：没有独立 GPU 授权和资源持有人确认，且真实模型加载、vLLM/Task86 环境初始化及首次 optimizer update 尚未验证。

已通过的检查：服务器 3.12.14 定向回归 30/30；Task158 生产 Actor-Loss CPU 正控；三份配置均通过真实 SkyRL `validate_cfg()`；真实 Ray worker 执行目标环境注册并调用 `skyrl_gym.make()`，解析为冻结 N20 adapter。该构造探针刻意未调用环境 `init/reset/step`，所以不表示 SIF、Verifier、Critic、Teacher 或模型运行可用。

## 固定的 seed17 运行量

- 每组：5 updates × 4 task/update × 4 rollouts/task = 80 rollouts。
- 学生生成：H8、单请求最多 4096 tokens，最多 640 requests/组。
- B/C Hindsight：最多 80 Critic requests/组，128 output tokens/request；B/C 共用 Critic 配置。
- C RLSD：与学生 response token IDs 精确相同的序列，由同一模型 no-grad scoring；一次训练运行可实际记录的 Teacher/Student log-prob 差、裁剪比例和有效权重变化比例尚未获得。
- 三组总预算上限：240 rollouts、15 optimizer updates、1,920 学生 generation requests 和 160 Critic requests。

## 资源估算（非预约）

2026-10-23T16:36:26Z 只读快照：8×RTX 4090；可用 RAM 约 489.8 GiB；`/mnt/data` 约 654.5 GiB；根盘约 47.5 GiB。没有查询 GPU 进程或占用者，也未获得独占预约。

按配置，policy/ref 为 4-GPU placement、学生 vLLM 为 TP4；Hindsight Critic 是 TP2，代码按顺序释放学生推理 engine 后运行 Critic。因此计划按整机 8 卡可用来排期；显存峰值仍未实测。学生 vLLM/critic 的利用率参数分别为 0.40/0.45，不能视为显存峰值证明。

磁盘暂按 Task86 既有保守估算方法，`2×15.27 GiB 模型树 + 80 GiB 运行/cache/log/slack ≈ 110.5 GiB/组`；三组结果都保留时约 331.6 GiB。该估算未被 Task159 训练验证，且共享盘会变化；正式授权前须逐组重新查空间并保留同等余量。

## 精确入口（未执行）

以下命令使用 Task159 服务器原始 checkout/config 路径，并要求 checkout 是干净的执行代码提交 `af6e2bfc192d080672000fe1eccd9ab1790a0906`。这些命令本身会启动训练，当前只为以后经单独批准时提供可复核入口；必须顺序运行，绝不可并行。

```bash
# A — baseline；当前 NO-GO，禁止执行
cd /mnt/data/ywj/task159_p1_seed17_20261024/project
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 PYTHONPATH=/mnt/data/ywj/task159_p1_seed17_20261024/project/src RAY_TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/baseline/runtime/ray TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/baseline/runtime/tmp /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python scripts/turn_credit_pilot_train.py --resolved-config /mnt/data/ywj/task159_p1_seed17_20261024/configs_v2/TASK159_BASELINE_SEED17_RESOLVED.json

# B — hindsight；A 完成/封存且另行批准后才可执行
cd /mnt/data/ywj/task159_p1_seed17_20261024/project
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 PYTHONPATH=/mnt/data/ywj/task159_p1_seed17_20261024/project/src RAY_TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hindsight/runtime/ray TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hindsight/runtime/tmp /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python scripts/turn_credit_pilot_train.py --resolved-config /mnt/data/ywj/task159_p1_seed17_20261024/configs_v2/TASK159_HINDSIGHT_SEED17_RESOLVED.json

# C — hierarchical；B 完成/封存且另行批准后才可执行
cd /mnt/data/ywj/task159_p1_seed17_20261024/project
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 PYTHONPATH=/mnt/data/ywj/task159_p1_seed17_20261024/project/src RAY_TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hierarchical/runtime/ray TMPDIR=/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hierarchical/runtime/tmp /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python scripts/turn_credit_pilot_train.py --resolved-config /mnt/data/ywj/task159_p1_seed17_20261024/configs_v2/TASK159_HIERARCHICAL_SEED17_RESOLVED.json
```

**当前最终状态：配置已冻结、生产配置和构造器 CPU 检查通过、训练未启动；需 Supervisor 单独批准 GPU load/update smoke。**
