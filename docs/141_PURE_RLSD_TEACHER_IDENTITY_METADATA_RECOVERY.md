# Monday N=36 — PURE_RLSD Teacher Identity Metadata Recovery

Date: 2026-09-26

Status: AUTHORIZED METADATA-ONLY REPAIR BEFORE ANY PURE_RLSD TEACHER FORWARD OR OPTIMIZER UPDATE

## 0. Observed failed attempt

The first PURE_RLSD SP2 DEV4 gate attempt completed the frozen rollout phase but
failed before teacher scoring and before PPO optimization.

Observed attempt-local counters:

- target generation requests = 118
- completed rollouts = 16 / 16
- reward = 8 / 16
- optimizer updates = 0
- critic calls = 0
- teacher forwards = 0
- DEV evaluation = 0

Failure:

`teacher target IDs differ from student response IDs`

The failure occurred during training-input conversion / identity-metadata
validation.

The failed attempt is engineering evidence only. Its 16 rollout trajectories
must not be counted as a successful method gate and must not be merged with a
later retry.

---

## 1. Root-cause classification

Repository inspection shows the frozen project SkyRL patch is designed to:

1. build teacher inputs from the exact sampled `response_ids`;
2. preserve those exact IDs as `teacher_target_response_ids` metadata.

The active Monday adapter also requires this metadata.

The observed runtime failure is consistent with a runtime-overlay variant that
constructed the teacher batch from the exact response IDs but omitted only the
identity metadata handoff.

This is therefore treated as a metadata-provenance transport defect unless a
post-repair exact-token comparison proves otherwise.

No evidence currently shows that the actual teacher target token IDs differ
from the sampled student response token IDs.

---

## 2. Frozen repair

Authoritative repair commit:

`0396c4f56bd72390488af6bfbab9ef7e5478dec1`

Test commit:

`d526a7fdeae63cd87735cc362755392d532bce0a`

The Monday adapter now applies the following fail-closed rule for RLSD arms:

- derive expected identity only from the current
  `generator_output["response_ids"]`;
- if upstream metadata already contains
  `teacher_target_response_ids`, normalize to Python integer lists and
  require exact equality;
- if that metadata field alone is absent, persist the exact expected IDs;
- if any existing target ID differs, raise the same mismatch error.

The repair changes metadata provenance only.

It must NOT change:

- student prompt/messages/token IDs;
- sampled student response IDs;
- teacher guideline;
- teacher sequence construction;
- teacher attention mask;
- task/seed/sampling;
- credit formulas;
- optimizer settings;
- SP2/TP4 runtime profile;
- H8 / generation budget;
- train or DEV manifests.

---

## 3. Required model-free validation

Before another GPU rollout:

1. run the new metadata unit tests;
2. run existing terminal-RLSD alignment tests;
3. py_compile the modified adapter;
4. verify the exact generator response IDs are unchanged by the helper;
5. verify three cases:
   - absent metadata -> exact IDs are attached;
   - matching metadata -> accepted;
   - mismatching metadata -> fail closed;
6. verify prompt-isolation remains PASS.

If any test fails:

`PURE_RLSD_METADATA_REPAIR_PREFLIGHT_BLOCKED`

STOP.

---

## 4. Authorized fresh PURE_RLSD gate retry

After Section 3 passes, authorize exactly ONE fresh PURE_RLSD DEV4 gate
attempt under the already-frozen successful GRPO SP2 runtime profile.

The retry must use:

- exact same DEV4 tasks;
- exact same seed/sampling derivation;
- H8;
- 4 rollouts/task;
- 16 new rollout trajectories total;
- exact Qwen3-8B;
- SP2 policy sequence parallel;
- vLLM TP4;
- same CPU offload / gradient checkpointing / reshard profile;
- same teacher-guideline manifest;
- same optimizer budget: exactly one required optimizer update.

Do not reuse the failed attempt's rollout objects as the successful gate input.

Do not concatenate old and new attempts.

The old attempt remains an append-only engineering failure record.

---

## 5. PURE_RLSD PASS conditions

The fresh retry passes only if all are true:

- 16 / 16 fresh rollouts complete;
- teacher forward is actually reached;
- teacher target IDs equal the exact sampled student response IDs;
- missing-oracle ratio = 0;
- no Hindsight turn redistribution occurs;
- nontrivial RLSD action-token reweighting occurs;
- observation/non-action actor-credit mask remains zero;
- policy loss is finite;
- exactly one optimizer update completes;
- export/checkpoint behavior matches the frozen gate policy.

If the same target-ID mismatch recurs after the repair:

`PURE_RLSD_TRUE_TOKEN_IDENTITY_BLOCKED`

STOP and preserve the exact target/student token diff. Do not weaken the
identity check.

---

## 6. Continuation after PURE_RLSD PASS

Once PURE_RLSD passes:

1. run HINDSIGHT gate under the exact same SP2 runtime profile;
2. run HINDSIGHT_RLSD gate under the exact same SP2 runtime profile;
3. HINDSIGHT_RLSD uses the same repaired identity-metadata path and must prove
   exact token identity before teacher refinement;
4. once all four trainable methods have one valid optimizer update, record:
   `MONDAY_PILOT_METHOD_GATE_PASS`;
5. immediately start the controlled seed17 train36 quartet under Protocol 140.

No additional Supervisor round-trip is required for healthy progression.

---

## 7. Remote GitHub-auth workaround

The GPU server's git remote authentication is not scientific authority and
must not block execution if the Codex GitHub connector can read authoritative
main.

Until server GitHub authentication is repaired:

1. use the connected GitHub plugin to read/verify authoritative main;
2. treat the server's clean `e8bac946...` checkout as the frozen base;
3. materialize the exact changed runtime file(s) from authoritative main in
   the executor environment;
4. transfer them to the GPU server over the already-working executor-to-server
   channel;
5. record:
   - server base HEAD;
   - authoritative GitHub commit;
   - local transferred-file SHA256;
   - remote transferred-file SHA256;
6. require local and remote SHA256 equality before launch;
7. record the server worktree as an explicit verified runtime overlay rather
   than falsely claiming its git HEAD equals latest main.

Do not use the server's local bundle remote as a substitute for latest main.

Do not copy unrelated dirty/untracked files into the runtime overlay.

This workaround is only for exact code/protocol synchronization; it does not
change the scientific configuration.
