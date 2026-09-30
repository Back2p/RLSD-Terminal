# Protocol 165 — TASK04 LR-LOW Authorization-Contract Recovery

## Status

Engineering recovery only. No TASK04 model call is authorized by this document alone.

The previous LR-LOW launcher invocation exited before creating the run directory or RUN_STARTED record because the launcher read two authorization fields from the wrong JSON level. No model was instantiated; model calls, rollout/generation requests, optimizer updates, critic calls, teacher forwards, and endpoint trajectories remained zero.

The failed launcher attempt is preserved as engineering evidence. It is not a scientific run and it does not consume a training result.

## Confirmed root cause

The frozen authorization payload stores:

- `binding_hashes.task04_premodel_manifest_sha256`
- `one_shot.no_retry_or_resume`

The launcher incorrectly queried:

- top-level `task04_premodel_manifest_sha256`
- top-level `no_retry_or_resume`

The authorization bytes and bound manifest hash were otherwise valid.

## Authorized repair scope

The only code repair permitted is:

1. Read the manifest binding from `auth["binding_hashes"]["task04_premodel_manifest_sha256"]`.
2. Read the one-shot rule from `auth["one_shot"]["no_retry_or_resume"]`.
3. Add/retain CPU-only regression coverage that fails if either field is again read from the top level.

No scientific config, model, task schedule, endpoint manifest, seed map, optimizer, checkpoint cadence, evaluator, reward, verifier, or runtime version may change.

Repair commits already applied:
- launcher fix: `50f68bff927c9094179fe2c2273f976ea16abf7a`
- regression assertion: `d4876f61978b13236d15bbfd8a3d4eebe7d7b3fa`

## Previous authorization disposition

The previous `TASK04_MODEL_CALL_AUTHORIZED` record at commit `7aefd1133a51a78bf97a6529ba39101a4d1373bb` is **retired for execution** after the failed pre-model launcher gate.

Do not reuse its bytes to launch LR-LOW, even though no model call occurred.

A fresh LR-LOW-only authorization must be generated after the repaired launcher and execution bundle are committed, reverse-fetched, hash-verified, and freshly re-audited on the server.

## Gate A — Source and regression verification

Before server deployment:

- fetch launcher and test from current GitHub main;
- verify exact Git blob / SHA256;
- run the full TASK04 model-free test suite under the pinned server Python;
- require all tests pass;
- specifically verify the nested authorization field regression.

No model/runtime imports beyond the existing model-free test contract.

PASS label:
`TASK04_AUTH_SCHEMA_REPAIR_TEST_PASS`

## Gate B — Rebuild/reseal execution bundle only

Refresh the TASK04 execution bundle with the repaired launcher/test and any inventory/hash file mechanically required by the existing Protocol 163/164 bundle contract.

Do not rebuild scientific data/config unless an identity check requires it.

Require:
- scientific resolved configs byte-identical to the previously frozen LR-LOW/LR-HIGH configs;
- training Parquet byte-identical;
- seed map byte-identical;
- endpoint manifest byte-identical;
- TASK03 trainer byte-identical;
- model loader-input hashes unchanged.

Record exact changed-file inventory and explain that changes are engineering launcher/test/inventory only.

## Gate C — Fresh model-free live audit

Repeat the existing TASK04 live prelaunch audit after the repaired bundle is deployed.

Require:
- host `lh4090-node031`;
- 8 RTX 4090 GPUs idle;
- no TASK03/TASK04 trainer/vLLM run active;
- LR-LOW run/endpoint/compat paths absent;
- all source/model/derived hashes pass;
- exact 40-row first-ten-update prefix;
- 10 updates / 160 training trajectories;
- exact 1,280 request/turn seeds;
- disk reservation projected free >= 1.1 TB guard;
- no cleanup/deletion to satisfy disk gate.

If projected free is below the guard, HARD STOP.

## Gate D — Fresh LR-LOW-only authorization

Only after A/B/C evidence is committed to GitHub main and reverse-fetched/hash-verified, create a **new** authorization payload with status:

`TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2`

It must bind:
- repaired launcher SHA256;
- repaired execution-bundle inventory SHA256;
- frozen TASK04 premodel manifest SHA256;
- fresh live-audit SHA256;
- wall-time forecast SHA256;
- TASK03 source premodel manifest SHA256;
- frozen endpoint manifest SHA256;
- exact LR-LOW scientific scope only.

The new payload must authorize exactly:
- LR-LOW = 5e-7;
- fresh pristine Qwen3-8B;
- seed17;
- same N20 first-ten-update schedule;
- H8;
- 10 successful optimizer updates;
- 160 fresh canonical training rollouts;
- final-only U10 checkpoint/export;
- metadata-only compatibility copy under Protocol 164;
- exactly one frozen 40-key endpoint evaluation after successful training/seal gates.

The new payload must explicitly set nested:
- `one_shot.no_retry_or_resume=true`
- `one_shot.no_overwrite=true`
- `one_shot.stop_on_any_hard_gate_or_incomplete_run=true`

It must not authorize LR-HIGH.

Commit the authorization, reverse-fetch exact bytes, copy those exact bytes to the required server status path, and verify SHA256 before launch.

## Gate E — Exactly one LR-LOW launch

Only after Gate D passes, invoke the repaired frozen launcher exactly once for LR-LOW with the new authorization SHA.

If any launcher pre-model gate fails:
- preserve evidence;
- HARD STOP;
- do not create a third authorization automatically.

If training starts:
- require 10 independent finite optimizer-step events;
- 160/160 fresh canonical training rollouts;
- no critic/teacher;
- final-only U10 checkpoint/export;
- no U5/intermediate save;
- no resume/retry.

If training or export is incomplete, HARD STOP and do not start endpoint or LR-HIGH.

## Gate F — LR-LOW compatibility copy and endpoint

After successful training:

1. Preserve original U10 export unchanged.
2. Create the Protocol 164 metadata-only compatibility copy.
3. Prove only `config.json.architectures` changes from `FSDPQwen3ForCausalLM` to `Qwen3ForCausalLM`.
4. Verify all weights/index/tokenizer/model hyperparameters unchanged.
5. Run required model-free loadability checks.
6. Run exactly one frozen 40-key endpoint evaluation.

Require:
- 40/40 canonical endpoint trajectories;
- optimizer=0;
- critic=0;
- teacher=0;
- exact frozen endpoint manifest/seed keys.

Seal:
- success count;
- request count;
- parser/runtime/timeout counts;
- paired results vs LR=1e-6 U10 reference;
- hashes and reverse verification.

PASS label:
`TASK04_LR_LOW_COMPLETE_SEALED`

## LR-HIGH disposition

LR-HIGH remains **unauthorized** under Protocol 165.

After LR-LOW is complete and GitHub reverse-verified:
- report LR-LOW result to Supervisor;
- perform a fresh disk/time/resource review;
- only then create a separate LR-HIGH authorization if budget and guards still pass.

## Hard prohibitions

Do not:
- reuse the retired authorization for launch;
- change LR-LOW scientific configuration;
- alter TASK03 or existing TASK04 frozen inputs;
- rerun TASK03;
- run LR-HIGH;
- retry/resume LR-LOW after any new hard gate failure;
- run LR=5e-6;
- add seeds;
- run LoRA/framework comparison;
- run Hindsight/RLSD/SFT/flagship/blind/Terminal-Bench/Batch3;
- clean/delete preserved assets.

## Interpretation

This recovery only fixes the launcher-to-authorization schema contract. It does not alter or rescue a scientific result because no LR-LOW model call occurred in the failed attempt.


## 2026-09-30 V2 authorization-status contract correction

A second model-free contract mismatch was identified before any V2 authorization was created: the launcher still accepted only the retired V1 status `TASK04_MODEL_CALL_AUTHORIZED`, while this protocol requires `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2`.

The launcher is therefore narrowed further:

- accept only `status == "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2"`;
- explicitly reject LR-HIGH under this V2 authorization;
- require `execution_order == ["LR-LOW"]`;
- continue requiring the nested `binding_hashes.task04_premodel_manifest_sha256`;
- continue requiring nested `one_shot.no_retry_or_resume == true`;
- reject the retired V1 status.

This is an engineering authorization-schema correction only. No scientific input or runtime setting changes.

Repair commits:
- launcher V2/LOW-only contract: `10f34b89a3c3987084a46b714c616b4c28437064`
- regression coverage: `12aebea8b88720394b7332064c35c59633e8a235`

Because the launcher bytes changed after Gates A–C were sealed at `4b99f2f`, those gates are no longer sufficient launch evidence by themselves. Re-run the affected model-free source/bundle/live-audit gates against the new launcher bytes before creating V2 authorization. Do not reuse the previous 19-file bundle inventory as the final V2 binding without resealing it.

No V2 authorization exists yet; model/training/evaluation counters remain zero until a fresh V2 payload is created, committed, reverse-verified, synced, and hashed on the server.
