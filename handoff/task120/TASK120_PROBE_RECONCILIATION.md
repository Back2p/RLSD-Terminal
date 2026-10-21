# Task120 首次设备探针输出解析问题与证据重整

## 事实状态

Task120 第一次服务器 preflight 通过，随后只运行了一次真实设备探针子进程。子进程退出码为 0，vLLM 0.9.2 输出了 `PASS_NO_MODEL_LOAD_NO_GENERATION`。八张 GPU 均完成 CUDA Driver 与 NVML 的 UUID/PCI 身份对照；CUDA Driver PCI 字符串使用四位 domain，NVML 使用八位 domain，但双方数值元组一致。实际 vLLM numeric mapping、八卡 capability、PyTorch capability 对照、TP4 四卡子集和 UUID parser 负控均通过。模型加载、生成请求及 claim 均为 0。

第一次父 runner 将状态误判为 `PRECLAIM_BLOCKED`，原因是 stdout 第 1 行为 vLLM 的平台自动检测 INFO 文本，随后才是有效 JSON；父 runner 对整个 stdout 直接调用 `json.loads()`。父 receipt 的 `probe_process_exit_code` 为 0，并保存了 stdout/stderr SHA、原始 probe JSON 解析错误、探针后八卡显存为 0、无 compute PID 的资源快照。原始 stdout、stderr、父 receipt、首版 preflight 和失败标记全部保存在服务器 `status/`。

## 修复边界

没有再次运行真实探针，没有覆盖或改写第一次的日志、receipt、preflight 或失败记录。新版 runner：

1. 初版 `status/` 与 `status/revision_02/` 至 `status/revision_04/` 均只读保留；后续核验使用全新的 `status/revision_05/` 和独立 claim 路径。
2. 仅离线解析第一次已捕获的 stdout，在日志前缀后提取带正确 schema 的 JSON 对象。
3. 交叉核对首版 preflight、父 receipt、原始 stdout/stderr 摘要、Task120 首版 Git blob、probe/map 源码身份及 mapping plan。
4. 重验八卡逐项 raw UUID/PCI、四字段数值 tuple、vLLM numeric ordinal、capability 与 TP4 结果；核验 child exit code 和 no-model/no-generation/no-claim。
5. 重验探针后快照，并在离线重整时读取一次当前资源快照；不调用 CUDA Driver API、不导入 vLLM、不加载模型。
6. revision_02 的离线重整曾因错误地对整个映射对象作逐字节等值比较而阻断。探针期间 NVML `memory_used_mib` 从 preflight 的 0 变为 3 MiB，其他 UUID、索引、PCI、GPU 型号与显存总量均未变化。这是动态遥测值变化，不是设备身份变化。该失败记录保留在 revision_02；新版只在映射身份比较中排除显存占用和利用率，仍严格比较 UUID、索引、PCI 四字段、PCI 顺序、可见设备列表及硬件型号/总显存。实时资源占用仍由独立资源门禁检查。
7. revision_03 离线重整因 wrapper 漏导入 `build_verified_index_map` 而阻断。revision_04 补入该纯函数后，重建 NVML 映射仍因逐对象相等把探针期间 3 MiB 的动态显存读数当作身份差异而阻断；两次失败均保留且无 Claim。revision_05 对重建结果也使用稳定身份投影，并保留 6 小时探针证据有效期；启动前仍实时重查 GPU UUID/PCI 映射、空闲显存、compute PID、内存、磁盘和候选/evaluator 身份。通过后将结果写入 revision_05 的独立证据文件，并保留对初版原始文件的路径和 SHA 引用。

如果离线重整、TTL、任一原始证据摘要、当前资源、候选身份或评估器门禁失败，仍然停止在 preclaim，不创建 Claim。不能把本次父 runner 解析失败隐去；最终报告会同时列明“子探针通过”和“初版编排解析缺陷”。

## 探针后门禁

当前尚无 DEV40 Claim，候选模型也未加载。新版 CPU 测试及服务器固定 Python 回归通过后，必须在 revision_05 做一次新的 model-free preflight，再离线重整捕获证据。完成后还需在启动前立即重新检查八卡独占、内存、磁盘、模型/Verifier/DEV40 身份和所有新输出路径。仅这些条件全部通过时，才进入 Task120 已授权的唯一 DEV40 评估。

本修订版本地 CPU 测试为 27/27 PASS；Task119 和 Task118 回归分别为 14/14、24/24 PASS。最终 Task120 测试日志为 `evidence/TASK120_CPU_TESTS_REVISION_08.log`，Task119/118 回归日志为各自的 `REVISION_04.log`。revision_05/07 记录了部署哈希未同步导致的测试失败，revision_06/08 记录修正后通过；这些测试没有访问 GPU、真实 vLLM 或 Task120 服务器原始 stdout。
