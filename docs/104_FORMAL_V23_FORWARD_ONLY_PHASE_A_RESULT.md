# Formal v2.3 Phase A — Forward-Only Clean Pool Result Seal

**Seal status:** `PHASE_A_CLEAN_POOL_COMPLETE_FORWARD_ONLY`

**Scope:** This report seals already-completed Phase A artifacts. It does not rerun qualification, change membership, rebuild SIFs, invoke Qwen, or authorize H8/H16 or formal training.

## 1. Execution and provenance

| Item | Value |
|---|---|
| Dataset | `obiwan96/endless-terminals` |
| Dataset revision | `26ecf78458e7f756e4d06780d5fbf3dd78e91815` |
| Frozen ordered-universe status | `FROZEN_MODEL_FREE_ORDER` |
| Ordered-universe source task count | 2,492 |
| Ordered-universe remaining task count | 2,434 |
| Ordered-universe bytes | 1,749,646 |
| Ordered-universe SHA256 | `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2e2a7281c34cc1dfc` |
| Ordering rule | SHA256(order_salt + newline + dataset_revision + newline + task_id + newline + task_tree_sha256), then (order_key, task_id) ascending |
| Order salt | `formal-v22-endless-credit-v1` |
| Source/code commit recorded by execution | `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| Qualification execution commit | `3cfb91c5596b6bcfb8bdf630a3164f945aaacd65` |
| Result-seal protocol commit | `5209db2f07b299c7e05c289fd7e4fef1f488aacf` |
| Result-seal task commit | `b149f1217caf61ebb475eacdae877b2dc74ffe29` |
| Server artifact root | `/mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/phase_a_forward_3cfb91c` |

The server-side runner had stopped before this seal. The last read-only operational check found no active Phase-A runner, GPU memory at 0 MiB, and 464,604,151,808 bytes free on `/mnt/data`. No files were deleted and no unrelated process was terminated.

## 2. Qualification accounting

| Quantity | Value |
|---|---:|
| Historical qualified rows retained | 81 |
| Forward-only qualification rows | 38 |
| Forward exclusions | 1 |
| Stable historical exclusions | 3 |
| Replacement rows | 4 |
| Final records | 120 |

The final records are not falsely represented as having one runtime provenance. The frozen forward-only rule retains already-qualified historical/r1 rows and uses r2 for the bounded repair/recovery and forward continuation:

- 78 final records have no `r2_attempt_label` and retain historical/r1 qualification evidence.
- 42 final records have an explicit r2 gate or forward qualification label.
- The final manifests preserve the per-record `runtime_version`, `relay_version`, SIF hash/size/path, task-tree hash, timeout contract, and qualification-row hash.

The r2 validation gate passed 5/5 at ordered indices `137, 151, 218, 133, 216`, with no failures and all counters zero.

## 3. Final frozen pools

### 3.1 Blind primary — 16

| ordered_index | task_id | note |
|---:|---|---|
| 133 | `task_000000_b4502202` | |
| 134 | `task_000000_f592bd63` | |
| 135 | `task_000000_77c55706` | |
| 136 | `task_000000_edfab650` | |
| 137 | `task_000000_bd9b4fcf` | |
| 138 | `task_000000_164fd07b` | |
| 139 | `task_000000_8113449f` | |
| 140 | `task_000000_c9374b3c` | |
| 141 | `task_000000_9435cb15` | |
| 142 | `task_000000_8b2995db` | |
| 143 | `task_000000_b6d23170` | |
| 144 | `task_000000_7c1151c2` | |
| 145 | `task_000000_8c253e57` | |
| 146 | `task_000000_11d81a33` | |
| 147 | `task_000000_b505a6c1` | |
| 148 | `task_000000_2cc4e981` | |

The r2/forward-labelled blind-primary rows are: 133 (`task_000000_b4502202`), 137 (`task_000000_bd9b4fcf`).

Manifest SHA256: `46055d031490ecc727f39bdef630c549f8cc5f70141ab8bae85a9d610df5987b`.

### 3.2 Blind alternate — 8

| ordered_index | task_id | note |
|---:|---|---|
| 149 | `task_000000_d1b8653e` | |
| 150 | `task_000000_6c29145d` | |
| 151 | `task_000000_ae44ef80` | |
| 152 | `task_000000_94e9a126` | |
| 153 | `task_000000_eb9c4db3` | |
| 154 | `task_000000_25f37b29` | |
| 155 | `task_000000_cb554308` | |
| 156 | `task_000000_5b37fd81` | |

The r2/forward-labelled blind-alternate rows are: 151 (`task_000000_ae44ef80`).

Manifest SHA256: `2d063ac4a6e70503d383777e92e5480d11ab7dbdc219b90b511561f4ad48447e`.

### 3.3 Training-screen candidates — 96

| ordered_index | task_id | note |
|---:|---|---|
| 157 | `task_000000_c2722f4e` | |
| 158 | `task_000000_d16b7d78` | |
| 159 | `task_000000_fe03a68f` | |
| 160 | `task_000000_c07ea718` | |
| 161 | `task_000000_93f20797` | |
| 162 | `task_000000_8aa6e143` | |
| 163 | `task_000000_fc83dfaf` | |
| 164 | `task_000000_b34bde0f` | |
| 165 | `task_000000_a31a3cdf` | |
| 166 | `task_000000_89a8f291` | |
| 167 | `task_000000_2fe597e0` | |
| 168 | `task_000000_77789dff` | |
| 169 | `task_000000_a5ac3423` | |
| 170 | `task_000000_6da1f55e` | |
| 171 | `task_000000_93d5d513` | |
| 172 | `task_000000_715a8e99` | |
| 173 | `task_000000_8fd511d2` | |
| 174 | `task_000000_a68f7aad` | |
| 175 | `task_000000_4ade8e9f` | |
| 176 | `task_000000_8309d13d` | |
| 177 | `task_000000_812b5469` | |
| 178 | `task_000000_5099beb6` | |
| 179 | `task_000000_1f9ea7e7` | |
| 180 | `task_000000_d9d2aa71` | |
| 181 | `task_000000_7674ac16` | |
| 182 | `task_000000_72541cd2` | |
| 183 | `task_000000_7d2d02ae` | |
| 184 | `task_000000_6d141838` | |
| 185 | `task_000000_c93ba862` | |
| 186 | `task_000000_5549dc69` | |
| 187 | `task_000000_55d66a27` | |
| 188 | `task_000000_ac0980f0` | |
| 189 | `task_000000_bacd32a8` | |
| 190 | `task_000000_92dc12e1` | |
| 253 | `task_000000_8d632927` | — replacement for ordered_index 191 |
| 192 | `task_000000_6e1f2f09` | |
| 193 | `task_000000_49f5ab89` | |
| 194 | `task_000000_7ccc8c43` | |
| 195 | `task_000000_9ed95fe4` | |
| 196 | `task_000000_2a2916a5` | |
| 197 | `task_000000_6c914471` | |
| 198 | `task_000000_fb7cd4f2` | |
| 199 | `task_000000_3341b098` | |
| 200 | `task_000000_86d3721a` | |
| 201 | `task_000000_789a0093` | |
| 202 | `task_000000_0726316c` | |
| 203 | `task_000000_bacc0d95` | |
| 204 | `task_000000_9f7626fe` | |
| 205 | `task_000000_72d0904b` | |
| 254 | `task_000000_8b547188` | — replacement for ordered_index 206 |
| 207 | `task_000000_b125ee17` | |
| 208 | `task_000000_54d91f57` | |
| 209 | `task_000000_ba64c6a0` | |
| 210 | `task_000000_84d4748a` | |
| 211 | `task_000000_d5a93e07` | |
| 212 | `task_000000_5664908c` | |
| 213 | `task_000000_ab99bfd9` | |
| 214 | `task_000000_44ceb612` | |
| 215 | `task_000000_ce8edbb1` | |
| 216 | `task_000000_fafa1b94` | |
| 255 | `task_000000_1a0902d6` | — replacement for ordered_index 217 |
| 218 | `task_000000_cfe02312` | |
| 219 | `task_000000_7ef80422` | |
| 220 | `task_000000_108c31ff` | |
| 221 | `task_000000_76096271` | |
| 222 | `task_000000_93a3581a` | |
| 223 | `task_000000_f4786414` | |
| 224 | `task_000000_82c8af2a` | |
| 225 | `task_000000_8607ce18` | |
| 226 | `task_000000_ed4f1aa3` | |
| 227 | `task_000000_d4f2a584` | |
| 228 | `task_000000_436d29e4` | |
| 229 | `task_000000_5e191900` | |
| 230 | `task_000000_86043975` | |
| 231 | `task_000000_9aca89bf` | |
| 232 | `task_000000_ba1d6ef0` | |
| 233 | `task_000000_08d6deda` | |
| 234 | `task_000000_f8a77fe1` | |
| 235 | `task_000000_e28cb093` | |
| 236 | `task_000000_bf374e63` | |
| 237 | `task_000000_1d4e5ca1` | |
| 238 | `task_000000_76b30c44` | |
| 239 | `task_000000_920aabd5` | |
| 240 | `task_000000_70e7bc81` | |
| 256 | `task_000000_5c0cba8f` | — replacement for ordered_index 241 |
| 242 | `task_000000_a3ddae74` | |
| 243 | `task_000000_f1459e23` | |
| 244 | `task_000000_9e66ec90` | |
| 245 | `task_000000_bbe73b2e` | |
| 246 | `task_000000_d8e9cab4` | |
| 247 | `task_000000_ec19deb6` | |
| 248 | `task_000000_65f3d0ea` | |
| 249 | `task_000000_1710ec8a` | |
| 250 | `task_000000_83f24961` | |
| 251 | `task_000000_1f619a68` | |
| 252 | `task_000000_561d42f1` | |

The r2/forward-labelled training-screen rows are: 253 (`task_000000_8d632927`), 254 (`task_000000_8b547188`), 216 (`task_000000_fafa1b94`), 255 (`task_000000_1a0902d6`), 218 (`task_000000_cfe02312`), 219 (`task_000000_7ef80422`), 220 (`task_000000_108c31ff`), 221 (`task_000000_76096271`), 222 (`task_000000_93a3581a`), 223 (`task_000000_f4786414`), 224 (`task_000000_82c8af2a`), 225 (`task_000000_8607ce18`), 226 (`task_000000_ed4f1aa3`), 227 (`task_000000_d4f2a584`), 228 (`task_000000_436d29e4`), 229 (`task_000000_5e191900`), 230 (`task_000000_86043975`), 231 (`task_000000_9aca89bf`), 232 (`task_000000_ba1d6ef0`), 233 (`task_000000_08d6deda`), 234 (`task_000000_f8a77fe1`), 235 (`task_000000_e28cb093`), 236 (`task_000000_bf374e63`), 237 (`task_000000_1d4e5ca1`), 238 (`task_000000_76b30c44`), 239 (`task_000000_920aabd5`), 240 (`task_000000_70e7bc81`), 256 (`task_000000_5c0cba8f`), 242 (`task_000000_a3ddae74`), 243 (`task_000000_f1459e23`), 244 (`task_000000_9e66ec90`), 245 (`task_000000_bbe73b2e`), 246 (`task_000000_d8e9cab4`), 247 (`task_000000_ec19deb6`), 248 (`task_000000_65f3d0ea`), 249 (`task_000000_1710ec8a`), 250 (`task_000000_83f24961`), 251 (`task_000000_1f619a68`), 252 (`task_000000_561d42f1`).

As a set, the training-screen indices are:
`157–190`, `192–205`, `207–216`, `218–240`, `242–252`, and `253–256`.
The manifest preserves deterministic replacement insertion order:

1. ordered index `191` excluded → `253`, `task_000000_8d632927`;
2. ordered index `206` excluded → `254`, `task_000000_8b547188`;
3. ordered index `217` excluded → `255`, `task_000000_1a0902d6`;
4. ordered index `241` excluded → `256`, `task_000000_5c0cba8f`.

Manifest SHA256: `549919ed5666810c6f763b0e5de122e739d6952b7cd88741b1cbda4c02b823c3`.

## 4. Exclusions and recovery provenance

Stable historical exclusions retained from the earlier qualification ledger:

- ordered index `191`;
- ordered index `206`;
- ordered index `217`.

New forward-only exclusion:

- ordered index `241`, task `task_000000_e24cd12d`;
- status: `RUNTIME_QUALIFICATION_FAILED`;
- provenance: build, pristine verifier, reference solution, persistence, reset, and teardown passed, while the final verifier returned reward 0;
- classification: task-specific failure under the frozen forward-only rule.

No excluded index appears in any final manifest. The copied `exclusion_retry_ledger.json` preserves the original stable exclusions, the new exclusion, replacement indices, retry counts, and zero model-outcome counters. There were no hidden retries beyond the recorded bounded-retry policy.

## 5. Runtime/relay/bundle identity

The r2 gate and forward rows reference:

| Item | Value |
|---|---|
| Runtime version | `formal-v23-forward-only-offline-runtime-20260922-r2` |
| Runtime manifest SHA256 | `59c2a245379ae86564837c7f64b750e7b7381702826b0efc7cb9c5db25287032` |
| Relay version | `formal-v23-forward-only-offline-relay-20260922-r2` |
| Relay manifest SHA256 | `b472e6c911859fea4214706c1249da2881ef1ba45766b670e4354d02abb9dab1` |
| Offline bundle manifest SHA256 | `d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08` |
| Offline bundle source commit | `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| Canonical verifier bytes modified | `false` |
| Public network dependency fetch | `false` |
| UV mode | `UV_OFFLINE=1`, `UV_PYTHON_DOWNLOADS=never` |

The r2 offline bundle is a provenance artifact, not a claim that the historical/r1 records were rerun under r2. Per-record runtime identity remains authoritative in each final manifest.

## 6. Counter boundary

All copied summary, ledger, gate, and manifest counters are zero:

| Counter | Value |
|---|---:|
| `model_calls` | 0 |
| `target_model_reward_rollouts` | 0 |
| `optimizer_updates` | 0 |
| `critic_calls` | 0 |
| `teacher_forwards` | 0 |
| `formal_evaluation_trajectories` | 0 |

Therefore this Phase A seal contains no target-model difficulty screening, no Qwen outcome exposure, no critic/teacher calls, no optimizer updates, and no blind evaluation trajectories. It is a model-free clean-pool construction result only.

## 7. Pre-commit consistency checks

The existing artifacts were checked without rerunning or recomputing qualification:

- final counts: 16 / 8 / 96;
- total final records: 120;
- unique task IDs: 120;
- unique ordered indices: 120;
- no role overlap;
- no excluded index in a final manifest;
- all final records match the frozen ordered universe on ordered index, task ID, source-relative path, and task-tree SHA256;
- every record has SIF path, byte count, SIF SHA256, runtime/relay identity, timeout contract, and qualification-row SHA256;
- manifest SHA256 values match `phase_a_summary.json`;
- replacement order is `253, 254, 255, 256`;
- all model/screening/training/critic/teacher/evaluation counters are zero.

## 8. Sealed artifact inventory

All files below are copied from the existing server evidence and committed without model weights:

| Artifact | SHA256 |
|---|---|
| `blind_alternate_8.json` | `2d063ac4a6e70503d383777e92e5480d11ab7dbdc219b90b511561f4ad48447e` |
| `blind_primary_16.json` | `46055d031490ecc727f39bdef630c549f8cc5f70141ab8bae85a9d610df5987b` |
| `exclusion_retry_ledger.json` | `7811d67dee17eaa45f07779eb9aa60ae1a22e0312dca0280f486648b3f2b8012` |
| `forward_builds.jsonl` | `c4e17ccdfc925fdcc8115822129c9589bcec53709ffb7bfb9c06d0e7144b4d8b` |
| `forward_qualification.jsonl` | `2222c48cc53719c324f7c44d662d4713c585f4be220047a21f225bf5880a957b` |
| `phase_a_summary.json` | `0616a28715df31234befd1f376106a37e79a45d2ee5e246cc5ed5cc2a3c0b4ba` |
| `r2_gate_rows.jsonl` | `28f67ef8be45f191975fab033800a5f329f2ed07fed6e5aded33b74e18267cfb` |
| `r2_gate_summary.json` | `64d8b5d20fd1fe3de49418ae8a0c6d6ad02996c06bcf0a0e95cafb13a63db7f2` |
| `r2_offline_bundle_manifest.json` | `d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08` |
| `r2_runtime_identity.json` | `a484df7fbb5b832ff7d1881f3519d4ca5535e0cc6fb712cb6b069d85b428e091` |
| `state.json` | `0616a28715df31234befd1f376106a37e79a45d2ee5e246cc5ed5cc2a3c0b4ba` |
| `training_screen_96.json` | `549919ed5666810c6f763b0e5de122e739d6952b7cd88741b1cbda4c02b823c3` |

The report is intentionally accompanied by the full JSON/JSONL evidence rather than replacing it with a narrative summary.

## 9. Boundary after seal

This seal does **not** authorize:

- H8/H16 calibration;
- Qwen difficulty screening;
- GRPO, Hindsight, or Hierarchical training;
- teacher or critic execution;
- blind evaluation;
- cleanup or checkpoint deletion.

Those require a new Supervisor review and a new task contract.
