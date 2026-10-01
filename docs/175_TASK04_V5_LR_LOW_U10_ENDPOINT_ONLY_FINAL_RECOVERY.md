# Protocol175 — TASK04 V5 LR-LOW U10 Endpoint-Only Final Recovery

## Objective and terminal states

Run exactly one frozen 40-trajectory endpoint evaluation using the already completed, immutable V5 LR-LOW U10 weights. The only legal terminal states are `SUCCESS` and `FAIL-CLOSED`. No training, resume, or retry is authorized.

Protocol174 remains permanently closed. Its consumed claim, forensic records, and absent endpoint result are immutable. Protocol175 uses a new source set, authorization, status directory, and claim namespace; it does not repair or reuse the Protocol174 claim.

## Frozen scientific identity

| Field | Frozen value |
|---|---|
| Condition | `TASK04_GRPO_LR_LOW_U10` |
| Model | Existing V5 LR-LOW U10 Qwen3-8B export |
| Compatibility model | `/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/compat/lr_low_recovery169_v5_update10/policy` |
| Endpoint root | `/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low_recovery169_v5_endpoint` |
| Endpoint tasks / keys | 20 tasks × 2 slots = 40 frozen keys |
| Horizon | H8 |
| TASK03 evaluator SHA256 | `f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476` |
| Endpoint manifest SHA256 | `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864` |
| Training parquet SHA256 | `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff` |

Keep the same tasks, keys, seeds, SIFs, source trees, verifier, evaluator, prompt construction, H8, and generation/evaluation semantics. Revalidate the existing seven U10 shards and compatibility copy read-only. Do not rebuild the compatibility copy. The only compatibility metadata difference remains `config.json.architectures`: `FSDPQwen3ForCausalLM` → `Qwen3ForCausalLM`; all weights, tokenizer, and index files remain byte-identical.

Protocol174’s claim raw SHA256 is `27104af32e43b5d37cb82db02c8feb8d8bdd78a1cc6cc593afbd8ac41e208a30`. Preserve it and all Protocol174 evidence unchanged. Its evaluator subprocess was not invoked and it produced no endpoint trajectory or score.

## Claim-boundary design

All validation, path resolution, auth/hash checks, environment construction, argv construction, log preparation, wrapper/source verification, and output absence checks must finish before creating a Protocol175 claim. A stdlib-only armed executor receives the exact prepared executable, argv, cwd, and evaluator environment; it signals `READY` and waits without importing the evaluator or any model/runtime package. Before it signals `READY`, the child independently verifies the private descriptor bytes against the descriptor SHA passed on its command line, preventing a post-validation descriptor replacement from changing the execution target.

Before official dispatch, run a real-command rehearsal using the exact sealed execution descriptor: spawn the real pinned Python, real armed executor, real Protocol174 wrapper command, frozen cwd/environment/model/output paths; require `READY`, then send `ABORT` without creating a claim or sending `GO`. Confirm no evaluator process, model load, CUDA use, endpoint root, or trajectory.

The private execution descriptor stores the exact full evaluator environment and exact ordered argv. It is server-only because ambient environment values may be sensitive. GitHub evidence stores only its SHA256 and a redacted environment inventory (safe allowlisted values plus hashes), never secret values.

## Durable artifacts and authorization

Use only the new status namespace:

```text
status/v5_endpoint_recovery_protocol175/
claims/<AUTH_SHA_PREFIX>/ENDPOINT_EVAL_CLAIM_PROTOCOL175.json
```

The Protocol175 authorization must bind the Protocol172 training closeout; Protocol173 fail-closed record; Protocol174 forensic correction, corrected U10 inventory, compatibility provenance, post-claim fail-close record, Protocol174 auth and claim hashes; Protocol175 launcher, armed executor, wrapper, source seal, execution descriptor, and real-command rehearsal; plus the exact evaluator, endpoint manifest, training parquet, runtime contract, and model identity. Scope is one endpoint evaluation, 40 keys, H8; training, resume, training retry, LR-HIGH, blind, and Terminal-Bench are false.

Each repaired runtime source set is deployed to a fresh source-commit-versioned runtime directory; never overwrite an earlier deployed source set. Source seals, private descriptors, redacted descriptor records, rehearsals, and authorization files are likewise versioned by the sealed source commit/auth identity. Never overwrite an earlier pre-claim record; a repair uses a new source commit and a new artifact namespace while preserving old bytes. The authorization validator returns the canonical JSON digest separately from the raw-byte SHA256, and regressions cover both identities.

The Protocol175 launcher and its exact `Protocol175.md` runtime copy live together in that versioned runtime directory. The runtime copy must be byte-identical to this canonical repository document. Source-seal verification scans the preserved legacy seal and versioned seals, checks their schema and bindings, and requires exactly one seal whose file hashes match the currently deployed source bytes. It does not overwrite earlier seals or descriptors.

### 2026-10-01 pre-claim authorization-digest repair

The first official `--dispatch` invocation stopped before READY, dispatch-log creation, claim creation, or evaluator start because `validate_auth()` returned the raw-byte SHA in a position that `verify_auth_files()` treats as the canonical JSON SHA. A read-only audit confirmed that Protocol175 READY, claim, result, summary, trajectories, and endpoint root were absent; all GPUs remained idle and model/generation/update/critic/teacher/evaluation counters remained zero. Therefore the single Protocol175 endpoint claim was not consumed.

The repair returns canonical and raw digests in their explicitly named fields and adds regressions for both values. It also makes source-seal and descriptor-public paths source-commit-versioned, deploys the revised launcher and exact protocol copy in a fresh runtime directory, and preserves all prior Protocol175 descriptors, rehearsals, authorization candidate/installation, and Protocol174 evidence unchanged. Because the source bytes change, the old authorization does not authorize the revised source; a new descriptor, rehearsal, and authorization must be sealed and reverse-verified before the still-unconsumed single endpoint claim may be attempted.

Authorization and digest sidecar are exclusive-created, fsynced, committed to GitHub main, and reverse-verified before exact bytes are installed on the server. Do not dispatch if source, authorization, or any frozen input differs.

## Official dispatch sequence

1. Verify source seal, exact execution descriptor, authorization, and every frozen hash.
2. Verify endpoint root and Protocol175 claim namespace are absent; preserve and verify the Protocol174 claim.
3. Perform a fresh `lh4090-node031` host audit: eight idle RTX4090s, no conflicting TASK03/TASK04 evaluator/trainer, disk free above the 1.1 TB guard.
4. Open the unique status log before starting the child; spawn the armed executor with the sealed descriptor and preopened stdout/stderr.
5. Receive `READY`; verify child alive; write `READY_TO_EVALUATE_PROTOCOL175.json` exclusively and fsync file and parent directory. Bind exact source hashes, argv, cwd, environment metadata, model/output/manifest identities, child PID, and zero counters.
6. Recheck GPU/process/disk and endpoint/claim absence while allowing only this launcher and armed child.
7. Exclusive-create and fsync the single Protocol175 claim.
8. The next application-level operation is exactly one `write(GO)` to the armed child. On `GO`, the child immediately calls `os.execve` with the descriptor bytes. No path lookup, config parsing, or command construction occurs after claim.

The claim means the evaluator execution chain is fully prepared and a live armed child is waiting for `GO`. Once the claim exists, every failure is `FAIL-CLOSED`: no source/auth/path repair, second claim, retry, resume, V6, or partial completion patch-up. If claim creation succeeds but the `GO` write or later launcher bookkeeping raises, treat the claim as consumed, never retry, close only the existing pipe as needed to fail closed, drain the same child, and attempt to seal a terminal FAIL-CLOSED record. If an exception occurs before any claim file exists, abort and reap the armed child without invoking the evaluator.

## Model-free qualification

The pinned Python model-free suite must cover the real helper path and isolated fake-exec handshake: READY success; descriptor-byte tampering rejected before READY; abort before claim; claim callback failure leading to child abort; GO and fake executor exit 0; fake executor nonzero; duplicate-state rejection; authorization repo/host/zero-counter bindings; and a regression for Protocol174’s undefined `claim_root` after-claim bug. Static/compile checks must prove no heavy imports or evaluator import before `GO`, and that the statement immediately after durable claim is the single GO write.

The real-command armed rehearsal must use the exact descriptor later used by official dispatch. After `READY`, abort and reap the child; do not create the official claim, send `GO`, invoke the evaluator, load a model, use CUDA, or create endpoint outputs.

## Result and interpretation

`SUCCESS` requires normal evaluator completion, 40/40 unique identities exactly matching the frozen manifest, complete summary/verifier outputs, and all summary checks passing. Then report `X/40` alongside BASE 22/40 and historical GRPO 25/40 with the qualification: single seed, N20, in-pool, preliminary; not held-out/generalization/significance. The training reward 72/160 is a training-process metric, not endpoint success.

If any claim has been created but success criteria are not met, preserve a complete `FAIL-CLOSED` record including claim/READY hashes and times, child/exec state, evaluator-started yes/no, trajectory count, model-call count, error, and final GPU/process/disk state. Commit and reverse-verify the terminal evidence, then stop.

## Explicit prohibitions

No retraining, training resume, V6, LR-HIGH, extra seed, Hindsight/RLSD/SFT, blind, Terminal-Bench, cleanup, task/seed/model/SIF/source/verifier/evaluator/manifest/prompt/generation changes, endpoint-root substitution, Protocol174 claim reuse, or second endpoint attempt. Before claim, only engineering/runtime repairs that preserve the frozen scientific identity are allowed; each repair requires tests, a new commit and GitHub reverse verification, recomputed bindings, a new descriptor/auth if needed, and a fresh real-command armed rehearsal. After claim, no repair or retry.

## Execution starting point

Start from GitHub main `733e1f8908eeb344107e740c2a469f1ec929494a`. Implement Protocol175 source/tests and this protocol in a clean checkout, reverse-verify source on main, deploy only those exact bytes to the server, then execute the gates above. Stop only after sealed `SUCCESS` or sealed `FAIL-CLOSED` evidence and GitHub reverse verification.
