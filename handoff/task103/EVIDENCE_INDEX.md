# Task103｜证据索引

所有本轮现场读取均通过 SSH 对 `lh4090-node031` 进行只读查看；没有启动任何远程任务。哈希为 SHA256，除特别注明外均为直接对文件内容计算。

## 冻结清单与数据

| 证据 | 位置 / 版本 | SHA256 / 核查 |
|---|---|---|
| N20 common survivor manifest | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/n20_common_survivor_manifest.json` | `6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea` |
| N20 execution manifest | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/manifests/n20_execution_manifest.json` | `c5d9770377fd320c9771a415905ae19ed49820a8f8b6d3f07c1c1d37df5bf3c4` |
| Task86 split manifest | `/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_split_eval_manifest.json` | `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e` |
| Task86 M0/M2 evaluation manifest | `/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json` | `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` |
| Task86 training Parquet | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/data/train20_seed17.parquet` | `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff` |
| Task97 SFT dataset manifest | `/mnt/data/ywj/task97_expanded_sft_grpo_20261019/preflight_20261019T1500Z/selected_dataset/task97_sft_data_manifest.json` | `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8` |
| Task97 SFT examples | `/mnt/data/ywj/task97_expanded_sft_grpo_20261019/preflight_20261019T1500Z/selected_dataset/task97_sft_examples.jsonl` | `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6` |
| Task87 role plan | [GitHub commit `a451f2f2`](https://github.com/Back2p/RLSD-Terminal/blob/a451f2f2b6d61deb544e0c3824470ceb0c567c66/handoff/task87/TASK87_HELDOUT_PLAN.md) | dataset revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`; universe `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2a7281c34cc1dfc`; qualification source `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| Task87 live qualification records | `/mnt/data/ywj/formal_v23_clean_pool_qualification_20260921/evidence/per_task/*.json` | 86 records: 82 qualified / 3 failed / 1 dependency-blocked; all 82 qualified SIF paths missing at recorded location |
| Task98 runner-only review | [GitHub commit `54c682575b6aedf1a250a83b90a2055b9c35c96f`](https://github.com/Back2p/RLSD-Terminal/commit/54c682575b6aedf1a250a83b90a2055b9c35c96f) and [Task98-R evidence closeout `732fec0b`](https://github.com/Back2p/RLSD-Terminal/commit/732fec0b96b0757d1aa61f4d4553cd1c90cfc3e7) | supervisor handoff says control-plane/component tests passed; four production executors remained blocked; no training/evaluation authorization |

## Task86 evaluation evidence roots

Each `trajectories.jsonl` contained 40 task rows plus one event row. `summary.json` and trajectory SHA values are indexed by Task102's local handoff `outputs/2026-10-20_task101_task102_handoff/task102_capability/TASK102_EVIDENCE_INDEX.md`; full raw assistant outputs are intentionally not copied here.

| Model | Run root under `/mnt/data/ywj/task86_sft_grpo_20261018` | summary SHA256 | trajectories SHA256 | Journal / 40 | stdio / 40 | `reward.txt` / 40 |
|---|---|---|---|---:|---:|---:|
| M0 | `runs/task86_m0_m2_eval_v1/M0` | `67faed59ef3be2ed6889d8a2662563c0a90880aba9c92c1bca1e4fe45b4bb7be` | `662589fff453b02e571eb4fa26c827c97f1cd81f243d2de2f777649ad299d899` | 40 | 0 | 40 |
| M2 | `runs/task86_m0_m2_eval_v1/M2` | `277fb44a51b9c32b76517a0ec733c2d726780e17c9fe27a2d4fe1a7ba2b7e99b` | `77459dddd06e8f3836f2ee1fe9f5539064d77126821063c9152c656c71fbba0d` | 40 | 0 | 40 |
| M3 | `runs/task86_m3_eval_v2/M3` | `c170db980de06c13769abdc06f5b94717e3fb0971e64becec975732dd3151516` | `dda9fbdd7fe53c3a1be1a12f4e05cd658ee42071f39015ef93c49c81a5d878d7` | 40 | 0 | 40 |
| Qwen3-8B | `raw_qwen3_8b_dev40_v1/run` | `3a76aac61d16c8c7c483653b07bb1289bdd7dbcc3e4fb5b87fd2d1a778711cef` | `6538632cf0e21b1ff59f2b77ddefeead02c4d92f329e01f4981ce4e9a07a4d89` | 40 | 0 | 40 |
| DeepSeek Flash | `deepseek_flash_dev40_v2/run` | `04908541facba02de695b07c306cac476b11713db3cf3704ba295612b4aa87e2` | `d9bccd5bf3c8337cf04a19b95f1230c2eceaa53cdba9af837b6717fbc53f3f41` | 39 | 0 | 40 |
| DeepSeek V4 Pro | `deepseek_v4_pro_dev40_v1/run` | `fdcf26dd648bf7aa2ae012cdb759d382a671543cef46c120831d37e8940c68c0` | `6e7100a3a084c671d353f951d377d082bbd1eaa5f304c63c3d06f66f86b7c125` | 36 | 0 | 40 |

Task102 local evidence documents:

- `outputs/2026-10-20_task101_task102_handoff/task102_capability/TASK102_EVIDENCE_INDEX.md`
- `outputs/2026-10-20_task101_task102_handoff/task102_capability/TASK102_FAILURE_MECHANISM_ANALYSIS.md`
- `TASK102_TASK_SPEC_ACCEPTANCE.csv`, `TASK102_SLOT_MATRIX_40.csv`, and `TASK102_FAILURE_TAXONOMY_104.csv` are listed in that Task102 package.

## 静态源代码

| 文件 | SHA256 | 重点位置 |
|---|---|---|
| `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/skyrl_fc591/skyrl-train/skyrl_train/generators/skyrl_gym_generator.py` | `1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b` | generate and append observations: 111-132; observation token loss mask: 436-450 |
| `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/src/terminal_rlsd/termigen_skyrl_env.py` | `416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce` | parser reject and generic feedback: 164-225; journal action then step: 229-268 |
| `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/src/terminal_rlsd/termigen_env.py` | `c4aaeb1670a2c8da37ce3cfbef7e7dcaa83c4a7dd50d265453b87f1b57a75b41` | StepResult: 80-107; instance start: 300-357; stdout/stderr capture: 481-529; tool step: 586-622; verifier and scalar reward persistence: 624-695; provenance fields: 697-716 |
| `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/src/terminal_rlsd/provenance.py` | `a32178d60bf3584aa37370b9548102fba68b2268cba04e45d1e14a6c53017f9b` | text-level provenance implementation; historical evaluator artifact coverage remains separate |
| `/mnt/data/ywj/task86_sft_grpo_20261018/scripts/handoff/task86/build_sft_dataset.py` | `1f6c0f8a8997bd745955afc2ae9952561ba886ef8f2831bc49c652bcd1a89731` | SFT trajectory acceptance and action extraction |

Note: static source hashes establish which code files were inspected. They do not, by themselves, prove that every historical Task86 evaluator process loaded those exact file bytes; per-run evaluator/source receipt is the stronger binding and is only partially present.

## 资源现场

只读 `date -Is`, `df -B1 /mnt/data/ywj`, `free -b`, `du -sb`，服务器时间 `2026-10-20T12:01:02+00:00`。文件系统可用 730,168,250,368 B；`/mnt/data` 是共享盘。未执行 GPU/进程枚举，也未检查/改变其他用户容器。
