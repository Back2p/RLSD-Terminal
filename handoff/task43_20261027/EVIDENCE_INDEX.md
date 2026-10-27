# Task43证据索引

来源边界：2026-10-27通过SSH只读历史Task117 v12 TRAIN和其明确引用的Task86 schedule/源码。采集一轮读取2,936,224 bytes，另有前期小范围目录/字段/日志检查。未访问Task39目录、SIF/权重、隐藏答案或测试源码；未运行环境/Verifier/模型。

## 冻结及派生输入

- 任务指令基线commit：`28030a9e6627c36074dd6b41a09381b1a7303aa8`。
- `v12_provenance.jsonl`、`v12_turn_credit_diagnostics.jsonl`、`C3_UPDATE_GROUP_METRICS.csv`从Task40 `e0ad2a1`的`handoff/task40_20261027/evidence/task35/`逐字节提取。
- [REMOTE_METADATA.json](evidence/REMOTE_METADATA.json)保存过滤后的目录/逐reward/journal字段、日志摘录和生产源码文本；原始命令与assistant文本仅在远端解析长度和哈希，没有导出内容。
- 远端原始文件哈希与bytes、完整路径均见该JSON的`source_ledger`；SHA只证明当时读取身份。
- 下列逐reward及journal源索引不包含隐藏断言。SIF仅保存冻结计划路径/哈希，未重新读取大文件，不能证明实际运行时SIF同字节。

## 数据绑定

runtime_rows按update/task_id/sample；episodes.episode_id、reward_file、reward_sha256绑定逐奖励；journal_rows的task_id和episode_id与目录逐项比对。U1–U3再按task_id+rollout_slot与旧provenance核对。U4 Critic与环境ID缺独立映射，未强连。所有字段不足保留UNKNOWN。

## 源文件与SHA

| 源 | SHA256 |
|---|---|
| `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/n20_termigen_adapter.py` | `f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051` |
| `/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train/skyrl_train/utils/ppo_utils.py` | `81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df` |
| `/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train/skyrl_train/trainer.py` | `504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf` |
| `/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/code_bfd3740/src/terminal_rlsd/termigen_skyrl_env.py` | `416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce` |
| `/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/code_bfd3740/scripts/turn_credit_pilot_train.py` | `e99c7998669a728fcc1e548da5256e75f8435df536cc2a8d097a1cefb9157d01` |

`termigen_env.py`额外从执行commit `bfd37407f2a6e9772f55cb83cb52cbdb6796e357`提取，现场只读哈希一致：`88ab88f728084a34fab977a62cd6ca6c91a1de0e3c6856fb25910a3db290590a`。不代表逐进程导入身份认证。

## 日志行号

训练log SHA：`311d387faa2e571d16011a6d457b88f8d29264e38a3696f43d3339399311e29e`。使用LF物理行，不用splitlines的CR进度条行。U4均值行3501、同步2734、门禁3540–3541；详细带line摘录保存在metadata.log_excerpts。旧临时输出可能是splitlines计数，不能混引。

## 复现

```bash
python3 handoff/task43_20261027/scripts/analyze.py
python3 -m unittest discover -s handoff/task43_20261027/tests -v
```

collect_remote.py是只读远端采集器的保存版本，复算不需要也不应默认重连；analyze.py只读本地快照。6项CPU测试覆盖身份、重复/缺失/错绑拒绝、U4文件与重复任务，不能视为真实任务正确性测试。

## 最小缺失证据

逐请求实际采样/权重身份、U4 raw finish/parser与执行结果、reset/SIF运行绑定、Verifier rc/终态/receipt、同策略任务难度基准、独立局部贡献评价均缺。源代码声明可记录不等于历史记录已保存。
