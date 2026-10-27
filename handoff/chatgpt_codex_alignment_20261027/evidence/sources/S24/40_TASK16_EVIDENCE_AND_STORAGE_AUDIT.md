# Task16 Evidence and Storage Audit

Audit status: `PASS_WITH_RECONCILIATION_NOTE`

Scope: evidence archive and read-only storage audit only. No training, reward
rollout, blind re-evaluation, or server deletion was performed in this task.

## 1. Executive summary

Task16 is complete and auditable at the result level:

- final Git commit: `08019a648da22f7e6523633754e5309bca2410ee`
- 6/6 training runs reached exactly five optimizer updates;
- 6/6 independent final-export loadability smokes passed;
- 144/144 blind evaluation trajectories completed;
- GRPO: `37.50%`;
- Hindsight-turn: `43.75%`;
- Hierarchical: `47.92%`;
- Hierarchical − Hindsight: `+4.17 pp`;
- frozen analyzer decision: `PROMOTE_HIERARCHICAL`;
- formal-v2 claim: `NO`.

The small, non-weight evidence needed to audit these numbers is now archived
under `docs/evidence/task16/final/` and committed with this report. The six
Qwen3-8B final exports, raw provenance, raw training logs, and verifier
environments remain server-only by design.

One reproducibility debt is preserved explicitly: every server-side
`update_final_metadata.json` records `loadability_smoke_status=NOT_RUN`, while
the separate canonical independent loadability evidence records `PASS` for all
six exports. The independent evidence is the actual gate used before blind
evaluation; neither field was rewritten during this audit.

## 2. Evidence completeness and cross-checks

The following were read from server files rather than inferred only from the
published report:

| Check | Result |
|---|---|
| Semantic final exports | 6/6 `runs/*/exports/update_5_final` exist |
| Optimizer update count | 6/6 metadata files report `completed_optimizer_updates=5` and `policy_update_steps=5` |
| Independent loadability | 6/6 PASS; real model/tokenizer load, logits shape, and one generated token recorded |
| Evaluation result files | 6 JSON files exist; each has 24 rows, totaling 144 trajectories |
| Evaluation isolation | all six files have `optimizer_updates=0`, `critic_used=false`, `oracle_used=false` |
| Blind task identity | six IDs match the frozen blind-stage manifest |
| Training task identity | four IDs match the recovered/frozen training-pool manifest |
| Analyzer | canonical output exists; SHA256 `b443bf774f07084f4a5c6e26879c8c14231d664c60589a485967acacd869afaa` |
| Recovery ledger | raw path/hash retained; normalized 25-record copy archived |

The evidence supports the Task16 report numbers, including future audit of
`47.92%`, `43.75%`, and `37.50%`. It does not by itself make a formal-v2
generalization claim; the experiment remains a two-seed gating pilot.

## 3. GitHub evidence archive

Newly archived small files include:

- `final/task16_final_summary.json`
- `final/final_export_manifest.json`
- `final/evaluation_manifest.json` and the six exact evaluation JSON files
- `final/training_mechanism_summary.json`
- `final/task_and_protocol_manifest.json`
- `final/storage_snapshot.json`
- `final/final_export_metadata/` with six exact server metadata files
- `final/loadability/` with six exact server loadability records
- `final/engineering_recovery_ledger.normalized_20260917.jsonl`
- `final/task16_analyzer_output.json`
- server copies of the frozen pool, identity, and blind-stage manifests

Already present GitHub evidence includes the Task16 protocol/amendments,
training schedule, teacher guidelines, resolved-config hashes, training-pool
provenance, final loadability gate note, and Task16 result report.

## 4. Evidence still server-only

If the server disappeared tomorrow, GitHub could recover the code, protocol,
task identities and hashes, analyzer output, evaluation JSON, loadability
records, compact training diagnostics, and recovery ledger. It could not
recover the following without the server or another backup:

- six canonical Qwen3-8B `update_5_final` weight trees;
- the original Qwen3-8B initialization at
  `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`;
- raw per-trajectory provenance (`metrics/provenance.jsonl`);
- raw training logs and full task/container SIF environments;
- raw generated candidate/build artifacts.

Therefore the archive is sufficient for the reported numeric result and its
hash-level audit trail, but not a standalone full replay bundle.

## 5. Current disk status

The audit was read-only on `lh4090-node031` and scoped to `/mnt/data/ywj`.

| Scope | Bytes | Decimal | Binary |
|---|---:|---:|---:|
| `/mnt/data` total | 3,927,413,760,000 | 3,927.414 GB | 3,657.3 GiB |
| `/mnt/data` used | 3,317,970,153,472 | 3,317.970 GB | 3,090.7 GiB |
| `/mnt/data` free | 409,865,412,608 | 409.865 GB | 381.717 GiB |
| `/mnt/data/ywj` | 2,971,453,886,464 | 2,971.454 GB | 2,767.382 GiB |
| Task16 root | 208,537,944,064 | 208.538 GB | 194.216 GiB |

The largest relevant YWJ trees are `rlsd_reproduction_20260907` (1,820.603
GB), `formal_poc_v1` (329.491 GB), `turn_credit_pilot_v1` (329.704 GB),
Task16 (208.538 GB), and `models` (124.931 GB). This is why the filesystem
looks large but still has only about 410 GB free: the shared 3.927 TB volume
is already at 90% utilization.

## 6. Task16 disk breakdown

| Component | Bytes | Decimal | Binary | Interpretation |
|---|---:|---:|---:|---|
| Six final exports | 196,673,435,856 | 196.673 GB | 183.166 GiB | Dominant cost; six 7-shard Qwen3-8B exports |
| All generation artifacts | 11,807,858,688 | 11.808 GB | 10.997 GiB | Mostly candidate SIFs |
| Selected training + blind environments | 2,096,697,344 | 2.097 GB | 1.953 GiB | Keep for verifier/evaluation replay |
| Unselected candidate directories | 9,705,336,832 | 9.705 GB | 9.039 GiB | Candidate for later approved cleanup |
| Raw metrics/provenance | 18,398,098 | 0.018 GB | 0.017 GiB | Keep server-side; compact summary archived |
| Raw logs | 3,665,832 | 0.004 GB | 0.003 GiB | Keep server-side; SHA256 archived |
| Runtime directory | 4,792,320 | 0.005 GB | 0.004 GiB | Ledger and small runtime evidence |
| Audited cache/tmp scratch | 741,376 | 0.001 GB | <0.001 GiB | Rebuildable, not deleted |

The six final exports average `32,778,905,976` bytes (`32.779 GB`,
`30.525 GiB`) each. Evaluation views are pointer/symlink-style views rather
than six additional materialized model copies; their disk usage is included
only as metadata in the small evaluation directory.

## 7. KEEP / ARCHIVE / SAFE_TO_DELETE plan

| Asset | Recommendation | Rationale |
|---|---|---|
| Six canonical `update_5_final` trees | `KEEP_SERVER` | Primary trained artifacts and not reproducible from GitHub metadata |
| Original Qwen3-8B | `KEEP_SERVER` | Required initialization for replay |
| Four training and six blind task environments | `KEEP_SERVER` | Required verifier/evaluation inputs |
| Protocol, configs, manifests, hashes, analyzer, evaluation JSON | `ARCHIVE_GITHUB` | Small and now committed |
| Raw provenance and training logs | `KEEP_SERVER` | Detailed mechanism/runtime audit; compact hashes are archived |
| Unselected generated candidate directories, 9,705,336,832 bytes | `SAFE_TO_DELETE_AFTER_APPROVAL` | Not used by the frozen four training or six blind tasks |
| Rebuildable Task16 runtime/cache/tmp subset, 5,533,696 bytes | `SAFE_TO_DELETE_AFTER_APPROVAL` | Only after process check and ledger retention |
| Historical superseded `global_step_6` exports | Already removed historically | This audit did not remove them; current canonical exports remain |

No `SAFE_TO_DELETE_AFTER_APPROVAL` item was deleted in this task. The
unselected-candidate estimate retains all four training task directories and
all six blind-task directories.

## 8. Formal-v2 storage scenarios

This is resource planning only; it does not freeze a scientific protocol.
The measured final-export average is used directly. The post-run tree shows at
most about 20.4 MB of retained non-final scratch, but that is not an in-flight
peak measurement because superseded state was cleaned during Task16. For safe
planning I retain the Task16 conservative reserve of 8 GB single-run scratch
and 4 GB evaluation/log scratch, plus the measured 2.097 GB task/container
reserve and a 40 GB free-space safety headroom.

| Scenario | Final weights | Planning reserve | Recommended minimum free before start | Current free margin |
|---|---:|---:|---:|---:|
| A: 3 arms × 3 seeds | 295.010 GB | 54.097 GB | 349.107 GB / 325.131 GiB | +60.759 GB |
| B: 3 arms × 5 seeds | 491.684 GB | 54.097 GB | 545.780 GB / 508.298 GiB | −135.915 GB |
| C: Hindsight + Hierarchical × 5 seeds | 327.789 GB | 54.097 GB | 381.886 GB / 355.659 GiB | +27.980 GB |

With only the current free space, A is comfortable on paper and C is
possible but tight; B should not start. After an approved reclaim of the
unselected candidate pool, free space would be about `419.571 GB`, improving
the C margin but not making B safe.

An additional 500 GB would make all three scenarios feasible with substantial
headroom, including B. An additional 1 TB would provide room for duplicated
exports, longer pilots, or less aggressive checkpoint retention. I recommend
requesting **at least 500 GB of additional project quota**, and 1 TB if the
lab can provide it without cost or delay.

The recommended permanent Task16 server footprint is approximately 215.2 GB:
six final exports, the ten required task environments, the original Qwen3-8B
input, raw compact logs/metrics, and audit metadata. This excludes unselected
candidate pools and rebuildable scratch.

## 9. Risks and missing evidence

1. The six export metadata files say `loadability_smoke_status=NOT_RUN`, which
   conflicts with the separate six-file independent PASS evidence. The actual
   loader/forward/generation records are archived and are the evidence used
   by the evaluation gate; future runs should update this field at export
   time or remove the duplicate status field.
2. Full model shards, raw provenance, logs, and SIFs are not in GitHub. Their
   server paths and hashes are recorded, but a separate backup would be needed
   for disaster recovery.
3. The raw engineering ledger had malformed appended line boundaries; the raw
   file is preserved by path/hash and the validated 25-record normalized copy
   is archived.
4. Formal-v2 scenario scratch uses a conservative planning reserve because
   true in-flight peak disk was not captured as a dedicated metric.

## 10. Exact next action

Supervisor review should happen before any cleanup. If approved, delete only
the exact unselected candidate directories listed by the server-side pool
manifest and re-run a read-only `df`/ownership/process check first. Keep all
canonical exports, original model, selected/blind environments, raw evidence
needed for the result audit, and frozen protocol files.

Files actually deleted in this audit: **NONE**.

Training or evaluation started in this audit: **NO**.
