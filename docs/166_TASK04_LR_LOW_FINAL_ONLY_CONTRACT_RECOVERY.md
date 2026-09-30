# Protocol 166 — TASK04 LR-LOW Final-Only Contract Recovery and Fresh Replacement Run

## Status

Engineering recovery after a consumed one-shot run. This protocol does not treat the failed LR-LOW attempt as an efficacy result and does not authorize LR-HIGH.

The prior LR-LOW V2 attempt is permanently preserved and excluded from scientific comparison:
- 16/160 canonical training rollouts;
- 99 generation-request attempts;
- exactly 1 finite optimizer update;
- no checkpoint/export;
- no endpoint trajectory;
- critic=0, teacher=0;
- hard stop before checkpoint decision/save because the runtime checkpoint contract resolved to TASK03 milestones `(5,10,20)` while TASK04 config was `[10]`.

No resume is allowed because no eligible checkpoint exists and the previous authorization was consumed.

## Root-cause classification

Protocol 164 intended TASK04 final-only checkpointing at U10. The frozen TASK03 trainer imports a module named `task03_optimizer_contract` at two runtime sites. The shadow-module strategy was not robust across the actual distributed runtime: the effective runtime at the checkpoint decision used the frozen TASK03 contract `(5,10,20)` rather than the TASK04 final-only contract `(10,)`.

This is an engineering module-resolution/config-contract failure. It is not evidence about LR=5e-7 efficacy.

## Repair design — remove module-name ambiguity

Do not modify the original frozen TASK03 trainer file.

The TASK04 bootstrap must:
1. verify the original TASK03 trainer SHA256 is exactly the frozen value;
2. require exactly two occurrences of `from task03_optimizer_contract import`;
3. rewrite only those two import names in memory to `from task04_lr_low_optimizer_contract import`;
4. reject any unexpected occurrence count or residual legacy import;
5. execute the otherwise byte-identical trainer source;
6. use the uniquely named TASK04 module for both optimizer-event and checkpoint/disk-contract imports.

The unique module must expose the same optimizer-event semantics as TASK03 but freeze:
- `MILESTONE_STEPS=(10,)`;
- `FUTURE_ARM_PAIRS=1`;
- the existing TASK04 1.1 TB disk guard and reservation math.

Applied implementation commits before this protocol:
- unique LR-LOW contract module: `3d3941a87512039872fab3bf07e904ab9f9da412`;
- bootstrap exact-two-import rewrite: `f855805eaea2fb9d325c7cb061f6cd2abaeb0283`;
- regression coverage: `55984477ef6e652f3498db095f2114a31a3e58e5`.

These are engineering-only changes. No reward, rollout, loss, advantage, optimizer hyperparameter, learning rate, task, seed, or endpoint key changes are permitted.

## Gate A — model-free source proof

Before any server experiment:
- reverse-fetch/hash-verify the unique contract, bootstrap, tests, and this protocol from current main;
- run the full TASK04 model-free test suite under the pinned server Python;
- prove the frozen trainer still has exactly two legacy import sites;
- prove the compatibility bytes differ from the frozen trainer only by those two import-name substitutions;
- compile the compatibility bytes successfully;
- prove the unique module resolves correctly even when the TASK03 runtime directory appears earlier on `PYTHONPATH`;
- prove `MILESTONE_STEPS==(10,)` and `FUTURE_ARM_PAIRS==1`.

PASS label: `TASK04_166_UNIQUE_CONTRACT_MODEL_FREE_PASS`.

## Gate B — fresh recovery config and output namespace

Never overwrite or reuse the failed `runs/lr_low` attempt.

Create a fresh recovery namespace, for example:
- run: `runs/lr_low_recovery166`;
- endpoint: `runs/lr_low_recovery166_endpoint`;
- compatibility export: `compat/lr_low_recovery166_update10`;
- resource/start evidence: unique `lr_low_recovery166_*` paths.

Create a fresh resolved config from the previously frozen LR-LOW config. The only allowed differences are operational path/run-label fields needed for the new namespace. Scientific fields must remain byte/semantic identical, including:
- policy LR = `5e-7`;
- seed17;
- same N20 first-ten-update task order;
- same exact rollout seed map;
- H8;
- 10 updates / 160 canonical training rollouts;
- checkpoint_steps `[10]`;
- same optimizer/loss/sampling/verifier/runtime settings.

Produce a machine-readable JSON-pointer diff and require it to equal the operational allowlist exactly.

## Gate C — refreshed execution bundle and live audit

Refresh/reseal the execution bundle with the Protocol166 bootstrap, unique contract module, recovery launcher/config support, tests, and inventory.

Then perform a fresh live audit on `lh4090-node031`:
- frozen source/model/data/seed/endpoint hashes pass;
- failed V2 attempt remains present and untouched;
- all new recovery output roots are absent;
- 8 RTX4090 GPUs idle;
- no TASK03/TASK04 trainer/vLLM process active;
- current free disk and the full LOW + possible future HIGH reservation still preserve >=1.1 TB;
- no cleanup/deletion is used to pass the guard.

Commit all Gate A-C evidence to main and reverse-verify every changed artifact before authorization.

## Gate D — V3 recovery authorization

After Gates A-C pass, create a new authorization status:

`TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3`

It must bind:
- exact Protocol166 bootstrap SHA256;
- unique LR-LOW contract SHA256;
- refreshed execution-bundle inventory SHA256;
- recovery resolved-config SHA256;
- frozen training Parquet / seed-map / endpoint-manifest hashes;
- frozen TASK03 trainer SHA256;
- fresh live-audit SHA256;
- current disk reservation evidence;
- exact recovery output roots.

Scope is exactly one fresh replacement LR-LOW run from pristine Qwen3-8B:
- LR `5e-7`;
- seed17;
- same N20 schedule and seeds;
- 10 successful optimizer updates;
- 160/160 fresh canonical training rollouts;
- final-only U10 checkpoint/export;
- no critic/teacher;
- one metadata-only compatibility copy;
- exactly one frozen 40-key endpoint evaluation after successful training/export gates.

The launcher used for this recovery must accept V3 only and must refuse the retired V1/V2 authorization statuses.

## Gate E — exactly one fresh replacement run

Run from pristine Qwen3-8B. Do not resume from the failed U1 attempt.

Acceptance:
- optimizer success events exactly 1..10, contiguous and finite;
- 160/160 canonical fresh rollouts;
- no U5 or intermediate checkpoint/export;
- exactly one U10 checkpoint/export pair;
- no deletion/cleanup event;
- no critic or teacher;
- training exits cleanly.

If any hard gate fails after V3 launch, preserve evidence and STOP. Do not automatically issue V4.

## Gate F — compatibility copy and endpoint

After successful U10 training:
1. preserve original U10 export unchanged;
2. apply the already established metadata-only architecture compatibility copy;
3. prove only `config.json.architectures` changes to canonical `Qwen3ForCausalLM`;
4. verify every weight/index/tokenizer byte is otherwise unchanged;
5. run the existing model-free loadability checks;
6. run exactly one frozen 40-key endpoint.

Endpoint requirements:
- 40/40 canonical trajectories;
- optimizer=0, critic=0, teacher=0;
- exact frozen endpoint task/seed/slot keys;
- report success count, requests, parser/runtime/timeout counts, and paired comparison against the existing LR=1e-6 U10 reference (20/40).

PASS label: `TASK04_LR_LOW_RECOVERY166_COMPLETE_SEALED`.

## Scientific handling of failed V2 attempt

The failed V2 U1 attempt is engineering evidence only. Do not merge its 16 rollouts, reward, or optimizer event into the replacement run. The replacement starts from pristine initialization and the original frozen seed schedule.

## LR-HIGH

LR-HIGH remains unauthorized. After LOW recovery is sealed and reverse-verified, refresh disk/time budget and return to Supervisor before any HIGH authorization.

## Prohibited

- resume/reuse of the failed V2 run;
- deleting/overwriting the failed run;
- changing LR, optimizer, batch, task order, seeds, H8, verifier, endpoint manifest, runtime versions, or model;
- extra checkpoints/endpoints;
- LR-HIGH;
- LR=5e-6;
- extra seeds;
- LoRA/second framework;
- Hindsight/RLSD/SFT/flagship/blind/Terminal-Bench/Batch3;
- storage cleanup to satisfy a gate.
