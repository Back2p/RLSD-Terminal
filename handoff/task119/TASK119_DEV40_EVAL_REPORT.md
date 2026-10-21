# Task119｜Post-hoc SFT 候选固定 DEV40 评估

## 当前状态

`PRECLAIM_BLOCKED`。Task118 保持 `FAILED / ONE_SHOT_CONSUMED`；Task119 没有创建 claim，模型没有加载，生成请求为 0，候选模型能力结果仍为 `NOT EVALUATED`。真实 vLLM 探针在 CUDA Driver API PCI 身份比较处失败，未进入 capability 和 TP4 验证。

不能把 Task118 的模型加载失败记成 0/40，也不能把设备枚举或 CPU 测试当作候选模型成绩。

## 已完成的准备

- 以 Task118 封存提交 `2791a2227cc308a458177316ac65aa4e549286e8` 为父提交，建立独立 Task119 分支。
- 新增启动层设备映射：只有冻结 UUID 集合与 PCI/NVML 顺序核对通过，才构造数字格式 `CUDA_VISIBLE_DEVICES`。
- 新增固定服务器 Python 下真实 vLLM 0.9.2 的模型无关设备探针；探针要求验证 CUDA Driver API UUID/PCI、vLLM 映射与 capability、TP4 子集及 UUID 负向控制。
- Task119 CPU 映射与启动门禁测试：本机及服务器固定 Python 均 `14/14 PASS`；Task118 回归两环境均 `24/24 PASS`。服务器 self-test、语法及 diff 检查通过。
- 服务器 model-free preflight 通过，候选树 SHA、manifest SHA、40 槽、映射计划和资源门槛符合冻结值；当时可用磁盘约 712.7 GB，可用内存约 525.3 GB。
- 真实 vLLM 0.9.2 子进程启动，但在 CUDA Driver API PCI 地址与 `nvidia-smi`/NVML PCI 身份比较处失败。未完成设备 capability/TP4 检查；退出后八卡显存和利用率为零。
- Task119 claim、正式 probe receipt 和 runs 目录均不存在；模型加载和生成请求均为 0。Task118 仍封存且未改动。

## 结果

| 指标 | Task119 |
|---|---:|
| 最终成功槽位 | 尚无结果 |
| DEV40 成功率 | `NOT EVALUATED` |
| 模型权重加载 | 0（尚未启动正式评估） |
| 生成请求 | 0 |
| Claim | 尚未创建；preclaim probe 阻断 |

## 后续决策门

只有真实 vLLM 0.9.2 探针通过、探针退出后的 GPU 进程清零、设备映射仍一致、模型与历史比较器身份通过、固定 DEV40/Verifier 一致、运行时与磁盘/RAM/显存门禁通过，才按 Task119 新 Claim 执行一次评估。任一条件不通过则 `PRECLAIM_BLOCKED`；Claim 消费后的任何故障均 `FAILED / ONE_SHOT_CONSUMED`，不重试。

## 结果解释边界

完成后应与历史 M0 20/40、旧 M2 9/40 和 M3 24/40 做相同槽位的配对比较。固定 DEV40 已反复观察，不代表独立泛化。Task115 仍因 completion receipt 合同错误而 `FAILED / ONE_SHOT_CONSUMED`；Task116 的事后 Adapter verdict 和 Task117 的 post-hoc merge receipt 是独立凭证，不改写 Task115 原状态。
