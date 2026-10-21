# Task119｜Preclaim 执行结果

## 裁定

状态：`PRECLAIM_BLOCKED`。Task118 仍为 `FAILED / ONE_SHOT_CONSUMED`，其 Claim 与现场未复用、未修改。Task119 没有创建 Claim，也没有正式运行目录；候选模型没有加载，生成请求为 0，模型能力结果仍为 `NOT EVALUATED`。

## 已通过的门禁

- 部署分支 `codex/task119-vllm-gpu-device-map-20261021`，提交 `989a09740e64d0cd297e2cedb424700a3d083a2a`；服务器 checkout 干净，Python 为固定 3.12.14。
- Task119 CPU 测试 14/14、Task118 回归 24/24；Task119 self-test、语法检查及 diff 检查通过。
- model-free preflight 通过：冻结候选树 SHA、Task86 DEV40 manifest SHA、40 槽身份、历史对照身份和运行时版本均匹配。
- 映射计划为 `CUDA_DEVICE_ORDER=PCI_BUS_ID`、`CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7`；NVML index/PCI 顺序与冻结 UUID 顺序相符。
- preflight 时可用磁盘 `712,726,728,704` bytes、可用内存 `525,335,502,848` bytes。这是执行时快照，不代表未来资源保证。

## 真实 vLLM 探针

固定 Python 启动了真实 vLLM 0.9.2 子进程；平台自动识别为 CUDA。探针成功到达 UUID 格式负向控制并按预期拒绝 UUID 字符串。随后在 CUDA Driver API PCI 地址与 `nvidia-smi`/NVML PCI 字符串比较处退出，错误为：

```text
CUDA Driver API PCI identity disagrees with nvidia-smi/NVML
```

根据程序执行顺序，CUDA Driver API 返回的 UUID 顺序在该检查之前已与冻结 UUID 顺序匹配；失败发生于 PCI 比较。因此，vLLM 数字设备映射函数、八卡 CUDA capability 查询和 TP4 子集检查均未完成。探针没有把比较前读取到的实际 PCI 字符串写入日志，现有证据不能区分 PCI 格式表示差异与实际映射不一致；不将其推断为已确认硬件错配，也不声称探针通过。

探针子进程退出后，独立现场复核：8 张 GPU 显存均 0、利用率均 0、compute-app 列表为空；`TASK119_EVAL_CLAIM.json`、`runs/` 与正式 `TASK119_VLLM_DEVICE_PROBE.json` 均不存在。preclaim 失败收据已写入并保留。

## 证据索引

受控服务器根目录：`/mnt/data/ywj/task119_posthoc_sft_dev40_20261021/`。

| 证据 | SHA256 |
|---|---|
| `status/TASK119_FIXED_PYTHON_CPU_TESTS.log` | `73096df98645b7364fae642ecd4430b2e4a9d0625487a59f185c54b9c1949155` |
| `status/TASK119_MODEL_FREE_PREFLIGHT.log` | `79f807aa4032c4b6759b580876e0bd8898fc726fcd93fde8020bc4803bf38186` |
| `status/TASK119_PREFLIGHT.json` | `3cdd059bef4f69810f675b8d3827291fed6cda1ea71735868964b360f33c68c1` |
| `status/TASK119_CORE_PREFLIGHT.json` | `4ff7131f2a588814d9bc7e272fb532095e953c4b72713f722743826417206dde` |
| `status/TASK119_RESOURCE_PREFLIGHT.json` | `2e133179c64d790f5bcdb0647a7d2585aa34c401a20f6fcbdc1c57ba20b83bbc` |
| `status/TASK119_GPU_INDEX_MAP.json` | `1baf76f064ac166e61e8ed1621e4df36c7c8f17bbd34f8304ff2a48b1c86343f` |
| `status/TASK119_PROBE_LAUNCH.log` | `eb6484e77c1b9f8af5d9a0eff1f0f217bd2543ae566c12126f89ed11a796309b` |
| `status/TASK119_VLLM_DEVICE_PROBE.stdout.log` | `f7969530b6f97c513d72f64959367bc2e2e03711fd073c5bfca88df504bb5ad6` |
| `status/TASK119_VLLM_DEVICE_PROBE.stderr.log` | `49b95f7535b6df2206091b1d6e8277fc9e459fbb38a1d74f90972aa5e8cd2450` |
| `status/TASK119_PRECLAIM_FAILURE.json` | `80f18e1a9f8bec617af9c3deb4b2f782fc6b5749a9155b0da89a671ce48307b4` |

五份不含模型原始输出或凭据的日志已复制到本分支 `evidence/`。完整结构化 preflight 与设备快照保留在服务器受控目录。

## 停止边界

本次探针证据已封存；不在同一 Task119 运行目录覆盖日志或再次运行探针。由于真实 probe 门禁未通过，不创建 Task119 Claim、不加载候选模型、不启动 DEV40。若后续要修正 PCI identity 比较并验证，需先由 Supervisor 决定是否为新的代码/状态目录授权新的 preclaim probe；当前任务到此为止。
