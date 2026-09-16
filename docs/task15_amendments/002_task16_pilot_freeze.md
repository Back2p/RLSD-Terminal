# Task 16 pilot freeze amendment 002 - recovered training pool

Status: FROZEN BEFORE ANY OPTIMIZER UPDATE

This append-only amendment records the successful Task-17 recovery. It does not modify the initial Task-15 preregistration, the six blind identities, or estimator semantics. No optimizer update and no blind evaluation trajectory existed when this amendment was prepared.

## Recovery result

- Fixed extension: 24 definitions under salt task16-training-extension-v1; all 24 were processed.
- Built candidates: 17/24.
- Verifier-valid extension candidates: 4/17.
- Existing candidates were confirmed with exactly four additional rollouts each.
- Confirmed mixed rule: 2/8 through 6/8.
- Confirmed mixed total: 4.
- beb73e6a remains excluded.
- Blind tasks remain exactly the six reserved identities; no reward rollout touched them.

Selected in frozen SHA256 order:

1. task_000000_8f0f80f8 (3/8)
2. task_000000_c29fe900 (3/8)
3. task_000000_23614fef (5/8)
4. task_000000_4f4cab71 (5/8)

The complete extension ledger is docs/evidence/task16/task16_extension_provenance.json; raw server evidence paths and hashes are recorded in task16_training_pool_manifest.json.

## Frozen training/evaluation protocol

- Arms: baseline GRPO, hindsight-turn, hierarchical hindsight-turn plus RLSD token refinement.
- Training seeds: [17, 41].
- Five optimizer updates per run; 4 tasks/update; 4 rollouts/task/update; 80 trajectories/run; 480 total.
- Paired condition runs reuse the exact schedule for each seed.
- Evaluation tasks: the six reserved blind IDs only; evaluation seeds [211, 223, 227, 229]; student-only; 6 tasks x 4 seeds x 6 semantic checkpoints = 144 trajectories.
- Primary endpoint: final semantic update_5_final task-averaged success rate.
- Fixed comparisons: Hindsight-GRPO, Hierarchical-Hindsight, Hierarchical-GRPO.

## Teacher guideline freeze

task16_teacher_guidelines.json is teacher-only and was derived only from retained task.json truth/description plus reference identity digests. No student reward, rollout, or successful student trace was used to revise it. Baseline/hindsight/evaluation paths receive no guideline.

## Config/analyzer freeze

Resolved configuration files are materialized under the server YWJ freeze directory for all 3 arms x 2 seeds. Their hashes are listed in the manifest. The committed analyzer is scripts/analyze_task15_hierarchical_pilot.py, SHA256 709fb5181237a4c58f83482b6e4b1849f1b754c91efac09bdd0971c54b0dda8e; its empty-evaluation preflight returned PASS with seeds [17, 41] and fixed comparison labels.

Config SHA256:

- baseline seed 17: 7c3f1e01fa42a0b6f12862395acb24d2fdb241a99663bbc3dccb7b09e53034e2
- baseline seed 41: 06d006f385a5d1a46b8d602efc89664a124a76f995f38cc0cf582c03d0007c76
- hindsight seed 17: 3d5186612b4479507fd932384e385ad6de66f9c24df823911695fb6215c011e5
- hindsight seed 41: e99397838dbe1967ea5424c5871207353ce195b3a08a7e2be04ad42f787b987e
- hierarchical seed 17: 6f793e16a5bdc13ace04e78d2e4d505fbb2a3379629c84a56204754af83c0c41
- hierarchical seed 41: 6a0ebc7b7f326e9de2458614f0d7b9cd8bb526c6573ff1f635626fcc46e7eb01

## Checkpoint and loadability freeze

Each run must produce exactly update_5_final/ with metadata proving completed_optimizer_updates=5 and policy_update_steps=5, plus init/config/tokenizer/index/per-shard hashes. Before any blind evaluation, each export must pass an independent real loader/forward/minimal-generation smoke; caller-supplied PASS fields are not accepted as evidence.

## Storage gate

Measured existing final export size: 32,778,981,376 bytes. Reserved estimate: 6 x final export = 196,673,888,256 bytes; worst-case run scratch 8,000,000,000 bytes; evaluation/log scratch 4,000,000,000 bytes; safety margin 4,000,000,000 bytes; total 212,673,888,256 bytes. Observed free space at final freeze check: 213,723,570,176 bytes. This is a narrow PASS with approximately 1.05 GB residual headroom; no training should start if a fresh capacity check is below the reserved total.

## Scientific and server-safety boundary

No task, seed, estimator, endpoint, or task schedule was selected from Task-16 outcome-producing training. All writes and caches remain under /mnt/data/ywj; no sudo, global configuration, system installation, or other-user process/file was touched.

## Freeze artifact hashes

- training schedule: `c4b7856b221d5e336494fdf67be5fa59e6529c6ba8490023c5e7bf352c5d85cf`
- teacher guidelines: `d67b289865572270abbf82b1f7ea0367f6155967cb6eef779ad2eb6c73dd5241`
- training-pool manifest: `1b2818f379705b81b91c4e801c89418477de6db2edafe5ea7bcef64cab51a68c`
- extension provenance ledger: `18e0fa19961a5abba766b5004e082b4f5309773cc7dcf5e04a1da8c48b22e170`
- analyzer: `709fb5181237a4c58f83482b6e4b1849f1b754c91efac09bdd0971c54b0dda8e`
- export helper: `d9196fe9a74c1c1661f9d231b8324f265387ae7ebcccf903b2711cc3584902ac`
- independent load smoke: `8cb1eaa58a4b0b8058eab809219d70f5ebfb174c24aecc0a7bdcd1c01d9a650c`
