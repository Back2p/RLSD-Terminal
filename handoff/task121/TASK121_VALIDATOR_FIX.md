# Task121 验证器修复说明

## 根因

Task118 的 `_historical_baselines()` 由冻结 manifest 构造 tuple key，再为了 JSON 持久化返回 `ordered_slot_keys: list[list]`。Task120 的轨迹读取逻辑构造 `list[tuple]`，随后直接比较两个列表。Python 中 `[('task', 311, 0)] != [['task', 311, 0]]`，所以即便值、数量、顺序一致，最终校验仍会拒绝全部完成的 40 槽数据。

Task120 的原始 runner、Claim、completion 状态和失败回执均未修改。Task121 新增独立的版本化校验模块 `runtime/task121_posthoc_validator.py`，不使旧 runner 获得重启资格。

## 修复

1. `normalize_key()` 接受长度为 3 的 list/tuple，校验 task id 为非空字符串，seed/slot 必须是精确 `int`（拒绝 `bool`），统一返回 `(task_id, seed, slot)` tuple。
2. `validate_key_contract()` 将 manifest entries 和冻结 `_historical_baselines()` 的有序 key 输出分别标准化，再严格核对 40 个 key、唯一性与顺序。
3. `validate_trajectory_jsonl()` 先核对文件 SHA256，再逐行解析；只过滤最多一个、且必须在轨迹前的 `file_created` 元数据，拒绝其他未知记录。真实轨迹要求有效 key、二值整数 reward、40 条唯一记录及与冻结顺序完全一致。
4. 校验结果返回真实轨迹数、元数据行数及成功数，避免再次把 JSONL 的 41 行错算为 41 条样本。

## 真实冻结输入驱动的 CPU 回归

`evidence/TASK121_FROZEN_BASELINE_HELPER_OUTPUT.json` 是服务器固定 Python 下运行冻结 Task118 `_historical_baselines()` 后保存的无模型输出投影：记录 Task118 runner SHA、DEV manifest SHA、helper 返回的 ordered-key SHA、40 个 list-key 的有序值，以及 M0/M2/M3 在同顺序下的 reward 位串。生成时设 `CUDA_VISIBLE_DEVICES=""`，该 helper 完成其身份核验；没有加载模型、发起生成或运行 Verifier。

CPU 测试由该真实 helper 输出及 Task120 封存 `trajectories.jsonl` 构造，不只使用手写 tuple。覆盖：list/tuple 等价、键顺序、缺失/重复槽位、异常奖励、元数据过滤、唯一前置元数据约束和文件 SHA 错误。

## 验证结果与局限

Task121 新增测试：12/12 PASS，纯 Python 标准库，无 torch/vLLM 导入，不访问 CUDA。另运行未修改的 Task118 CPU 回归 24/24、Task120 CPU 回归 27/27；三组共 63 项通过。实际 Task120 文件断言为 41 JSONL 行 = 1 metadata + 40 trajectory，奖励和 28。测试不会修改 Task120 文件。

这是未来评估身份校验的组件修复与离线回归，不是 Task120 的追认，不覆盖完整评估 runner 的其他门禁，也不授权新的评估、模型推理或训练。
