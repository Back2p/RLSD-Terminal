# Task90 固定 DEV 评估结案

日期：2026-10-19（Asia/Shanghai）  
判定：**已完成；未达到改进目标；保留 M3 为最佳已验证模型。**

## 结果

Task90 冻结 M3 权重，只替换为 Task90 解析器，在 Task86 的同一 40-slot DEV 上完成一次评估。该 DEV 已被观察过；本结果是推理执行系统的开发集比较，不是盲测或泛化结论。

| 条件 | 成功 | 成功率 | generation requests | parser-failure events | mean / max turns |
|---|---:|---:|---:|---:|---:|
| Task86 M3，strict parser | 24/40 | 60.0% | 154 | 10 | 3.850 / 6 |
| Task90 M3，parser recovery | 24/40 | 60.0% | 155 | 11 | 3.875 / 6 |
| Task90 − M3 | 0 slots | 0 pp | +1 | +1 | +0.025 / 0 |

逐槽配对完全一致：24 个两者都成功、16 个两者都失败、没有 Task90 新增成功槽，也没有 M3 成功而 Task90 失败槽。两次运行的 40 个 `(task_id, seed, slot)` 顺序、source-tree/SIF/student-prompt 哈希均与冻结 manifest 一一匹配。两次成功结果按任务也完全相同：`08d6deda`、`1d4e5ca1`、`665388ba`、`3e3b1919`、`4b4baeb2`、`6943a3e3` 各 4/4；`952b8148`、`a01cdd99`、`a539b78a`、`bee558b4` 各 0/4。

Task86 有 6 个含 parser-failure 的 trajectory slots、共 10 个失败事件，分布于 2 个任务；Task90 有 7 个此类 slots、共 11 个事件，也分布于同 2 个任务。Task90 持久化的 parser-recovery 事件数为 **0**（恢复日志不存在；若恢复发生，回调会在动作执行前 fsync）。因此本次没有观察到解析恢复带来的成功槽；parser failure 事件反而多 1 个。parser-failure event 不是独立失败任务数。

## 执行与预算核验

- 模型：冻结 M3，模型树 SHA256 `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`；未使用 Task89/B-v3 权重。
- Manifest：冻结 Task86 40-slot 清单 SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`；两次记录均按 40 项顺序匹配，40 个 `(task, seed, slot)` 唯一。
- Parser：实际 evaluator 的 `N20TermiGenSkyRLEnv.step()` 解析模块绑定 PASS；Task90 helper `2664826d88831051f84f8f07ffef5cc49f382de623b728c9f8b34dee56430e86`，严格 parser `416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce`。
- 运行窗口：claim 于 `2026-10-19 09:18:10`（上海）消费；summary 于 `10:12:00` 完成。
- 完成 40/40 trajectories、155/320 generation-request ceiling、最大 6/8 turns；runtime failures=0，timeouts=0，optimizer updates=0，critic=0，teacher=0，blind=0，Terminal-Bench=0。
- 结束后 8×4090 均为 0 MiB、无 compute PID；`/mnt/data/ywj` 可用空间约 813.3 GB。运行期间未触碰或修改其他用户容器。
- **唯一 claim 已消费，禁止重试、resume 或重新评估。**

## 结论

Task90 未达到预设的 `≥25/40` 目标，结果为 M3 原有的 24/40（60.0%），没有新增成功槽。M3 仍是当前最佳已验证模型。此次不能宣称 GRPO/RLSD 改进，也不能据此判断动作解析机制在未观察任务上的泛化效果。

本轮只支持一个窄结论：在这批已反复观察的 40 个 DEV slots 上，冻结 M3 加入该确定性 parser recovery 没有改变任何最终 verifier outcome；它未触发可恢复事件，且 parser-failure event 数为 11（基线 10）。不应继续在此 DEV 上尝试规则或做第二次评估。

## 复核身份与产物

GitHub 分支：`codex/task90-parser-gate-20261019`。Phase B adapter SHA256：`c72d6b995c6f51158ff40151b99b5390f7965bfbd9c35ac73eb746b14e8b7b85`；冻结 Task86 M3 adapter：`3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a`；N20 evaluator core：`bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`。

服务器结果包留存于 `/mnt/data/ywj/task90_parser_20261019/runs/task90_m3_parser_fixeddev/`；完整模型输出和轨迹原文不上传 GitHub。关键身份：

| 服务器文件 | SHA256 |
|---|---|
| one-shot claim | `54f0e8733a49df2f6cade566d3a8c41b596191ba8faca1646e83d572049122a4` |
| preflight JSON | `ae37d3b948c3b9ea23eb65c032a2ce76913288390d7330888a18a612d67d487f` |
| before-claim resource snapshot | `b2011415561de7172f3f8cc3642fc1ada2ca9038be58d9dcdf25919212b6e88e` |
| `RUN_STARTED.json` | `c2053c24279949310b27ae534f98c6f2108f55e076e6f6be464d92a150fbfb18` |
| `summary.json` | `e4bbf6cbd73298ba3bf485d1bbf3e1132a806e32cc6c82fbf62e301ae298b8b7` |
| `events.jsonl` | `4113728e9ea0dcd94efe84171f9dbed4555240baf0f4de06ade183783900e362` |
| `trajectories.jsonl` | `a8291dc6527fb025f1e500b85866548c912ed0ecd5ed603724fc0fd6f50f072e` |
| `assistant_outputs.jsonl`（保留服务器，不上传） | `fbdc92dcfa000cf3022f62596a747d7bf66d4e283ff1480aecff80a2cf1ff773` |

M3 原评估 summary SHA256：`c170db980de06c13769abdc06f5b94717e3fb0971e64becec975732dd3151516`。报告及服务器工件哈希清单随本文件一并提交；不包含原始 DEV 输出。
