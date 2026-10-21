# Task120 Claim 前门禁状态

基线：Task119 最终提交 `d5e2f0de3a7613fdcd3a095d387a6685bd203bdc`。

本地代码门禁：PCI 四字段数值比较及 CPU 负向/正向测试已实现，Task120 CPU 测试 24/24 通过。

服务器门禁：尚未运行。仍须在全新的 Task120 服务器根目录重新验证 checkout/源代码身份、M2_POSTHOC_CANDIDATE 文件树、Task117 receipt、Task116 verdict、冻结 DEV40 manifest/harness、40 槽比较器、八张 GPU 的 UUID/index/PCI 映射、实时显存与 compute PID、内存、磁盘、写权限及无冲突进程。

真实 vLLM 探针：尚未运行。真实 vLLM 0.9.2 设备解析、八张卡 capability、PyTorch 对照、TP4 子集、UUID 负控制以及探针后资源释放均未验证。

授权状态：条件授权尚未满足；当前不得创建 Task120 评估 claim。若探针或其他门禁失败，保留证据并以 `PRECLAIM_BLOCKED / NOT EVALUATED` 结束，不复用 Task119 claim。
