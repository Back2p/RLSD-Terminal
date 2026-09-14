# Endless Terminals × SkyRL × RLSD 代码审计

> 审计范围：只追踪现有代码和张量边界；本轮没有实现 Terminal-RLSD、没有修改上游仓库、没有启动 GPU RL 训练。
>
> 重要边界：Endless 当前训练代码依赖旧版 `skyrl_train` API，而本次检出的 SkyRL `main` 已经完成包重组。因此下文同时标注“当前 SkyRL main 的数据/损失实现”和“与 Endless 旧 API 对齐的历史兼容候选”。

## 1. Repository Versions

| Repository | branch | audited commit | date | 备注 |
|---|---|---|---|---|
| RLSD-Terminal | `main` | `233e59b28398e1e52721a6bbc06d67c16c46988e` | 2026-09-14 | 本项目当前远端基线，包含任务书和迁移设计 |
| Endless Terminals | `main` | `99f4c74b75faacf21e53d3dc01df170902e924cb` | 2026-03-31 | `add sample tasks` |
| SkyRL | `main` | `8f9a3e68acbbd006b78bfdb8b7686300db293818` | 2026-09-14 | 当前主线，已重组为 `skyrl/...` |
| RLSD | `main` | `aca313b978de4fb3a509ddf1831bf61fe597a2eb` | 2026-05-19 | 当前含 simple GRPO+RLSD 路径 |
| SkyRL 兼容候选 | `main` 历史提交 | `fc591709e31e215c0147db748cb03208bb1c9e8b` | 2025-07-15 | 保留旧 `skyrl-train/skyrl_train`、Hydra `DictConfig` 和 `ppo_loss_type`；仅作为下一阶段 pin/test 候选 |

审计时没有修改三个上游 checkout。可复核入口：

- [Endless @ 99f4c74](https://github.com/kanishkg/endless-terminals/tree/99f4c74b75faacf21e53d3dc01df170902e924cb)
- [SkyRL @ 8f9a3e6](https://github.com/NovaSky-AI/SkyRL/tree/8f9a3e68acbbd006b78bfdb8b7686300db293818)
- [RLSD @ aca313b](https://github.com/iie-ycx/RLSD/tree/aca313b978de4fb3a509ddf1831bf61fe597a2eb)

## 2. End-to-End Call Chain

### 2.1 Endless 没有 pin SkyRL

`endless-terminals/scripts/install_sky.sh:1-7` 直接执行：

```bash
git clone https://github.com/novasky-ai/SkyRL.git
cd SkyRL/skyrl-train
uv sync --active --extra vllm
```

它没有 commit、tag 或版本范围约束；Endless 自身的 `pyproject.toml:9-27` 也没有 SkyRL 依赖。这个安装脚本在 SkyRL 主线发生 API/目录迁移后会随时间漂移。

### 2.2 当前 SkyRL main 与 Endless 入口不兼容

Endless `train/main_endless.py:1-23` 导入：

```python
from skyrl_train.utils import initialize_ray
from skyrl_train.entrypoints.main_base import BasePPOExp, config_dir
```

Endless `train/main_endless.py:8-16` 还把 `DictConfig` 传给 `BasePPOExp`，并以旧 Hydra `config_path/config_name` 方式启动。对应的当前 SkyRL `skyrl/train/entrypoints/main_base.py:16-44` 改为从 `skyrl.*` 导入，并要求 `BasePPOExp(cfg: SkyRLTrainConfig)`。

SkyRL 当前 `skyrl-train/README.md:8-10` 明确说明代码已经重组到 `SkyRL/skyrl/{backends,train,utils}`；当前 checkout 的 `skyrl-train` 只剩 README，没有 Endless 所需的 `skyrl_train` 包。因此“当前 main 可直接运行 Endless”不能成立。

### 2.3 历史兼容候选

SkyRL `fc591709` 的证据：

- `skyrl-train/skyrl_train/entrypoints/main_base.py:35-36` 暴露旧 `config_dir`；
- `:74-85` 使用 `BasePPOExp(cfg: DictConfig)`；
- `:161-175` 从 `skyrl_train.generators.skyrl_gym_generator` 构造 `SkyRLGymGenerator(..., model_name=...)`；
- `skyrl-train/skyrl_train/config/ppo_base_config.yaml:89-92` 使用 `ppo_loss_type`，与 Endless `train/confs/base.yaml:28-29` 的字段形态一致；
- `skyrl-train/skyrl_gym/` 和旧 generator 都存在，且旧 generator 已支持 `use_conversation_multi_turn`。

因此下一阶段应该显式固定一个经过 smoke test 的旧 commit，而不是继续使用无 pin 的安装脚本。本报告不修改安装脚本，也没有声称 `fc591709` 已在当前机器完成安装/端到端运行。

### 2.4 实际调用链

下面是从 Endless task 到当前 SkyRL actor loss 的实际调用链；路径按仓库和 commit 解释。Endless 侧的代码接口对应旧 SkyRL 兼容候选，当前 SkyRL 侧用于确认 multi-turn、mask、advantage 和 loss 的真实语义。

| 阶段 | 文件 / 函数 | 输入 | 输出与关键字段 |
|---|---|---|---|
| 任务筛选 | Endless `train/prepare_endless.py:60-67` | `tasks/task_*` | 只保留存在 `solutions/o3_summary.json` 且 `pass_at_k["16"]>0` 的 task；读取 `task.json.description` |
| dataset row | `prepare_endless.py:123-150` `process_fn` | description、task dir | `prompt`（system+user）、`env_class="endless"`、`reward_spec`、`extra_info.task_dir/max_time` |
| parquet | `prepare_endless.py:154-162` | HF Dataset | `train.parquet`、`validation.parquet` |
| dataset collate | SkyRL `skyrl/train/dataset/dataset.py:86-100` | parquet row | `(prompt, env_class, env_extras, uid)`；其它 row 字段进入 `env_extras` |
| group expansion | `skyrl/train/generators/utils.py:511-564` `prepare_generator_input` | batch rows、`n_samples_per_prompt` | 每个 prompt 重复 N 次；`uids` 重复同一 row uid；创建 `TrajectoryID(instance_id, repetition_id)` |
| env construction | `skyrl/train/generators/skyrl_gym_generator.py:323-344` | prompt、env class、env extras | `skyrl_gym.make("endless", ..., extras)`；先执行 `env.init` |
| LLM action | `skyrl_gym_generator.py:384-417` | current `input_ids` | inference engine 返回 `output`、`output_ids`、stop reason、可选 rollout logprobs |
| environment step | `skyrl_gym_generator.py:445-475` | assistant output string | 调 `env.step(output)`，获得 `observations`、step reward、done；形成 `TurnOutput` |
| Endless step | Endless `train/sky_endless.py:60-143` | action string | 解析 command/done、执行 shell、构造 user observation；done 时跑 final tests，成功则 reward=1 |
| history/mask | `skyrl_gym_generator.py:1054-1128` | output ids + obs ids | 追加 `output_ids + obs_ids` 到 token history；action mask=1，obs mask=0 |
| trajectory finalize | `skyrl_gym_generator.py:518-603` | cumulative state | 去掉最终 observation；得到 `prompt_ids`、`response_ids`、`loss_mask`、per-token rewards |
| generator batch | `skyrl_gym_generator.py:811-986` | 多条 `TrajectoryOutput` | `prompt_token_ids`、`response_ids`、`rewards`、`loss_masks`、trajectory ids/metrics |
| reward postprocess | SkyRL `skyrl/train/trainer.py:1017-1126` | response-level 或 token-level rewards | response-level reward 放到最后 token；Endless 非 step-wise 已经是 token-level list 时保持原样 |
| tensor batch | `trainer.py:862-986` + `preprocess.py:150-283` | list fields | `sequences [B,S]`、`attention_mask [B,S]`、`response_mask/rewards/loss_mask [B,L]` |
| advantage | `trainer.py:1128-1199` → `ppo_utils.compute_advantages_and_returns` | reward tensor、response mask、uids | GRPO 或 GAE estimator 输出 `advantages [B,L]`、`returns [B,L]` |
| loss normalization | `trainer.py:1471-1512` | advantages、loss mask | 按配置的 batch/sequence/token reduction 缩放 advantages |
| actor forward/loss | `model_wrapper.py:241-398` → `worker.py:901-1055` → `ppo_utils.py:555-587` | full sequence、num actions、old logprobs、advantages、loss mask | current action logprobs、ratio、clipped policy loss；`reduce_loss` 乘 `loss_mask` |
| optimizer | `worker.py:1115-1150` | scalar policy loss + KL/entropy | backward；随后 dispatch/optimizer step |

```mermaid
flowchart TD
    A[Endless task\ntrain/prepare_endless.py::process_fn]
    B[Dataset row / parquet\ntrain.parquet]
    C[SkyRL rollout\nskyrl_gym_generator.py::generate]
    D[LLM action\nagent loop::generate]
    E[Environment\nSkyRLContainerEnv::step]
    F[Observation\nTurnOutput / obs_ids]
    G[Multi-turn history\ninput_ids + loss_mask]
    H[Verifier\nInteractiveContainerEnvironment::run_final_tests]
    I[Reward\nper-token rewards [B,L]]
    J[GRPO advantage\ncompute_grpo_outcome_advantage]
    K[RLSD candidate insertion\nA -> A_hat]
    L[Actor loss\nppo_policy_loss]

    A --> B --> C --> D --> E --> F --> G
    G --> D
    E --> H --> I --> J --> K --> L
```

图中 `K` 仅表示下一阶段的候选插入点；本轮没有实现该节点。

## 3. One Sample Walkthrough

当前 checkout 没有真实 Endless task artifact，因此以下是严格按代码构造的结构示意，不冒充已观测样本。真实 artifact 可得性见第 11 节。

假设一个 task row 经过 `n_samples_per_prompt=16` 展开，其中一条 rollout 的消息过程为：

```text
prompt:
  [SYSTEM] terminal-agent protocol
  [USER] task description

turn 1:
  [ASSISTANT] <command>pwd</command>
  [USER]    Command executed successfully ...

turn 2:
  [ASSISTANT] <command>repair-config</command>
  [USER]    Command failed/succeeded ...

turn 3:
  [ASSISTANT] <action>done</action>
  [USER]    Done                 # 终止 observation，最终 response 中会被移除
```

对非 `step_wise_trajectories` 路径，最终结构可记为：

```text
input_ids / sequences:
  [SYSTEM][USER TASK][A1][O1][A2][O2][A3]

response_ids:
  [A1][O1][A2][O2][A3]

loss_mask:
  [ 1...1, 0...0, 1...1, 0...0, 1...1 ]

token_level_reward:
  [ 0...0, 0...0, 0...0, 0...0, 0...0, 1 ]
```

这里 `A1/A2/A3` 是模型生成 token，`O1/O2` 是环境返回并由 chat template 编码的 token。Endless `SkyRLContainerEnv.step` 的中间 reward 是 0；第三轮 done 后 final tests 成功时 `self.reward += 1`，所以 reward 1 被放到最终 action 的 response boundary。最终 `Done` observation 在 `agent_loop` finalize 时被排除，但前面已经产生的 observations 留在 response context 中。

若该 task 的 16 条 rollout 成绩为 `R_i∈{0,1}`，则 uid 数组类似：

```text
uids = ["task-7"] * 16
scores = [R_1, ..., R_16]
```

`response_ids` 长度不同会右对齐到 `L=max_i len(response_i)`。所以最终不是每条样本一个不同长度的 Python loss，而是：`rewards [16,L]`、`response_mask [16,L]`、`loss_mask [16,L]`、`advantages [16,L]`。

## 4. Multi-Turn Trajectory Representation

### 4.1 history 的双表示

SkyRL 同时保留：

1. 消息历史 `chat_history: List[ConversationMessage]`，由 `_update_chat_history`（`skyrl_gym_generator.py:683-711`）追加 assistant response 和 environment observation；
2. token history `AgentLoopState.input_ids`，用于 token-in/token-out 的后续 generation 和最终训练 batch。

在 `use_conversation_multi_turn=True` 时，environment observation 作为 user message 追加；`get_obs_ids_from_obs`（`:646-681`）用 chat template 把 observation 编码，并在非终止轮追加下一轮 generation prompt。

### 4.2 追加顺序

`_update_agent_loop_state_with_multiturn_chat_template`（`:1096-1121`）明确执行：

```text
turn_ids = output_ids + obs_ids
input_ids += turn_ids
loss_mask += [1 for output] + [0 for observation]
rollout_logprobs += output_logprobs + [0.0 for observation]
```

因此 flatten 后是单一 causal sequence：

```text
[SYSTEM][USER TASK][ASSISTANT ACTION 1][ENV OBS 1]
[ASSISTANT ACTION 2][ENV OBS 2] ... [ASSISTANT ACTION K]
```

`response_end_idx` 设置在 action 结束处，而不是 observation 结束处（`:1117`）。finalize 时 `response_ids` 截到这个 index（`:546-564`），这就是为什么最后一轮的终止 observation 不进入最终 response，但此前 observation 仍然存在。

### 4.3 batch flatten 与 padding

`convert_prompts_responses_to_batch_tensors`（`skyrl/train/dataset/preprocess.py:150-228`）把每行 prompt+response 左 pad 成 `sequences [B,max_total]`；response 相关张量右对齐成 `[B,max_response]`。`response_mask` 标示 trailing response ids 是否真实存在，`loss_mask`、reward、rollout logprobs 与其同形状右对齐。

## 5. Token / Loss Mask

### 5.1 代码事实

`TurnOutput.get_turn_loss_mask`（`skyrl/train/generators/skyrl_gym_generator.py:104-130`）不是只看变量名：实现直接返回 output token 为 1、observation token 为 0；同时 observation 的 rollout logprob 以 0.0 占位。

`_update_agent_loop_state_with_singleturn_chat_template`（`:1181-1194`）再次明确：`new_resp_tokens` 对应 1，`obs_ids_to_add` 对应 0。multi-turn chat-template 路径同样由 `get_turn_loss_mask` 追加。

`convert_prompts_responses_to_batch_tensors`（`preprocess.py:199-228`）只负责把 `response_mask`、`loss_mask` 右对齐，不会把 observation 的 0 改成 1。

### 5.2 Q1 结论表

| Token type | Used as context? | Enters effective actor policy loss? | 代码证据 |
|---|---:|---:|---|
| System | Yes | No | full `sequences`/`attention_mask` 进入 model；不在 response loss segment |
| User task | Yes | No | `prompt_ids` 是 context；actor loss 只接 action-logprob segment |
| Agent action | Yes | Yes | `output_ids` 对应 `loss_mask=1`；`model_wrapper.forward` 计算其 logprob |
| Environment observation | Yes | No | `obs_ids` 进入 `input_ids`，但 `get_turn_loss_mask` 写 0；policy loss 的 `reduce_loss` 乘 `loss_mask` |

更精确的说法是：observation token 会随 full sequence 被模型 forward，也会落在 response-aligned `action_log_probs` 张量的相应位置；但它们的 `loss_mask=0`，所以不对 actor policy gradient、entropy 或 KL loss 产生有效贡献。不能把“被 forward”误写成“进入 actor loss”。

### 5.3 当前 SkyRL 的最终消费点

`HFModelWrapper.forward`（`skyrl/backends/skyrl_train/workers/model_wrapper.py:241-341`）对完整 `sequences` forward，然后 `:388-398` 按 `num_actions` 取右侧 logprobs；这里没有 token-type loss mask。

真正的 loss mask 消费在 `PolicyWorkerBase._forward_backward_micro`（`worker.py:1000-1055`）：它同时取出 `advantages`、`loss_mask`、`response_mask`，调用 policy loss 时显式传 `loss_mask`。`ppo_policy_loss`（`ppo_utils.py:555-587`）先算 elementwise clipped loss，`reduce_loss`（`:1145-1149`）执行 `(loss * loss_mask).sum()`。

## 6. Reward and Advantage Pipeline

### 6.1 Endless episode reward

`SkyRLContainerEnv.step`（Endless `train/sky_endless.py:83-143`）的实际语义：

- command action 调 `InteractiveContainerEnvironment.exec`，返回 command output observation；
- `<action>done</action>` 或 max turns/timeout 触发 done；
- 非 timeout 的 done 会调用 `run_final_tests()`；
- final tests 成功时 `self.reward += 1`；
- 每次 `BaseTextEnvStepOutput` 返回 `reward=self.reward`，所以中间通常为 0，成功终止后为 1，失败为 0。

`InteractiveContainerEnvironment.action_history`（Endless `generator/env.py:47-49`）只被初始化；在审计到的 `exec`（`:353-414`）中没有追加 action。因此它不是可直接复用的 trajectory store。

### 6.2 reward 存储与 token 对齐

在 SkyRL `agent_loop`（`:445-496`），每轮 reward 先进入 `TurnOutput.reward`；`:516` 追加到 `per_step_rewards`。非 step-wise finalize 由 `_build_per_token_rewards`（`:608-644`）创建与 `response_ids` 等长的 list，把每轮 reward 放在该 action 的 response boundary。Endless 的最终 1 因而对齐最终 action token，而非最终 environment observation。

随后 `SkyRLGymGenerator.generate`（`:903-910`）把每条 trajectory 的 response/reward/mask 汇总到 `GeneratorOutput`。trainer `postprocess_generator_output`（`skyrl/train/trainer.py:1081-1126`）区分 response-level 与 token-level；Endless 非 custom template 已返回 `List[List[float]]` token-level reward，因此不会再次把 reward 误放到 observation。

### 6.3 tensor shapes 与 grouping

`convert_to_training_input`（`trainer.py:862-947`）得到：

```text
sequences       [B, S]   # prompt + flattened response，含 observation context
attention_mask  [B, S]
response_mask   [B, L]   # response segment 的真实位置，含 action + 已保留的 obs
rewards         [B, L]
loss_mask       [B, L]   # 只有 agent action token 为 1
```

`uids` 作为 `training_input.metadata["uids"]` 保存；`:949-963` 还按 uid 计算 prompt/mini-batch boundaries。`prepare_generator_input` 使同一原始 prompt 的 N 个 rollout 具有同一 uid，所以 GRPO grouping 的 group key 是 uid，而不是随机 repetition id。

### 6.4 GRPO 分支：`R -> A_i -> [B,L]`

若 `advantage_estimator=grpo`，当前 `compute_grpo_outcome_advantage`（`skyrl/backends/skyrl_train/utils/ppo_utils.py:1343-1393`）执行：

1. `scores = token_level_rewards.sum(dim=-1)`：`[B,L] -> [B]`；
2. 按 `index=uids` 聚合同 prompt 样本；
3. 每组算 mean/std，按 `grpo_norm_by_std` 做 `(score-mean)/(std+epsilon)`；
4. `scores.unsqueeze(-1) * response_mask`：`[B] -> [B,L]`，把一个 sequence/group advantage 广播到 response segment 的所有有效位置。

所以在 GRPO 分支，概念上确实等价于“一个 trajectory/group advantage 广播到全部 valid response positions”；但广播 mask 是 `response_mask`，不是 action-only `loss_mask`。observation 位置可能在 `advantages` 中有值，之后由 actor loss 的 `loss_mask=0` 清除其有效梯度。

### 6.5 关键配置偏差：Endless 默认文件实际是 GAE

Endless `train/confs/base.yaml:17-18` 明确写的是：

```yaml
trainer:
  algorithm:
    advantage_estimator: "gae"
```

因此按该文件字面运行并不是 GRPO group normalization，而是当前 SkyRL 的 `compute_gae_advantage_return`（`ppo_utils.py:1312-1340`），需要 `values [B,L]`，在 token 维度上反向计算 GAE，再做 masked whitening。README/注释写了 PPO/GRPO，但配置实际选择了 GAE。这个差异必须在下一阶段明确决定；本轮不擅自改配置。

在 GAE 配置下，准确链路是：

```text
Endless final reward -> per-token reward [B,L]
-> critic values [B,L]
-> GAE advantages [B,L]
-> loss_mask-aware normalization
-> actor loss
```

在明确切换到 GRPO 后，才是上一节的 `R -> group normalized A_i -> broadcast [B,L]` 链路。两者都不应在报告或实验名称中混称。

### 6.6 step-wise 分支的边界

当前 SkyRL 对 `step_wise_trajectories=True` 的 `compute_advantages_and_returns`（`trainer.py:1147-1185`）只取每条 trajectory 的 last step，使用 all-ones mask 算 outcome advantage，再按 `traj_ids` 广播到各 step；代码注释明确说忽略 per-step rewards。Endless `base.yaml:145` 只设置 `use_conversation_multi_turn: true`，没有打开 step-wise，因此本 PoC 应按非 step-wise flatten 路径审计。

## 7. Actor Loss Location

### 7.1 调用顺序

当前 trainer 的主循环（`skyrl/train/trainer.py:419-451`）顺序是：

```text
GeneratorOutput
  -> convert_to_training_input
  -> fwd_logprobs_values_reward
  -> optional KL reward penalty
  -> compute_advantages_and_returns
  -> train_critic_and_policy
```

policy training 在 `train_critic_and_policy` 内调用 `_execute_training_step`；`_normalize_advantages`（`:1471-1512`）在 policy staging 前使用 `loss_mask` 做 reduction normalization。

### 7.2 PPO/GRPO objective 的真实输入

`HFModelWrapper.forward` 返回：

```text
action_log_probs = log_probs[:, -num_actions-1:-1]
```

其形状是 `[B,L]`（不同 batch 实现中 `L` 是 response/action segment 的对齐长度）。`PolicyWorkerBase._forward_backward_micro`（`worker.py:1000-1055`）拿到：

```text
action_log_probs       current policy log p_theta(y_t | full causal context)
old_action_log_probs   rollout/old policy log p_old(y_t | same context)
advantages             [B,L]
loss_mask              [B,L]
response_mask          [B,L]
```

`ppo_policy_loss`（`ppo_utils.py:555-587`）计算：

```text
ratio = exp(log_probs - old_log_probs)                    [B,L]
surr1 = ratio * advantages                                [B,L]
surr2 = clip(ratio, 1-eps_low, 1+eps_high) * advantages   [B,L]
loss  = -min(surr1, surr2)                                [B,L]
scalar = reduce_loss(loss, loss_mask)
```

KL 与 entropy 分支也用 `loss_mask`（`worker.py:1115-1139`）。因此最干净的语义边界是：普通 advantage 已经产生之后、现有 policy loss 消费之前，把 `[B,L]` 的 action positions 变成 RLSD 的 `A_hat`；现有 ratio、clip、reduction、optimizer 全部保持不变。

## 8. RLSD Official Implementation

本节只追踪 RLSD 与本任务对应的 simple GRPO+RLSD 链路，不概述整个 RLSD 仓库。

### 8.1 group advantage 到 token advantage

RLSD 的基础 GRPO estimator 在 `verl/trainer/core_algos.py:230-264`（该实现同样先把 token-level reward 求和为 `[B]`，按 `index` 分组，然后通过 `scores.unsqueeze(-1) * response_mask` 得到 `[B,L]`）。其标准 actor loss 在 `core_algos.py:409-496`，计算 ratio、clipping，再按 response mask reduction。

### 8.2 teacher/student logprob 与重加权

配置入口是 `verl/trainer/opsd_config.py:158-207`：`enable_grpo_opsd_simple`、`rlsd_lambda`、`rlsd_reweight_clip_range` 等字段。

实际转换函数是 `verl/workers/actor/dp_opsd_actor.py:209-269` `DataParallelOPSDActor._build_stgca_advantages`：

```python
sign_adv = torch.sign(advantages)                         # [B,L]
delta = (teacher_log_probs.detach()
         - student_log_probs.detach()) * response_mask     # [B,L]
weights = torch.exp(sign_adv * delta) * response_mask      # [B,L]
clipped = torch.clamp(weights, 1-clip, 1+clip)             # [B,L]
reweight = ((1-lam) + lam*clipped) * response_mask         # [B,L]
stgca_advantages = advantages * reweight.detach()          # [B,L]
```

然后 simple path 在 `dp_opsd_actor.py:506-541`：

1. `_forward_micro_batch` 对 sampled response 得到 student per-token logprob；
2. `with torch.no_grad(): _forward_micro_batch_with_module(...)` 对同一 response 得到 teacher per-token logprob；
3. 调 `_build_stgca_advantages` 得到 `advantages_for_pg`；
4. 调原有 `compute_policy_loss(..., advantages=advantages_for_pg, response_mask=...)`。

`verl/workers/fsdp_workers.py:596-604` 依据 `data.meta_info["loss_type"]` 选择普通、OPSD 或 simple `grpo_opsd` actor update。这个结构证明 RLSD 的核心迁移不是替换 rollout/verifier，而是把 `[B,L]` advantage 在 policy loss 之前做一次 token-wise transformation。

### 8.3 对 Terminal 的必要语义适配

官方 simple 代码面向 single-turn，`response_mask` 基本等同于可训练 response mask，所以用 `response_mask` 完成重加权。在 Endless multi-turn 中，`response_mask` 包含 observation positions，而 `loss_mask` 才区分 action/observation。因此 Terminal-RLSD 不能原样把官方 `response_mask` 作为 credit mask：

```text
valid response layout: response_mask [B,L]
RLSD credit/action layout: loss_mask [B,L]
actor loss layout: loss_mask [B,L]
```

未来的 `delta/weights/A_hat` 应只在 `loss_mask=1` 的 action tokens 上生效；`response_mask` 仍可用于 sequence validity/长度统计。这样遵守既定设计“observation 进 context、不进 policy loss”。

### 8.4 回答 RLSD 两个问题

1. RLSD 重加权发生在 advantage 已得到之后、actor policy loss 计算之前；不是重新设计 verifier reward，也不是重新生成 teacher trajectory。
2. 对 Endless + SkyRL，最小且更干净的路线是只移植 `_build_stgca_advantages` 的数学变换和 teacher forward 所需字段，不移植整个 RLSD `verl` trainer。SkyRL 已经有 multi-turn rollout、mask、GRPO/GAE、policy ratio 和 reduction；替换整套 trainer 会扩大变量和兼容风险。

## 9. Recommended Terminal-RLSD Insertion Point

### 9.1 Option A：advantage post-processing（推荐）

```text
SkyRL ordinary advantage [B,L]
        ↓
teacher/student score same student action tokens
        ↓
delta -> exp(sign(A)*delta) -> clip -> lambda mix
        ↓
A_hat [B,L]，observation positions保持0/不生效
        ↓
existing SkyRL actor policy loss
```

优点：

- 不改 reward/verifier 和 rollout；
- plain baseline 可以通过 feature flag 完全走原分支；
- 复用已有 `advantages`、`loss_mask`、`action_log_probs`、ratio/clip/reduction；
- 便于逐项打印 `delta/weight/A_hat` 并和 baseline 对照；
- 多轮只需要保持 `[B,L]` 的 action mask 对齐。

代价是 teacher forward 会增加一次对同一 response 的 forward；如果 teacher context 更长，还要处理显存和序列长度。

### 9.2 Option B：在 actor loss 内动态计算

把 teacher forward、oracle context 拼接和 `A_hat` 计算直接写进 policy-loss function。这样数学上可行，但会让 loss 函数同时承担：数据读取、teacher context、模型 forward、mask 对齐、数值保护和 ratio loss。它会使 baseline 开关、单元测试、显存排查和 teacher/student 对齐更复杂，也不利于复用 SkyRL 的 loss registry。

### 9.3 推荐边界

推荐 Option A 的语义边界；工程上可以把 teacher forward 放在当前 actor worker 的 policy micro-batch 之前，再把 `advantages_for_pg` 传给现有 `ppo_policy_loss`。也就是说“post-processing”不要求把大 teacher tensor存入 Ray object store；只要求在 `loss_mask` 已可用、标准 policy loss 还未消费 advantage 的位置完成转换。

## 10. Teacher Forward Design

### 10.1 要比较的条件

对每个 student action token `y_{i,k,j}`，student 和 teacher 必须评分同一 token：

```text
student context:  h_{i,k,j}
teacher context:  h_{i,k,j} + c_oracle
target token:     same sampled student y_{i,k,j}
```

teacher 不应重新采样一条 replacement trajectory；否则 action token、环境状态和奖励都不再与 student rollout 对齐。

### 10.2 方案比较

| 方案 | 优点 | 风险/成本 |
|---|---|---|
| 同一 policy module，带 privileged context 做第二次 forward | 不增加第二份大模型参数；直接复用当前 actor worker、tokenizer、FSDP；最接近现有 RLSD simple path | 每个 micro-batch 多一次 forward；需要构造 teacher prompt 并保证 action target 对齐 |
| 独立 frozen teacher worker/module | teacher 分布稳定、可做真正冻结或周期同步 | 额外参数/显存、FSDP placement、权重同步和 Ray 调度；4×4090/8×4090 上更紧张 |

对 4×4090 或 8×4090 PoC，推荐先用同一 policy module 的 no-grad 第二次 forward，teacher context 只加入 `c_oracle`，并只提取与 action response 对齐的 token logprob，不物化不必要的 full `[B,L,V]` logit。后续若需要冻结 teacher，再评估独立副本或周期同步。

## 11. Oracle Solution Interface

### 11.1 生成器实际写出的信息

Endless `generate_solutions.py:95-142` 为每个 task 调 `run_n_solutions`，最后写 `solutions/<model>_summary.json`。`generator/sample_solutions.py:222-267` 中每个结果包含：

```json
{
  "success": true,
  "messages": [
    {"role": "assistant", "content": "<command>...</command>"},
    {"role": "user", "content": "Command executed successfully ..."}
  ],
  "output": "final pytest output",
  "reward": 1
}
```

summary 还包含 `num_runs`、`num_success`、`pass_at_k`、`results`。因此在 artifact 存在时：

- full assistant actions：在 `results[i].messages` 中；
- environment observations：同一 `messages` 中的 user observation；
- final reward：`reward`；
- success/failure：`success`；
- successful trajectory reconstruction：可按 messages 顺序恢复 action/observation 交替序列。

但 `save_dir` 在 `sample_solutions.py:84-87` 目前只负责建目录，逐条结果实际嵌在 summary JSON；不要假设存在独立的 per-run trajectory 文件。

### 11.2 本轮 artifact 检查结果

Endless upstream checkout 没有 `tasks/` 生成任务或 `solutions/*` artifact；在当前工作区搜索到的 `task.json` 只有与 Endless 无关的 SETA mock website 文件。因此本轮**没有实际查看三组 Endless solution artifact**，也没有生成摘要或下载 gated 数据。报告只根据生成代码说明 schema，并明确标记真实 artifact 字段尚未实证。

### 11.3 v0 的干净数据路径

下一阶段应采用：

```text
results[i].success == true and reward == 1
        ↓
用 messages + final-test evidence 选择 verified successful trajectory
        ↓
生成/人工审核 abstract solution guideline
        ↓
保存 c_oracle（推荐 sidecar 或 extra_info 引用）
        ↓
teacher prompt = student task/history + c_oracle
```

v0 不直接把 raw successful command trace 当 teacher prompt，避免 teacher 只是在复读未来 command token。自动 guideline summarizer 不在本轮实现。

## 12. Risks / Compatibility Problems

1. **SkyRL drift**：Endless `install_sky.sh` 无 pin；当前 SkyRL main 已删除旧 `skyrl_train` package。必须固定并 smoke test 历史兼容 commit。
2. **配置字段漂移**：Endless 使用 `ppo_loss_type`，较新的旧包/当前主线使用 `policy_loss_type`；不能靠未记录的 YAML patch 静默修复。
3. **GAE/GRPO 混淆**：Endless `base.yaml` 实际是 `gae`，不是 GRPO。若研究问题要求 group-normalized GRPO，下一阶段必须显式选择配置并重新记录实验协议。
4. **两个 mask 不是一个概念**：`response_mask` 包含 flatten response 中的 observation；`loss_mask` 才是 actor action mask。RLSD 的 action-only reweight 必须使用后者。
5. **最终 observation 的边界**：SkyRL 为了终止与长度检查会暂时追加最终 observation，finalize 后才移除；若未来保存 trajectory，必须区分 rollout context 和 training response。
6. **reward placement**：Endless 最终 reward 被放在 final action boundary，而不是 final observation；任何 teacher/action 对齐代码都不能按 response 最后一个 token 盲目猜 token type。
7. **homogeneous groups**：二值 reward 下全成功或全失败 group 的 GRPO std 信号弱/为零；任务子集需要先做 base success-rate 检查。
8. **oracle leakage**：raw successful trajectory 可能让 teacher 的高概率只反映 command-token 泄漏，不等于语义 credit assignment；v0 应优先 abstract guideline。
9. **teacher compute**：同一 module 第二次 forward 增加算力；独立 teacher 则增加参数/placement 成本。要记录 micro-batch、序列长度和 peak memory。
10. **历史兼容候选未完成验证**：`fc591709` 只由静态接口和配置字段审计筛选，本轮没有在本机启动 Ray/vLLM，也没有 GPU training 结论。

## 13. Minimal Implementation Plan（下一阶段；本轮不修改）

下面只列实现阶段允许触碰的最小边界；本节不是本轮的 patch。

文件数量口径：若先固定并验证一个与 Endless 旧入口兼容的 SkyRL 版本，核心 Terminal-RLSD 接入预计最少修改 4 个文件：Endless 数据接口 1 个、SkyRL teacher-context/trajectory metadata 传递 1 个、trainer advantage staging 1 个、actor worker teacher forward 1 个。RLSD advantage helper 可放在现有 SkyRL utility 文件中，不另起文件；若还要在当前 SkyRL main 上恢复/适配 Endless 旧 launcher，则另加 1 个兼容入口文件，因此保守上界为 5 个。本轮没有修改其中任何一个。

### 13.1 Endless 数据/teacher context

- `train/prepare_endless.py::make_map_fn/process_fn`：在已有 `extra_info` 中增加经过审核的 `oracle_guideline` 引用或 sidecar id；保留 `task_dir`、`max_time` 和原 reward interface，不把 guideline 拼进 student prompt。
- `train/main_endless.py` 或对应 launcher：只做已验证 SkyRL commit/config 的显式 pin/入口适配；不要在启动脚本里隐式改变 reward 或 rollout 算法。
- 仍使用 `train/sky_endless.py::SkyRLContainerEnv.step` 的 final-test reward；不引入 dense reward，不改 verifier。

### 13.2 SkyRL batch/teacher fields

- `skyrl/train/generators/utils.py::prepare_generator_input` 或其 `env_extras` 通道：确认 `oracle_guideline` 随 row 到达训练 worker；不需要把环境 observation 复制成新的监督标签。
- `skyrl/train/trainer.py::convert_to_training_input`：优先复用现有 `sequences`、`response_mask`、`loss_mask`、`advantages`；只有 teacher prompt 无法从已有 metadata 构造时，才增加最小的 non-tensor `oracle_guideline`/teacher-context field。
- 必须保留并验证以下形状：`response_ids/rewards/loss_masks -> [B,L]`，`advantages -> [B,L]`，`loss_mask[action]=1`、`loss_mask[observation]=0`。

### 13.3 RLSD transformation

- 新增一个 SkyRL-side 小函数，语义对应 RLSD `DataParallelOPSDActor._build_stgca_advantages`：输入 `teacher_log_probs [B,L]`、`student_log_probs [B,L]`、`advantages [B,L]`、`loss_mask [B,L]`、`lambda/clip`；输出 `A_hat [B,L]` 和诊断 metrics。
- `delta = sg(teacher_lp - student_lp)`、`w=exp(sign(A)*delta)`、clip、λ mix 均保持迁移设计；在 `loss_mask=0` 的 observation position 不产生 RLSD credit。
- 不改 `skyrl/backends/skyrl_train/utils/ppo_utils.py::ppo_policy_loss` 的 ratio/clip/reduction；它继续消费 `advantages=A_hat` 和原 `loss_mask`。

### 13.4 Teacher forward placement

- 首选修改 `skyrl/backends/skyrl_train/workers/worker.py::PolicyWorkerBase._forward_backward_micro` 附近的 policy micro-batch 路径，或建立等价的 worker helper：用当前 full sequence 对 student forward，再用带 `c_oracle` 的 teacher input 做 no-grad second forward。
- 如果已有 `skyrl/backends/skyrl_train/workers/model_wrapper.py::HFModelWrapper.forward` 能直接返回同一 `[B,L]` action logprob，则不改 wrapper；只有 teacher context 的输入布局无法表达时才扩展 wrapper。
- teacher/student target 必须是同一 sampled student action token；不能调用 generator 重新生成 teacher trajectory。

### 13.5 Feature flag 与回归检查

- 增加一个默认关闭的 Terminal-RLSD flag；关闭时 baseline 的 `advantages`、`loss_mask`、actor loss 应与原路径一致。
- CPU/mock 检查至少覆盖：`[A1][O1][A2]` 的 mask、final observation removal、不同长度右对齐、16-sample uid grouping、all-success/all-failure group、`A_hat` 只在 action positions 改变。
- 在启动 GPU 前记录：SkyRL pinned commit、Endless commit、配置中的 GAE/GRPO estimator、group size、task subset、reward definition、teacher context 版本和 batch tensor shapes。
