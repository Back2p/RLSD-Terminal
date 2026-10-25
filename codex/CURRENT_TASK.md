# CURRENT TASK — Task117-Rebuild-C v10 / Teacher Forward 显存调度修复（仅准备）

**状态：PREP_AUTHORIZED / GPU_TRAINING_NOT_AUTHORIZED。** Codex 的唯一当前执行任务为本文件。本任务不批准训练、rollout、Critic API/模型调用、DEV40 评估、GPU smoke 或任何 optimizer update。

## 事实与边界

- v9 原运行 `task117-rebuild-c-v9-seed17-five-updates` 已 `TRAINING_FAILED / ONE_SHOT_CONSUMED`，禁止 retry/resume/relabel。服务器只读证据目录：`/mnt/data/ywj/task117-rebuild-c-v9-seed17-five-updates/run/`。
- v9：16/16 Episode；Verifier 11/16 reward=1；Critic 16/16 JSON 有效，99 Turn Credit，fallback=0；Teacher no-grad forward 在 GPU0 申请 6.71 GiB、仅余 3.88 GiB 时 OOM，成功 Teacher forward=0，optimizer=0/5；无 checkpoint/HF export，DEV40 NOT_RUN。
- 源码基线：`codex/task117-rebuild-c-v9-teacher-time`，`scripts/turn_credit_pilot_train.py` 的 blob SHA `810d84f934143aa6020df07e2c0fce1f9e045be9`；生产路径为 `_task86_turnwise_training_step()` 和 `_task86_teacher_forward()`。另需检查 `src/terminal_rlsd/task86_turnwise.py` 的 packer，避免全局 padding 后再切片。
- 当前 C 组初始化权重是既有 M0 + Task115 adapter 重建的 `M2_POSTHOC_CANDIDATE`（`/dev/shm/rlsd_task117_rebuild`），不得称作 raw Qwen3-8B、一次本周新 SFT 或旧 Task117 权重的字节级相同副本。
- 目标：不改变算法、数据与 Token 完整性，解除 Teacher 前向高峰显存；为新的独立 v10 一次性训练**准备代码和唯一候选启动命令**，到 READY 为止并停止。后续 GPU 启动需 Supervisor 单独授权。

## 1. 生产 Worker 的必要改动

当前真实执行顺序为 Student 带梯度 forward（保存计算图/输出）→ Teacher no-grad forward → RLSD loss/backward。改为：

```
Teacher no-grad + BF16 autocast，按原始 TurnRecord 顺序逐块 forward
→ 将每块有效 sampled Action Token log-prob 回填至原始 [Turn, Action] 布局
→ Student 带梯度 + BF16 autocast forward
→ 原 RLSD reweighting / SkyRL PolicyLoss
→ backward → 原 optimizer_step
```

要求：
1. Teacher 和 Student 的权重均取 **同一次 optimizer update 之前** 的同一模型版本，Teacher 不更新参数，不构建 autograd 图；其 score 必须 stop-grad/detach。保持原有 model train/eval 语义，不额外改变 dropout 或任何随机性策略；若数值等价需要特别处理，写明原因并停止等待审查。
2. Teacher 使用 `torch.no_grad()`，并显式进入与 Student 一致的 `torch.autocast(device_type="cuda", dtype=torch.bfloat16)`；不引入新 CE/KL 项，不修改 Hindsight/RLSD/SkyRL loss 公式。
3. **每个 Teacher microbatch 从原始未 padding 的 TurnRecord 重新构造局部 padding**；不得把全量 `teacher_packed["sequences"]` 的全局 padded tensor 直接 slicing。优先考察 1–2 个 Turn/块，依据已知预算冻结选择，不在训练期间动态调参。
4. 完整保留 Teacher prompt（含 guideline）、原 Student sampled Action Token IDs、Action mask、Turn/Episode 身份、顺序、位置及完整原始 Observation；任何 Turn 都不允许静默截断、重新 tokenize parser 文本、丢动作或用 top-k 近似 log-prob。
5. microbatch 内模型返回的 Action scores 与原 Action target 一一对应；必须保留每行真实 Action 长度，将结果按原 Turn 顺序写回与 Student `loss_mask` 同形的矩阵；仅有效 Action token 进入 RLSD Loss。检查局部 `num_actions` 与全局 pad 宽度变化不造成 shift。
6. 分块 Teacher 与 FSDP 多 rank collective 兼容：必须核对真实 Worker 中各 rank 的 forward 调用数/调用次序，即使 rank 有不同 Turn 数也不发生 collective 次数不匹配或挂起。必要的占位调用必须被排除于真实 Action/loss/evidence，不得伪造样本或 credit。
7. 及时释放局部 Teacher 输入、输出、全词表 logits（若产生）等中间引用；保留最后聚合的 detached target log-probs 即可。不要依赖 `torch.cuda.empty_cache()` 充当根因修复。
8. 若 CPU 分析显示单个最长完整 Turn 即使独立运行仍可能超预算，报告其原始 token 长度与预计峰值；**不得**改短上限或悄悄跳过。任何真实运行期间单 Turn OOM 都 fail-closed。

## 2. 精准 CPU 验证（必须覆盖生产调用链）

只做与本次改动相关的定向测试；已通过的 Critic、Terminal/Verifier 和 rollout 不重测：
- toy model 上比较 Teacher 整批（局部未截断）与按 Turn chunk 输出，对**有效 Action log-probs** 做同参数/同 dtype 数值等价，给出误差范围；验证标签、位置、mask、行序、Episode binding；
- Teacher forward 时 `is_grad_enabled()==False`，输出无 grad graph；Student 实际 `loss.backward()` 可产生非零、有限且 Action-only 的梯度；Teacher score 真正进入生产 `compute_turnwise_actor_objective`，不是单独 mock helper；
- FSDP rank-call schedule：针对不等长/不等 Turn 数的 rank 做调用次数一致性检查，不能只证明单 rank helper；
- `--startup-check` 使用**真实 production launcher/config 路径**，依现有定义必须不初始化 Ray/CUDA、不加载模型。若实际检查会调用 GPU/模型，立即停止报告，不自行启动。

## 3. v10 科学设置冻结（只改执行时显存调度）

新的 run identity：`task117-rebuild-c-v10-seed17-five-updates`（**准备，不消费 claim**）。

原始 `M2_POSTHOC_CANDIDATE` 初始化 / Task86 TRAIN10 / seed17 / Hindsight+RLSD / **5 updates、最多 80 rollouts** / Student 0.40 / Critic 0.50 / Critic 1024-token 输出预算 / 原本 Student 与 Teacher 的完整 Token / 原 Hindsight fallback / 原 sample schedule / 原 Verifier/解析器 / 原损失及 optimizer 设置，全部不变；复用 v9 的启动器、数据接口及已通过的工程修复。

明确禁止：缩短 Student/Teacher Token cap、截断 Action、删除 History Observation、换模型、减训练数据、禁用 Teacher/RLSD、调整 beta/lambda/clip/loss/reduction、放宽 parser/credit 质量门、改变 seed/任务、替换已有 v9 claim 或修改 frozen 产物。

## 4. 仅增加小规模内存诊断

Teacher 开始/每块结束/Teacher 完成、Student 开始/完成，各 rank 记录 `memory_allocated / memory_reserved / max_memory_allocated / max_memory_reserved`、batch Turn 数、原始最大 Prompt/Action 长度、局部 padded 比例与分块数；保持少量日志，**不**做全量 GPU profiling、不启用额外训练实验。区分 PyTorch allocated 与 reserved，不把 v9 `6.71-3.88=2.83 GiB` 误称为完整显存优化目标（这是当时最小瞬时缺口）。

## 5. 交付与严格停止点

Codex 在自己的独立实现分支上提交：
1. 最小生产 Worker 改动及定向 CPU tests；source commit、关键改动文件 SHA、测试命令和原始结果。
2. 短的 `TASK117_V10_TEACHER_MEMORY_READY.md`：方案、等价结果、FSDP 同步风险及检查结果、各项冻结输入身份、模型权重来源、预估容量/单 Turn 极值和仍未验证事项。
3. 真实 `--startup-check` 日志证据；建议的 `V10_READY` 或 `BLOCKED` 决策（不能把 CPU PASS 说成 GPU update）。
4. 唯一候选 GPU 启动命令和新 claim/run root（**仅列出，不执行、不提交 claim**）。

在完成 GPU-free 验收后，提交 GitHub 分支、commit、交付路径并在关联 GitHub Issue 回帖；**STOP，等待 Supervisor review**。不得启动 v10 训练、teacher 模型前向实跑、额外 rollout、DEV40 或清理服务器文件。main 保持不变。

研究阶段定义：READY 仅意味着 CPU/配置准备就绪；真正成功必须看到 Teacher log-probs → RLSD loss → Action-only backward → 至少 1 次真实 optimizer update；之后才可能谈 5/5 和固定 DEV40 配对比较。