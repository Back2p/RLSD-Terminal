# 周会统计证据索引

## 统一评估身份

- 冻结 DEV manifest：`/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json`，SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`。
- M0、M2、M3、Task88、Task89、Task96、Task90 原始轨迹均为 40 个唯一 `(task_id, eval_seed, eval_slot)` 键；本次只读比较确认七组的键序列完全相同，均为 10 个 task × 4 slots。
- [配对槽位 CSV](WEEKLY_PAIRED_SLOTS.csv)仅含任务 ID、seed、slot、success 标记和 parser-event 数；未复制 prompt、assistant 输出或环境数据。

## 结果与原始来源

| 条目 | 权威 GitHub closeout / commit | 服务器只读原始路径与轨迹 SHA256 | 关键统计 |
|---|---|---|---|
| M0 / M2 | [Task86 paired M0/M2 closeout](https://github.com/Back2p/RLSD-Terminal/issues/1#issuecomment-6243590665)；[Supervisor 接受记录](https://github.com/Back2p/RLSD-Terminal/issues/1#issuecomment-6244357193) | `/mnt/data/ywj/task86_sft_grpo_20261018/runs/task86_m0_m2_eval_v1/M0/trajectories.jsonl` — `662589fff453b02e571eb4fa26c827c97f1cd81f243d2de2f777649ad299d899`<br>`.../M2/trajectories.jsonl` — `77459dddd06e8f3836f2ee1fe9f5539064d77126821063c9152c656c71fbba0d` | M0 20/40, 211 requests, 19 parser events；M2 9/40, 170 requests, 5 parser events；配对 both9 / M0-only11 / M2-only0 / neither20。 |
| M3 | [Task86 M3 closeout](https://github.com/Back2p/RLSD-Terminal/issues/1#issuecomment-6245929126)；[Supervisor 接受记录](https://github.com/Back2p/RLSD-Terminal/issues/1#issuecomment-6245955889) | `/mnt/data/ywj/task86_sft_grpo_20261018/runs/task86_m3_eval_v2/M3/trajectories.jsonl` — `dda9fbdd7fe53c3a1be1a12f4e05cd658ee42071f39015ef93c49c81a5d878d7` | 24/40；154 requests；10 parser events（6 个含事件 slot）；GRPO 5U/80 rollout。与 M0 配对 both16 / M3-only8 / M0-only4 / neither12；与 M2 为 both9 / M3-only15 / M2-only0 / neither16。 |
| Task88 B-v3 | [Closeout report](https://github.com/Back2p/RLSD-Terminal/blob/edf8d5f82314efed5b5c58cc35b7c43cbcfa30ae/handoff/task88/TASK88_B_V3_DEV_COMPARE.md)；[Supervisor 最终接受](https://github.com/Back2p/RLSD-Terminal/issues/3#issuecomment-6252792957) | `/mnt/data/ywj/task88_grpo_20261018/runs/task88_b_v3_u20_dev_eval_v1/B_V3_U20/trajectories.jsonl` — `3ca23edfae879697e79a67f1cfca77aceded6c09454bb6608dbafedd9c447541` | 15/40；20U/320 rollout；258 requests；29 parser events；与 M3 配对 both15 / B-v3-only0 / M3-only9 / neither16。 |
| Task89 | [Closeout report](https://github.com/Back2p/RLSD-Terminal/blob/cb5f2227c041b0b3c7dc34eaa2d4bc1935c1de87/handoff/task89/TASK89_FINAL_CLOSEOUT.md)；[Supervisor 最终接受](https://github.com/Back2p/RLSD-Terminal/issues/4#issuecomment-6257133404) | `/mnt/data/ywj/task89_m3_lr3e7_20261019/runs/task89_lr3e7_dev40_v2/trajectories.jsonl` — `8318352ea946ae984d68aeda1495283492cf5a293205683a206862ec3f92babe` | 17/40；5U/80 rollout；训练 generation requests 403；DEV 232 requests、20 parser events；配对 both12 / Task89-only5 / M3-only12 / neither11。 |
| Task96 Hindsight | [Closeout report](https://github.com/Back2p/RLSD-Terminal/blob/3ce5b7168839c930fed343933be69d15f30b4136/handoff/task96/TASK96_H_FIXED40_DEV_CLOSEOUT.md)；[Supervisor 最终接受](https://github.com/Back2p/RLSD-Terminal/issues/12#issuecomment-6269839324) | `/mnt/data/ywj/task96_hindsight_20261019_v1/eval40_hindsight_v1/run/trajectories.jsonl` — `cb5721adda1fc816b6e15d9295be3c1a4f952e6e78e250d5fb798317a1ef3988` | 8/40；5U/80 rollout；160 requests；6 parser events；与 M3 配对 both8 / H-only0 / M3-only16 / neither16。有效 Hindsight run，不混入 Task95 配置错误运行。 |
| Task90 parser recovery（附注） | [Task90 closeout](https://github.com/Back2p/RLSD-Terminal/blob/5d82efd4facdb741decd6a0abcdd66da8d638985/handoff/task90/phase_b/TASK90_FIXED_DEV_COMPARE.md)；[Supervisor 接受](https://github.com/Back2p/RLSD-Terminal/issues/5#issuecomment-6259208171) | `/mnt/data/ywj/task90_parser_20261019/runs/task90_m3_parser_fixeddev/trajectories.jsonl` — `a8291dc6527fb025f1e500b85866548c912ed0ecd5ed603724fc0fd6f50f072e` | 24/40，与 M3 的 40 槽结果逐项相同；155 requests；11 parser events / 7 slots；恢复 callback 0。不是训练方法臂。 |
| Task98 扩展 SFT→GRPO | [Task98 最终 closeout](https://github.com/Back2p/RLSD-Terminal/blob/b875e8469cc9336f7345d41df68f3ebb7873dce2/handoff/task98prod/TASK98_PROD_FINAL_CLOSEOUT.md)；[Issue #17 最终记录](https://github.com/Back2p/RLSD-Terminal/issues/17#issuecomment-6279573128) | `/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts/`（Attempt-01/02/03；封存 receipt 与日志留在各自目录） | 三个 train claim 消耗；Attempt-02 SFT 34/34 + merge 完成，GRPO 0；Attempt-03 SFT 34/34、merge staging 前失败；无 DEV trajectories，NOT EVALUATED。 |

## 数据核对方法与边界

1. 在 `lh4090-node031` 上通过 SSH 只读读取冻结 manifest 与上述 JSONL；manifest 有 40 个唯一键、10 个任务各 4 槽。
2. 只提取 `(task_id, eval_seed, eval_slot)`、`reward`、`parser_failure_count`、`target_model_generation_requests`、runtime/timeout 计数。没有读取或导出 prompts、assistant 输出、stdout/stderr 或环境内容。
3. 对七组轨迹分别检查 40 条、40 个唯一键，并与冻结 manifest 的完整键序列逐项比较；七组全部严格一致。配对表按 reward>0 判 success，依据完整三元键对齐后统计四格转移。
4. Parser 数字是轨迹内事件数之和；一条轨迹可能有多个事件，也可能发生 parser failure 后最终仍成功，不能当作独立 failed slots 或因果解释。
5. 数据是单 seed、同一已反复观察的 in-pool DEV；每个任务 4 槽相关。没有 blind / Terminal-Bench / 多 seed，未做显著性检验。

## Task97 数据与 Task98 训练来源

- [Task87 数据供给审计 commit `a451f2f2`](https://github.com/Back2p/RLSD-Terminal/blob/a451f2f2b6d61deb544e0c3824470ceb0c567c66/handoff/task87/TASK87_DATA_SUPPLY_AUDIT.md)：48 条唯一认证成功轨迹、265 个 Action 样本；Task98 最终 closeout 记录 TRAIN10、26,654 Action tokens。
- [Task98 最终 closeout](https://github.com/Back2p/RLSD-Terminal/blob/b875e8469cc9336f7345d41df68f3ebb7873dce2/handoff/task98prod/TASK98_PROD_FINAL_CLOSEOUT.md)：Attempt-03 failure receipt SHA256 `f70b66b65e7ac4268eaeffb5e636ad92ca4f5efd72f40690df5e051694b95a4d`；SFT receipt SHA256 `311ca846daec7b78793c29f3d471c464c77cb1d2122807f0af53be5f93f07fc8`；Attempt-03 source commit `f321126d4dc9081e823126e59ddbe0231adbff03`。

## 解释边界

- Task96 是已完成且方法配置有效的 Hindsight-only 实验；Task95 的 `INVALID_METHOD_CONFIG` 不进入结果表。
- Task98 SFT loss 是训练目标量，不是任务成功率；没有 endpoint 就必须标“未评估”，不能记为 0/40。
- 成功槽配对是这 40 个已观察槽位的描述；不能据 task ID 选择模型、调参或推断外部泛化。
