# Task151｜两环境 preliminary 配对协议

协议文件：[`TASK151_PRELIMINARY_2TASK_PROTOCOL_V1.json`](config/TASK151_PRELIMINARY_2TASK_PROTOCOL_V1.json)  
文件 SHA256：`d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611`  
状态：冻结用于未来单独审查；当前执行、Claim、模型加载和 GPU 均未授权。

## 固定设计

- 任务按 Task122 原顺序子集固定为 index135 `task_000000_77c55706`，然后 index136 `task_000000_edfab650`。两者分别绑定 Task140、Task142 已接受的资格结果、summary、源树、Verifier、镜像身份和运行时身份。资格 reward 仅作环境身份依据，绝不作为模型分数。
- 每任务保留 Task122 的 seed/slot 顺序：`(311,0)`、`(311,1)`、`(313,0)`、`(313,1)`。
- 三个模型条件及顺序：M0、M3、M2_POSTHOC_CANDIDATE。任务×seed×slot×模型共 24 个唯一槽；每模型 8 槽。
- 执行顺序固定 task-major、slot-major；每个槽的模型顺序以全局槽序号对三模型做循环轮转，避免把固定模型顺序绑定到所有任务槽。
- 每槽最多 8 个 generation request，总上限 192。禁止 retry/resume；停止条件、采样、超时、parser/runtime/environment/Verifier 状态、缺槽和不计分规则均绑定 JSON 协议。
- 使用 Task122 冻结生成参数（含 H8/TP4/BF16、temperature 0、top-k -1、top-p 1、max tokens/turn 4096、stop sequences 等）；不在本任务重新解释或优化参数。

## 证据类别和统计

- `SYNTHETIC_FIXTURE`：仅 CPU 合成数据，可验证 schema/汇总，不是模型结果。
- `EXPLORATORY_UNAUTHENTICATED`：必须引用 SHA 校验的证据文件，但不证明 producer 身份；任何缺失仍不计为 0。
- `OBSERVED_AUTHENTICATED`：Task151 V1 暂不接受。生产 provenance 未就绪，不能靠调用方传入自称可信的 Python 回调解锁。

所有阶段状态、Verifier reward 和运行失败分别记录。仅完整且经正确来源验证的 Verifier 终态进入成功/失败计数。每模型报告每任务 4 槽成功率和任务等权均值；配对比较按同任务/seed/slot 给四格计数，非计分槽单列。仅两个任务簇，不给置信区间或显著性判断，结论只能是 preliminary 描述。

此 24 槽 schema、builder 和结果不能送入 Task146 的完整 288 槽正式汇总器，也不改写 Task122 的 24 任务/96-key 原协议。当前尚未构建真实执行 runner；协议文档与合成合同不构成模型加载、Docker 交互、Verifier 执行或 GPU 执行的授权。
