# Task119｜GPU 设备映射与 vLLM 探针

状态：`PRECLAIM_BLOCKED`。真实固定 Python/vLLM 0.9.2 探针已运行，但在 CUDA Driver API PCI 地址一致性比较处失败。没有创建 claim；不得把设备兼容门记为通过。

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

2026-10-21，服务器 `lh4090-node031`，固定 Python 3.12.14，vLLM 0.9.2。model-free preflight 通过，候选树 SHA 与 DEV40 manifest SHA 符合冻结值，40 槽计划完整，映射计划为 `0,1,2,3,4,5,6,7`。

真实 vLLM 子进程启动后，平台检测为 CUDA，UUID 格式负向控制按预期被拒绝；随后探针报错 `CUDA Driver API PCI identity disagrees with nvidia-smi/NVML` 并以退出码 1 结束。代码执行顺序表明，8 个 CUDA Driver API UUID 在此前已与冻结 UUID 顺序匹配；失败发生于 PCI 比较，因此 vLLM 数字设备映射循环、八卡 capability 对照及 TP4 capability 验证均未执行。

探针未持久化失败前读取到的原始 PCI 地址列表，因此目前不能证明是地址格式差异还是设备映射实质不一致。不得把可能的字符串格式差异写成已确认根因。探针子进程退出后，复核显示 8 卡 `nvidia-smi` 显存均为 0、利用率均为 0，compute-app 列表为空；Task119 claim、runs 目录及正式 probe receipt 均不存在。模型加载数和生成请求数均为 0。

证据位于 `evidence/`；结构化 preflight、映射计划与资源快照保留在受控服务器 Task119 目录。SHA256 见 `SHA256SUMS.txt` 和 `TASK119_PRECLAIM_REPORT.md`。
