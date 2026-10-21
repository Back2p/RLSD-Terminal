# Task119｜GPU 设备映射与 vLLM 探针

状态：`PRECLAIM_PENDING_REAL_PROBE`。本文件先记录 Task118 根因和映射规则；只有生产固定 Python 下的真实 vLLM 0.9.2 探针通过后，才可把设备兼容门记为 PASS。

## 已确认的 Task118 根因

Task118 在模型加载和生成之前失败。vLLM 0.9.2 的实际路径调用 `Platform.device_id_to_physical_device_id()`，该函数读取 `CUDA_VISIBLE_DEVICES` 项后执行 `int(physical_device_id)`。Task118 将 GPU UUID 直接放入该变量，因此 UUID 字符串不能转换为整数。Task118 claim 已消费、模型权重加载数和生成请求数均为 0；本次不恢复它，也不把它记作 0/40。

固定服务器的静态源码检查显示：

- vLLM：`0.9.2`
- 平台：`vllm.platforms.cuda.NvmlCudaPlatform`
- 设备映射方法：`vllm/platforms/interface.py`
- capability 方法：`vllm/platforms/cuda.py`

## 已读到的服务器 GPU 快照

`lh4090-node031`，UTC `2026-10-21T14:21:40Z`。8 张卡均为 NVIDIA RTX 4090；查询快照中显存使用量与利用率均为 0。GPU NVML index、UUID 和 PCI bus ID 与 Task86 冻结的授权 UUID 顺序逐项一致：

| NVML index / PCI-order ordinal | UUID | PCI bus ID |
|---:|---|---|
| 0 | `GPU-76a1c4d1-4f62-4d52-081d-0d3406025924` | `00000000:01:00.0` |
| 1 | `GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7` | `00000000:23:00.0` |
| 2 | `GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39` | `00000000:41:00.0` |
| 3 | `GPU-73ef710e-5c90-9bda-cd02-40f0295154ec` | `00000000:61:00.0` |
| 4 | `GPU-c864a3c2-62de-9294-0351-07ac36735d4f` | `00000000:81:00.0` |
| 5 | `GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a` | `00000000:A1:00.0` |
| 6 | `GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7` | `00000000:C1:00.0` |
| 7 | `GPU-5445fba8-bd1c-f11f-889b-280f85e7859c` | `00000000:E1:00.0` |

同期快照中 `/mnt/data/ywj` 可用空间约 712.8 GB，主机可用内存约 526.1 GB；Task119 根目录当时不存在。它们是时间点快照，不能替代正式启动前的实时资源核验。

## Task119 的修复方式

Task119 不改 vLLM、模型、采样、Verifier 或 Task86 evaluator。启动层先从 `nvidia-smi` 读取 index、UUID、PCI bus ID 和设备状态；仅当 UUID 集合恰为冻结的八张卡、NVML index 与 PCI 排序序号一致时，才生成数字 `CUDA_VISIBLE_DEVICES`。随后在 CUDA 导入之前固定 `CUDA_DEVICE_ORDER=PCI_BUS_ID`。

这一步只生成映射候选，不足以证明映射真实正确。因此独立子进程还必须：

1. 调用 CUDA Driver API 读取 8 个可见逻辑设备的 UUID 与 PCI bus ID，并与预期顺序逐个比对。
2. 对全部 8 张卡以及 TP4 使用的前 4 个逻辑设备，调用当前 vLLM 平台的设备映射和 capability 路径。
3. 将 vLLM/NVML capability 与 PyTorch 对同一 CUDA 逻辑设备的 capability 对照。
4. 在相同实际 vLLM 解析函数上用 UUID 做负向控制，确认旧输入仍会被拒绝。
5. 不构造 `LLM`，不加载模型权重，不发送生成请求，不创建 claim；子进程退出后重新检查 GPU 进程与显存。

只有以上真实探针、CPU 测试、模型/评估身份和新鲜资源门禁全部通过，Task119 才能创建新的独立 claim。若映射不能被实测证明，状态必须保持 `PRECLAIM_BLOCKED`。

## 实际探针记录

等待部署后填写：探针退出码、vLLM 源码 SHA、驱动读到的 8 个 UUID/PCI 映射、capability 对照、UUID 负向控制、探针退出后的 GPU 资源检查及其证据文件 SHA。
