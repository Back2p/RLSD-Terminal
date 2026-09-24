# Formal v2.3 — End-to-End Controlled Training Experiment Protocol

Date: 2026-09-24
Status: PROSPECTIVELY FROZEN BEFORE FORMAL TRAINING

## 0. Research question

Under the same Endless task pool, same Qwen3-8B initialization, same rollout
budget, same training schedule, same paired random seeds, and same evaluation
set, does finer-grained credit assignment improve terminal-agent performance?

The controlled progression is:

trajectory/outcome credit
-> turn credit
-> token credit

The only intended method-level difference is the credit-assignment mechanism.

---

## 1. Experimental arms

Final report contains FIVE conditions.

### BASE

- original frozen Qwen3-8B;
- zero optimizer updates;
- no training;
- evaluated on the exact same blind protocol as trained checkpoints.

### GRPO

- standard trajectory/outcome-level GRPO advantage;
- no hindsight turn redistribution;
- no RLSD teacher-token reweighting.

### PURE_RLSD

- start from the same GRPO episode/trajectory advantage as GRPO;
- no Hindsight turn credit;
- apply the project-owned RLSD action-token reweighting from
  `terminal_rlsd.advantages.build_terminal_rlsd_advantages`;
- teacher evidence is computed on the exact sampled student response token IDs;
- observations/non-action tokens receive no actor credit;
- prospective default coefficients:
  - lambda = 0.5
  - token clip = 0.2
- no hindsight critic.

### HINDSIGHT

- start from the same GRPO episode advantage;
- post-hoc Hindsight critic redistributes credit over environment turns;
- use the already-validated outcome-preserving transform:
  - beta = 0.5
  - turn criticality clip = 1.0
  - eps = 1e-6
- no RLSD token reweighting.

### HINDSIGHT_RLSD

- first compute the same Hindsight turn advantage as HINDSIGHT;
- then apply RLSD token refinement within action spans using
  `build_hierarchical_terminal_rlsd_advantages`;
- sign source = A_turn;
- coefficients:
  - beta = 0.5
  - turn clip = 1.0
  - lambda = 0.5
  - token clip = 0.2
  - eps = 1e-6;
- observation tokens remain zero-credit/non-loss positions.

This condition is the formal hierarchical method.

No arm may receive a different train set, task schedule, trajectory budget,
optimizer budget, or evaluation set.

---

## 2. Paired training seeds

Freeze exactly THREE formal training seeds:

`[17, 41, 73]`

These are shared across ALL four trainable methods.

Thus the 12 formal training runs are:

- GRPO: 17, 41, 73
- PURE_RLSD: 17, 41, 73
- HINDSIGHT: 17, 41, 73
- HINDSIGHT_RLSD: 17, 41, 73

The purpose is paired comparison, not independent arbitrary seeds.

For a given seed, keep identical wherever applicable:

- initial model weights;
- train-task order;
- task-per-update schedule;
- rollout seeds/random schedule;
- generation config;
- optimizer config;
- checkpoint/export policy.

Method comparison is therefore paired by training seed.

Do not replace a failed/poor-performing seed based on outcome.

---

## 3. Candidate training-pool sizes

After diversity-aware screening completes, construct deterministic balanced
CORE_MIXED subsets where possible:

`N in {32, 40, 48, 56, 64}`

All candidate N subsets must:

- contain CORE_MIXED only;
- use deterministic global-screen-rank tie-breaking;
- maximize native-family representation under the already-frozen taxonomy;
- contain >=6 native families if the available full CORE_MIXED pool permits;
- contain >=3 tasks for every family counted toward that six-family gate;
- have no primary family >40%;
- be nested if deterministic rules allow without violating balance
  (32 subset of 40, 40 subset of 48, etc.).

Do not use HARD_RESERVE merely to inflate N.

If Protocol-109 screening terminates without an admissible N=32 subset, formal
training remains blocked.

---

## 4. DEV-only timing benchmark before formal training

After screening and candidate subset construction, run engineering-only
benchmarking on permanently exposed DEV tasks.

Select four DEV tasks prospectively to span the maximum available frozen
families. Do not use blind tasks.

Benchmark the five conditions:

- BASE inference throughput;
- GRPO: exactly 1 optimizer update;
- PURE_RLSD: exactly 1 optimizer update;
- HINDSIGHT: exactly 1 optimizer update;
- HINDSIGHT_RLSD: exactly 1 optimizer update.

For each trainable arm:

- H8;
- 4 DEV tasks;
- 4 rollouts/task;
- 16 trajectories total;
- same intended optimizer/runtime config as formal training;
- exact Qwen3-8B initialization;
- no scientific claim from benchmark rewards.

Measure:

- rollout wall time;
- Hindsight critic time where applicable;
- RLSD teacher-forward time where applicable;
- optimizer/update wall time;
- export time;
- peak GPU memory;
- temporary and persistent disk growth;
- resumable-checkpoint size;
- compact final-export size;
- cleanup-reclaimable bytes.

The benchmark must also validate that PURE_RLSD is a real distinct arm and not
an accidental alias of GRPO or HINDSIGHT_RLSD.

---

## 5. Formal training schedule

For candidate training-pool size N:

- tasks/update = 4;
- rollouts/task/update = 4;
- 16 trajectories/update;
- deterministic type-balanced round-robin task schedule;
- each task appears exactly 3 times per formal training seed.

Therefore:

`updates_per_run = 3 * ceil(N / 4)`

For allowed N:

| N | updates/run | nominal trajectories/run | 12 trained runs total |
|---|---:|---:|---:|
| 32 | 24 | 384 | 4,608 |
| 40 | 30 | 480 | 5,760 |
| 48 | 36 | 576 | 6,912 |
| 56 | 42 | 672 | 8,064 |
| 64 | 48 | 768 | 9,216 |

All four trainable methods use the exact same schedule shape.

No method gets more trajectories/updates/tasks.

---

## 6. Automatic N selection from measured runtime

Use DEV benchmark measurements to project end-to-end wall clock for every
available N in 32/40/48/56/64.

Projection must include:

- 12 formal trained runs;
- method-specific Hindsight/teacher overhead;
- model export/loadability checks;
- final blind evaluation of BASE and 12 trained checkpoints;
- checkpoint/storage overhead;
- 20% contingency.

Primary budget:

`projected total wall clock <= 72 hours`

Select the LARGEST available N satisfying <=72h.

If no N>=32 satisfies <=72h, select the largest N satisfying:

`<=96 hours`

If N=32 exceeds 96h:

`FORMAL_MAIN_EXPERIMENT_TIME_BUDGET_BLOCKED`

STOP.

Do NOT reduce:

- 3 training seeds;
- 4 requested trainable methods;
- paired design;

merely to force the experiment under the budget.

This makes task count the expandable dimension after statistical replication is
protected.

---

## 7. Formal training implementation gate

Before optimizer update #1:

### Common-equivalence gate

For all four trainable arms freeze/verify equality of:

- exact Qwen3-8B source initialization;
- tokenizer;
- H8 environment semantics;
- generation budget/context/sampling;
- train task manifest;
- train schedule/order;
- training seeds;
- rollout seed derivation;
- optimizer hyperparameters;
- learning rate;
- batch/update sizes;
- epochs/coverage;
- KL/reference settings;
- gradient clipping;
- export/checkpoint policy.

### Method-specific gate

Verify by zero-update or one-update model-free/DEV mechanism diagnostics:

GRPO:
- no Hindsight critic;
- no privileged teacher token transform.

PURE_RLSD:
- no Hindsight turn redistribution;
- teacher target IDs equal student response IDs;
- only action tokens transformed;
- nontrivial token reweighting occurs.

HINDSIGHT:
- Hindsight critic is post-hoc after rollout;
- valid turn variation occurs;
- no teacher-token transform.

HINDSIGHT_RLSD:
- Hindsight turn variation occurs;
- RLSD token variation occurs;
- sign source is A_turn;
- teacher target IDs equal sampled response IDs;
- observations receive zero credit.

If a method cannot be shown to be scientifically distinct:

`FORMAL_METHOD_IMPLEMENTATION_GATE_BLOCKED`

STOP before formal training.

---

## 8. Run ordering and pairing

To reduce time-drift/resource confounding, use a deterministic interleaved run
order by seed:

Seed 17:
1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

Seed 41:
5. GRPO
6. PURE_RLSD
7. HINDSIGHT
8. HINDSIGHT_RLSD

Seed 73:
9. GRPO
10. PURE_RLSD
11. HINDSIGHT
12. HINDSIGHT_RLSD

If engineering evidence shows one arm requires a different resource-lifecycle
sequence (e.g. sequential student/critic/teacher loading), preserve scientific
budgets and document runtime-only differences.

Do not change ordering based on interim performance.

---

## 9. Checkpoint/storage policy

During each active run retain:

- current resumable checkpoint only;
- compact metrics;
- compact provenance;
- raw trajectory/reward evidence needed for audit.

After a newer resumable checkpoint is verified:

- older superseded optimizer/FSDP checkpoint state may be deleted under an
  append-only deletion ledger.

At successful run completion retain:

- one semantic final export;
- exact config/hash;
- final training metrics;
- mechanism diagnostics;
- compact provenance.

After independent final-export loadability PASS, superseded optimizer/FSDP
scratch may be reclaimed.

Before starting each formal run:

- record free bytes;
- estimate remaining worst-case storage;
- require >=25% storage safety margin.

Do not touch fourway automatically.

---

## 10. Blind evaluation protocol

Use only the already-frozen blind PRIMARY 16 tasks for the primary formal
result.

Blind alternate tasks remain untouched unless a pre-registered identity/runtime
replacement condition is triggered.

Freeze evaluation seeds BEFORE the first blind model call:

`[211, 223, 227, 229]`

For each evaluated checkpoint:

- 16 blind-primary tasks;
- 4 eval seeds/task;
- 64 evaluation trajectories/checkpoint;
- H8;
- exact same evaluation environment/parser/verifier semantics;
- optimizer updates = 0 during evaluation;
- no critic/teacher unless they are required solely for the trained policy
  inference path (normally they are not).

Evaluate:

- BASE once;
- GRPO final checkpoints for seeds 17/41/73;
- PURE_RLSD final checkpoints for seeds 17/41/73;
- HINDSIGHT final checkpoints for seeds 17/41/73;
- HINDSIGHT_RLSD final checkpoints for seeds 17/41/73.

Total final checkpoints:

`13`

Nominal primary-blind trajectories:

`13 * 16 * 4 = 832`

No checkpoint selection by intermediate blind outcome.

---

## 11. Primary metrics

### Primary endpoint

Blind task success rate.

For each checkpoint:

- compute success proportion over the frozen 64 primary-blind trajectories;
- also compute per-task success proportion over four eval seeds.

For each trained method:

- report all 3 training-seed checkpoint values;
- report mean and standard deviation across the 3 paired training seeds.

BASE is shown as the untrained reference.

### Paired effect contrasts

Prospectively report:

1. GRPO - BASE
2. PURE_RLSD - GRPO
3. HINDSIGHT - GRPO
4. HINDSIGHT_RLSD - HINDSIGHT
5. HINDSIGHT_RLSD - GRPO
6. PURE_RLSD vs HINDSIGHT_RLSD as a mechanism comparison, without changing
   the primary hierarchy claim.

For trained-vs-trained contrasts, compute paired deltas at seeds 17,41,73.

Do not rank/select methods using training reward.

---

## 12. Final figures to generate

### Figure 1 — Main blind performance

X-axis:

BASE | GRPO | PURE_RLSD | HINDSIGHT | HINDSIGHT_RLSD

Y-axis:

primary blind success rate.

For trained methods:

- show each training-seed point;
- show mean;
- show variability (SD or range; label explicitly).

BASE is a reference point/line.

### Figure 2 — Paired mechanism deltas

Show paired seed-level deltas for:

- PURE_RLSD - GRPO
- HINDSIGHT - GRPO
- HINDSIGHT_RLSD - HINDSIGHT
- HINDSIGHT_RLSD - GRPO

This figure is the primary credit-assignment mechanism decomposition.

### Figure 3 — Task-family generalization

Using frozen blind-task family labels, show method performance by family where
sample size is adequate.

Always report the number of blind tasks/trajectories per family.

Do not over-interpret a family with very small n.

### Supporting table

Include:

- method;
- seed;
- final blind success;
- training trajectories;
- optimizer updates;
- wall time;
- teacher calls;
- Hindsight critic calls;
- peak disk/GPU;
- mechanism validity diagnostics.

---

## 13. External Terminal-Bench mini sanity check

After the internal blind result is sealed, execute the separately frozen
Terminal-Bench mini protocol.

Before execution:

- verify the then-current stable Terminal-Bench release;
- freeze a fixed 10-task cross-domain subset;
- validate tasks/reference first;
- freeze hashes/versions before trained-model outcomes.

Evaluate BASE and all 12 trained final checkpoints on the same 10 tasks if
runtime permits.

This is an external-generalization sanity check, not a leaderboard claim and
not a criterion for selecting the internal winning checkpoint.

---

## 14. Chained execution authority

Because the user has requested urgent end-to-end execution, Codex may proceed
without waiting for a Supervisor round-trip BETWEEN healthy gates.

Required order:

1. complete current Batch-1 pre-Qwen GitHub freeze;
2. run Batch-1 H8 screening;
3. continue deterministic +32 screening batches under Protocol 118 until
   Protocol-109 success or cap;
4. freeze full CORE_MIXED pool and candidate balanced N subsets;
5. run DEV five-condition timing/mechanism benchmark;
6. select largest feasible N under Section 6;
7. create/commit/push the exact formal training manifest/configs;
8. verify Section-7 method-equivalence/mechanism gates;
9. run the 12 formal training runs;
10. independently validate each final export;
11. run frozen primary-blind evaluation for BASE + 12 trained checkpoints;
12. generate final metrics/figures/tables;
13. STOP before Terminal-Bench unless its fixed mini manifest/version has been
    prospectively frozen; once frozen and reference-validated, run it.

Codex MUST stop for Supervisor/user review if ANY of these occur:

- scientific identity/hash mismatch;
- blind contamination/exposure before formal eval;
- method implementation not distinct/valid;
- N=32 projected >96h;
- storage safety gate failure;
- repeated unresolved infrastructure failure;
- new protocol choice would depend on observed formal training/blind outcomes.

Healthy deterministic progression does not require additional approval.

---

## 15. Final deliverables

At minimum:

1. final screening result and full CORE_MIXED pool;
2. candidate balanced subsets N=32/40/48/56/64 where available;
3. DEV runtime benchmark result;
4. selected-N decision with 72h/96h projection;
5. exact formal training manifest;
6. 12 run configs and hashes;
7. run/evidence ledger;
8. 12 final export identities/loadability checks;
9. frozen blind-eval manifest;
10. blind evaluation results;
11. Figure 1 main blind performance;
12. Figure 2 paired mechanism deltas;
13. Figure 3 task-family generalization;
14. supporting quantitative table;
15. final scientific report distinguishing:
    - evidence;
    - engineering/runtime facts;
    - interpretation;
    - limitations.

