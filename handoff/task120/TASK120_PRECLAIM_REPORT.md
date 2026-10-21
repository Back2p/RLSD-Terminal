# Task120 Claim 前门禁状态

基线：Task119 最终提交 `d5e2f0de3a7613fdcd3a095d387a6685bd203bdc`。

本地代码门禁：PCI 四字段数值比较及 CPU 负向/正向测试已实现，Task120 修订版 CPU 测试 27/27 通过，Task119/118 回归分别 14/14 与 24/24 通过。第一次服务器实际探针子进程通过，但父 runner 因 stdout 前缀解析缺陷错误封存为 `PRECLAIM_BLOCKED`；原始记录未修改。revision_02 与 revision_04 因动态显存遥测严格比较阻断，revision_03 因漏导入映射重建函数阻断；现场均保留。revision_05 对映射身份与动态资源门禁使用稳定分层校验，且已捕获探针证明有效期为 6 小时。

服务器门禁：尚未运行。仍须在全新的 Task120 服务器根目录重新验证 checkout/源代码身份、M2_POSTHOC_CANDIDATE 文件树、Task117 receipt、Task116 verdict、冻结 DEV40 manifest/harness、40 槽比较器、八张 GPU 的 UUID/index/PCI 映射、实时显存与 compute PID、内存、磁盘、写权限及无冲突进程。

真实 vLLM 探针：已运行一次。已保存子进程结果显示 vLLM 0.9.2 数字设备映射、八卡 capability、PyTorch 对照、TP4 子集、UUID 负控制及探针后资源释放通过。revision_02 至 revision_04 的失败记录保持原状。新版 runner 尚需在独立 `status/revision_05/` 完成模型无关 fresh preflight 与离线证据重整。

授权状态：当前尚未创建 Task120 评估 claim。新版 preflight、捕获探针证据重整、候选/评估器身份、实时独占资源和路径门禁全通过后，才可创建该唯一 claim。若任一条件失败，保留两版现场并以 `PRECLAIM_BLOCKED / NOT EVALUATED` 结束，不复用 Task119 claim。
