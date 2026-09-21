# Meeting 108/109 — Clean Training Pool Rebuild Protocol

Date: 2026-09-21

## Supervisor decision

This protocol supersedes `docs/95_FORMAL_V22_HORIZON_4_VS_8_DEV_CALIBRATION.md` for execution.

The H4-vs-H8 protocol remains part of the historical audit trail and MUST NOT be deleted, but no H4/H8 model rollout is authorized by this task.

Parent runtime repair:

- commit: `e0d67d24a43fc3ea01de5da78ba77996a1038c68`
- status: `POSITIVE_CONTROL_RUNTIME_REPAIRED_8_OF_8_PASS`
- repaired runtime path: relay-backed screening / verifier path
- previous 144 Formal-v2.2 screening outcomes: permanently invalidated
- remaining 624 old screening keys: not resumed and not authorized

Current research direction is a controlled comparison on the same tasks, same initialization, same rollout/training budget, with credit assignment as the intended experimental variable.

The current phase is NOT training. The immediate goal is to rebuild a clean, auditable train/eval task protocol.

---

## 1. Scientific target

The evolving method family is:

`trajectory outcome -> turn credit -> token refinement`

Candidate formal arms for later Supervisor freeze are:

1. GRPO / trajectory-level outcome credit
2. Hindsight / turn-level credit
3. Hierarchical / turn-level credit + RLSD action-token refinement

These arm definitions are PROVISIONAL in this task.

Do NOT freeze primary/secondary comparisons, direct-RLSD ablations, base-model evaluation, critic usage, teacher usage, or final training budget without a later Supervisor decision.

---

## 2. Endless interaction reference

Use the project-pinned Endless upstream revision already recorded by the project.

The meeting handoff identifies the upstream Qwen3 configuration as using:

- generator max_turns = 16
- environment endless max_turns = 16
- per-turn max_generate_length = 2048

Treat 16 turns as the candidate official interaction envelope, NOT as an automatically adopted full training configuration.

Do not copy upstream model initialization, advantage estimator, optimizer, or other training settings into this project unless separately justified and frozen.

H=4 is no longer a candidate formal screening horizon.

A later DEV-only H8-vs-H16 calibration may be proposed, but is NOT authorized by this task.

---

## 3. Preserve historical method and evidence assets

The following are research assets and MUST be preserved:

- RLSD, Hindsight, and Hierarchical implementations;
- episode/trajectory -> turn -> token formulas and code;
- action-token masks;
- teacher/token-ID alignment logic;
- provenance and regression tests;
- positive-control, runtime-repair, and verifier-isolation evidence;
- protocol files, manifests, config hashes, SIF hashes, metrics, analysis scripts;
- Formal v1, Task14, and Task16 result reports;
- historical failure and invalidation ledgers.

Until the new experiment is complete, also preserve:

- original Qwen3-8B base model artifacts required by the project;
- SIF/runtime artifacts needed by new train/blind tasks;
- Task16 final model;
- canonical final exports needed to reproduce Formal v1 / Task14;
- Endless source and the repaired runtime relay.

No deletion is authorized in this task.

---

## 4. Historical results and contamination boundary

The previous 144 Formal-v2.2 Qwen screening outcomes remain invalid:

`INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`

They MUST NOT be:

- revived;
- overwritten as valid evidence;
- used as formal difficulty evidence;
- used to choose a new formal task because of its old reward.

The remaining 624 old screening rows MUST NOT be resumed.

Historical task identities are not automatically deleted from all future use, but any task previously exposed to Qwen / DEV / training / blind evaluation must be explicitly marked in a contamination ledger.

Previously exposed tasks MUST NOT enter the new clean blind evaluation set.

Old exposed tasks may only be considered for DEV diagnostics or training candidates if a later protocol explicitly permits them. Their old outcomes remain invalid.

---

## 5. Build a task provenance / contamination ledger

Create a deterministic ledger over every currently available candidate task.

At minimum record:

- task_id
- source/upstream revision
- task/source hash when available
- SIF/runtime artifact identity and hash when available
- runtime qualification status
- historical Formal-v1 exposure
- historical Task14 exposure
- historical Task16 exposure
- historical DEV exposure
- historical Qwen screening exposure
- historical training exposure
- historical blind/eval exposure
- membership in the invalidated 144 rows
- membership in the unresumed 624 rows
- eligible_for_new_dev
- eligible_for_new_train
- eligible_for_new_blind
- reason for each eligibility decision

Do not infer eligibility from filenames alone when stronger manifest/evidence exists.

Produce machine-readable and human-readable forms.

---

## 6. Rebuild the clean split protocol

The intended order for the new experiment is:

official/pinned Endless task universe
-> remove or label historical contamination
-> model-free runtime qualification
-> freeze DEV-only calibration tasks
-> freeze clean blind-eval tasks BEFORE any new Qwen difficulty screening
-> remaining eligible candidates become training-screen candidates
-> repaired relay-backed Qwen difficulty screening
-> select mixed-signal training pool by a preregistered rule
-> freeze immutable train/eval manifests
-> only then authorize formal training

The blind task identities must be frozen before any model-based difficulty screening of those identities.

No new blind task may be selected using Qwen reward outcomes.

---

## 7. Difficulty-screening rule — proposal only

Do NOT run screening in this task.

Prepare analyses needed to let the Supervisor freeze a rule before outcomes are observed.

Current meeting proposal to evaluate is based on 8 rollout slots per task:

- 0/8: floor
- 1/8: hard reserve
- 2..6/8: core mixed-signal candidate
- 7..8/8: near-ceiling / easy

The prior handoff also mentioned 1..6/8 as a broader candidate range.

Do not decide between these after seeing formal screening outcomes.

Document the tradeoff and recommend a preregistration choice using only historical/DEV evidence, not new formal outcomes.

---

## 8. H8-vs-H16 DEV calibration — design only

Prepare, but DO NOT execute, a paired DEV-only H8-vs-H16 calibration protocol.

Requirements:

- use already-exposed DEV-only tasks, permanently excluded from future clean formal train/eval;
- same Qwen3-8B initialization;
- same task identities;
- same seeds;
- same prompt/action contract;
- same sampling;
- same verifier/reward path;
- same repaired relay-backed runtime;
- only horizon differs.

The proposed calibration must report at least:

- success rate;
- task-level successes / rollout slots;
- horizon-hit fraction;
- done-before-horizon fraction;
- unfinished-at-limit / final action type;
- success-turn distribution;
- parser validity / parser-invalid turn rate;
- timeout and lifecycle failures;
- input/context truncation where measurable;
- generated tokens;
- wall-clock/resource cost.

The goal is to determine whether H16 materially reduces artificial truncation while preserving a healthy mixed-reward regime.

No model calls are authorized by this protocol-rebuild task.

---

## 9. Future controlled training contract — draft only

Prepare a draft immutable experiment manifest in which all formal arms share:

- same Qwen3-8B initialization and hash;
- same training task manifest;
- same independent evaluation manifest;
- same horizon;
- same sampling configuration;
- same rollout count;
- same seed set;
- same optimizer/update budget;
- same reward/verifier path;
- same runtime/SIF/relay versions;
- same checkpoint policy;
- same evaluation schedule and model-selection rule.

The intended changed factor is credit assignment method.

If a method intrinsically requires an additional teacher forward or related method-specific computation, record that explicitly rather than silently treating it as equal compute.

No formal method matrix is frozen by this task.

---

## 10. Read-only storage audit

In parallel with protocol reconstruction, perform a READ-ONLY server storage inventory.

Start from historical storage evidence where useful, but verify current reality.

Classify artifacts into:

- MUST KEEP
- KEEP UNTIL NEW EXPERIMENT COMPLETE
- CANDIDATE FOR LATER CLEANUP

Likely cleanup candidates may include optimizer/trainer intermediate checkpoints, superseded checkpoints, failed/invalid full weights, duplicate exports, temporary Docker/BuildKit/Ray/vLLM caches, duplicate SIF/tar artifacts with preserved hashes, and oversized raw trajectory duplicates.

Do not delete anything.

Return a proposed deletion manifest with sizes, dependencies, and rationale. Deletion requires a separate Supervisor authorization.

---

## 11. Forbidden in this task

- running H4/H8;
- running H8/H16;
- resuming the old 624 screening rows;
- reviving the old 144 outcomes;
- any new Qwen formal difficulty screening;
- any blind-task model call;
- GRPO training;
- Hindsight training;
- Hierarchical training;
- optimizer updates;
- critic calls;
- teacher forwards;
- privileged-guideline use;
- formal evaluation;
- deleting checkpoints, models, caches, SIFs, trajectories, or other artifacts;
- changing system/global runtime state.

---

## 12. Required deliverables

Create and commit/push:

1. a human-readable protocol/status report;
2. a machine-readable task contamination/provenance ledger;
3. proposed DEV-only task manifest;
4. proposed clean blind-eval manifest;
5. proposed training-screen candidate manifest;
6. a draft H8-vs-H16 DEV calibration protocol;
7. a draft controlled-training manifest for the candidate credit-method arms;
8. a read-only storage inventory and proposed retain/delete manifest;
9. an unresolved-decisions section requiring Supervisor approval.

Every proposed manifest must include deterministic selection logic and hashes where available.

Then STOP.

No model rollout or training is authorized until the Supervisor reviews these deliverables and writes a new CURRENT_TASK.
