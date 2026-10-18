# Task86 M2 负向结果只读归因

**范围。** 只审阅既有 M0/M2 配对评估、训练数据和合并 provenance；未运行推理、训练或评估。冻结 40-slot manifest SHA256：`abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`。槽顺序均为 `311/0, 311/1, 313/0, 313/1`。动作哈希是按 journal 中 `(action_type, whitespace-normalized command)` 计算的 SHA256 前 10 位，仅用于识别重复序列，不代表动作正确性。

## 结论

| 指标 | M0 | M2 |
|---|---:|---:|
| 成功 | 20/40 (50.0%) | 9/40 (22.5%) |
| 两者成功 / 仅 M0 成功 / 仅 M2 成功 / 两者失败 | 9 / 11 / 0 / 20 | 同一配对集合 |

差值为 −27.5 个百分点。这是本轮任务池内留出的单次配对结果，不是外部泛化或显著性结论。此 10-task grid 从现在起属于已观察的 development/validation 数据，不能再称为未触碰测试集。SFT 完成 17/17 updates 只证明训练执行，不证明能力改善。

## 全部 10 个任务、40 个配对槽

记法 `成功标记/哈希前缀`；每列按上述四槽顺序。完整配对的逐槽结果如下，可直接定位 11 个丢失成功槽。

| task | M0 四槽 | M2 四槽 | 任务成功数 M0→M2 |
|---|---|---|---:|
| `08d6deda` | `0/c44b2a104e` ×4 | `0/77ba4c8a5e` ×4 | 0/4→0/4 |
| `1d4e5ca1` | `1/1c918044ab` ×4 | `1/4cce465a40` ×4 | 4/4→4/4 |
| `3e3b1919` | `1/23b1100892` ×4 | `0/abcaa35cff` ×4 | 4/4→0/4 |
| `4b4baeb2` | `1/a504a46b13, 1/f6d0b7781f, 1/5afc139a88, 1/2906c139fc` | `0/f425e620de, 1/5ab02bdc04, 0/0fea4ac2ad, 0/0fea4ac2ad` | 4/4→1/4 |
| `665388ba` | `1/d45a485eb5` ×4 | `1/efbd73f79c` ×4 | 4/4→4/4 |
| `6943a3e3` | `0/9a95f10894` ×4 | `0/2bb1bcb6af` ×4 | 0/4→0/4 |
| `952b8148` | `1/84922b10c7` ×4 | `0/6cff036da0` ×4 | 4/4→0/4 |
| `a01cdd99` | `0/7d3abe960c` ×2, `0/ad9f0d6f18` ×2 | `0/ac9bf3e6d2, 0/ac9bf3e6d2, 0/36fc33e5f7, 0/ac9bf3e6d2` | 0/4→0/4 |
| `a539b78a` | `0/816d1e9e8d` ×4 | `0/fcccdce62c` ×4 | 0/4→0/4 |
| `bee558b4` | `0/1970610edf` ×4 | `0/26790d0d37` ×4 | 0/4→0/4 |

丢失的 11 个 M0-only 槽：`952b8148` 的四槽；`3e3b1919` 的四槽；`4b4baeb2` 的 `311/0`、`313/0`、`313/1`。没有 M2-only 成功槽。按动作哈希计，M0 有 14 种、M2 有 13 种不同序列；多个 seed/slot 重复同一序列，所以 40 个槽不是 40 个独立行为样本。

## 可证实的失败类别与证据边界

- **VERIFIED：** 11 个退化槽的 M2 reward 均为 0，`parser_failure_count=0`、`runtime_failure=0`、`timeout=0`，终止标记为 `environment_done`。因此这些槽不是已记录的 parser、进程异常或 timeout 失败。
- **PARTIAL：** 现存 assistant/journal 可见某些任务上重复的相似命令/修改尝试。`952b8148` 的可见命令涉及 `yq`、安装尝试和后续 `sed`/写入；`3e3b1919` 涉及重复 `rsync`/`find`/`stat` 类操作；`4b4baeb2` 涉及 keygen/chmod/check，失败序列中有重复尝试。动作哈希只证明文本序列重复，不证明命令产生了何种系统状态。
- **UNKNOWN：** journal 没有每轮 observation、stdout/stderr、exit code 或完整 verifier receipt/失败断言。`environment_done` 不等价于“模型过早调用 done”；没有足够证据判定错误命令、状态理解错误、验证遗漏、horizon exhausted 或 environment/verifier 故障。不能把这些解释写成根因。
- M2 的 11 个退化槽 parser failure 为 0；因此 parser failure **不支持作为这 11 个槽的直接解释**。M2 总 parser failure 为 5，出现在本来失败的任务槽（`6943a3e3` 四条、`a01cdd99` 一条），不解释 M0→M2 的成功丢失。

## SFT目标、模板与推理停止条件

M2 数据由 24 条 verifier-positive 轨迹、9 个训练任务生成 135 个 action supervision 样本；1 epoch、17/17 updates，LoRA `r=8/alpha=16`，LR `5e-5`，training loss `0.0798139`。训练来源 manifest SHA256：`9e1c44d6820ef2279496c43b767577b2be5ad95b2e6359e2a5d0e9a12b75e3ab`；派生样本 SHA256：`11f52c2d62e69085d1c877e8e6313e45856e7fe99431b0cd0c7dc9149fae9563`。

**PARTIAL（未证实因果）：** 目标构造偏向完整 command/done action span，invalid turn 仅作上下文；统计为 117 command turns、18 done turns，`legacy_done_span_exact=17/18`。相对 Task83 原 body tokens，记录为 0 个完全相同、110 个不同、7 个跨 `<command>` 边界；这是目标再编码/边界差异信号，不足以证明标签错位或导致退化。训练目标在闭合标签后附加 Qwen `im_end`；评估解码则以 `</command>`、`</action>` 为停止串并包含停止串，使用冻结温度 0、top-p 1 和 `ModeAwareTokenizer(current_thinking)`。该目标—停止边界差异值得后续独立研究，但不能据此断言是本次退化根因。

**PARTIAL（反证模板漂移）：** M0/M2 的 tokenizer 文件哈希相同；冻结 preflight 显示 10 个评估任务的渲染输入 token IDs 全相同。现有证据不支持 M0/M2 因模板字节或 heldout prompt token 化不同而产生差异。M2/M0 模型树和配置仍不同，参数更新及 SFT 目标影响当然存在。

## 总结

负向变化是真实且明显的固定槽结果：退化集中在三个训练 task，M2 在 11 个原成功槽没有一条保住失败归因所需的环境细节；动作序列有重复尝试线索，但无法从已留存数据确认具体失败机制。现有资产不能在“数据覆盖窄/目标边界/学习强度/任务行为”等候选解释间作因果裁决。不要依据该 holdout 调参后继续把它当作独立测试。GRPO 是否恢复 M2 尚未验证；之前 TemplateFix one-shot 已消费但 0 rollout/0 update，不能算 GRPO 负结果或重用。
