#!/usr/bin/env python3
"""Post-hoc, read-only diagnosis for the completed formal Terminal-RLSD PoC.

This script consumes only existing Task 11 metrics, compact RLSD evidence,
restart ledgers, oracle guidelines, and frozen held-out aggregate results. It
does not load a model, create a rollout, or perform an optimizer update.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import fmean, median
from typing import Any, Iterable


SEEDS = (11, 23, 37, 53, 71)
EVIDENCE_FIELDS = (
    "raw_A",
    "student_logp",
    "teacher_logp",
    "delta",
    "weight",
    "clipped_weight",
    "A_hat",
    "loss_mask",
)
DIAG_FIELDS = (
    "delta_mean",
    "delta_abs_mean",
    "weight_mean",
    "clip_low_ratio",
    "clip_high_ratio",
    "reweighted_adv_mean",
    "reweighted_adv_abs_mean",
    "action_token_ratio",
    "missing_oracle_ratio",
    "teacher_forward_time",
)
HARDER = {
    "task_000000_0acea65f",
    "task_000000_285a29d3",
    "task_000000_090b53a5",
    "task_000000_188c3217",
}
BOUNDARY = {"task_000000_283f8836", "task_000000_511e8746"}
EASIER = {"task_000000_325e2f23", "task_000000_3bda8695"}
STEP_RE = re.compile(r"_step_(\d+)_")


def mean(values: Iterable[float]) -> float | None:
    values = list(values)
    return fmean(values) if values else None


def quantiles(values: Iterable[float]) -> dict[str, float | None]:
    values = sorted(float(value) for value in values if math.isfinite(float(value)))
    if not values:
        return {"min": None, "p01": None, "p05": None, "p25": None, "p50": None, "p75": None, "p95": None, "p99": None, "max": None}

    def at(frac: float) -> float:
        return values[min(len(values) - 1, int(frac * (len(values) - 1)))]

    return {
        "min": values[0],
        "p01": at(0.01),
        "p05": at(0.05),
        "p25": at(0.25),
        "p50": at(0.50),
        "p75": at(0.75),
        "p95": at(0.95),
        "p99": at(0.99),
        "max": values[-1],
    }


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def evidence_records(evidence_dir: Path) -> tuple[list[dict[str, Any]], dict[str, int], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    nonfinite: dict[str, int] = {field: 0 for field in EVIDENCE_FIELDS}
    file_rows: list[dict[str, Any]] = []
    for path in sorted(evidence_dir.glob("terminal_rlsd_evidence_step_*.json")):
        payload = read_json(path)
        lengths = {len(payload.get(field, [])) for field in EVIDENCE_FIELDS}
        if len(lengths) != 1:
            raise ValueError(f"inconsistent evidence lengths: {path}")
        step_match = STEP_RE.search(path.name)
        if not step_match:
            raise ValueError(f"cannot parse update step: {path.name}")
        step = int(step_match.group(1))
        length = next(iter(lengths))
        for index in range(length):
            row: dict[str, Any] = {"step": step, "file": path.name}
            for field in EVIDENCE_FIELDS:
                value = float(payload[field][index])
                if not math.isfinite(value):
                    nonfinite[field] += 1
                row[field] = value
            raw_a = row["raw_A"]
            effective = 0.5 + 0.5 * row["clipped_weight"]
            row["effective_reweight"] = effective
            row["A_hat_minus_A"] = row["A_hat"] - raw_a
            row["nonzero_advantage"] = abs(raw_a) > 1e-9
            row["changed_nonzero_advantage"] = row["nonzero_advantage"] and abs(row["A_hat_minus_A"]) > 1e-8
            row["clip_low"] = row["weight"] < 0.8
            row["clip_high"] = row["weight"] > 1.2
            row["positive_advantage"] = raw_a > 1e-9
            row["negative_advantage"] = raw_a < -1e-9
            records.append(row)
        file_rows.append(
            {
                "file": path.name,
                "step": step,
                "tokens": length,
                "row_ids": sorted(set(int(value) for value in payload.get("rows", []))),
                "column_min": min(payload.get("cols", [None])),
                "column_max": max(payload.get("cols", [None])),
                "loss_mask_all_one": all(float(v) == 1.0 for v in payload["loss_mask"]),
            }
        )
    return records, nonfinite, file_rows


def summarize_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    if not records:
        return {"tokens": 0}

    def vals(field: str) -> list[float]:
        return [float(row[field]) for row in records if finite(row[field])]

    nonzero = [row for row in records if row["nonzero_advantage"]]
    return {
        "tokens": len(records),
        "delta_mean": mean(vals("delta")),
        "delta_abs_mean": mean(abs(value) for value in vals("delta")),
        "raw_weight_mean": mean(vals("weight")),
        "raw_weight_quantiles": quantiles(vals("weight")),
        "effective_reweight_mean": mean(vals("effective_reweight")),
        "effective_reweight_quantiles": quantiles(vals("effective_reweight")),
        "A_hat_minus_A_mean": mean(vals("A_hat_minus_A")),
        "A_hat_minus_A_abs_mean": mean(abs(value) for value in vals("A_hat_minus_A")),
        "A_hat_minus_A_abs_quantiles": quantiles(abs(value) for value in vals("A_hat_minus_A")),
        "clip_low_ratio": sum(row["clip_low"] for row in records) / len(records),
        "clip_high_ratio": sum(row["clip_high"] for row in records) / len(records),
        "nonzero_advantage_fraction": len(nonzero) / len(records),
        "changed_nonzero_advantage_fraction": (
            sum(row["changed_nonzero_advantage"] for row in nonzero) / len(nonzero) if nonzero else None
        ),
        "action_token_fraction": mean(vals("loss_mask")),
        "raw_advantage_abs_quantiles": quantiles(abs(value) for value in vals("raw_A")),
    }


def metric_summary(metrics: dict[str, Any]) -> dict[str, Any]:
    updates = metrics["training_updates"]
    diagnostics = metrics.get("rlsd_diagnostics", {})
    result: dict[str, Any] = {
        "updates": len(updates),
        "full_batch_means": {},
        "full_batch_medians": {},
        "teacher_forward_time_total_s": sum(float(value) for value in diagnostics.get("terminal_rlsd/teacher_forward_time", [])),
        "training_wall_clock_s": metrics.get("wall_clock_s"),
        "homogeneous_group_fraction": metrics.get("homogeneous_group_fraction"),
        "nonzero_gradient_update_fraction": metrics.get("nonzero_gradient_update_fraction"),
        "peak_gpu_memory_mib": metrics.get("peak_gpu_memory_mib"),
    }
    for field in DIAG_FIELDS:
        key = f"terminal_rlsd/{field}"
        values = [float(value) for value in diagnostics.get(key, []) if finite(value)]
        result["full_batch_means"][field] = mean(values)
        result["full_batch_medians"][field] = median(values) if values else None
    for field in ("raw_grad_norm", "raw_advantage_abs_mean", "raw_advantage_mean", "policy_entropy", "ppo_clip_ratio", "reward", "pass_at_4"):
        values = [float(row[field]) for row in updates if finite(row.get(field))]
        result.setdefault("training_metric_means", {})[field] = mean(values)
        result.setdefault("training_metric_medians", {})[field] = median(values) if values else None
        if field == "raw_grad_norm":
            result["zero_gradient_update_fraction"] = sum(abs(value) <= 1e-12 for value in values) / len(values) if values else None
    return result


def load_restart_events(root: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for path in sorted((root / "restarts").glob("ledger*.jsonl")):
        text = path.read_text(encoding="utf-8", errors="replace").replace(r"\n", "\n")
        for line in text.splitlines():
            if line.strip():
                cleaned = line.strip()
                row = json.loads(cleaned)
                row["ledger"] = path.name
                events.append(row)
    return events


def task_analysis(formal_aggregate: dict[str, Any]) -> dict[str, Any]:
    by_method_seed: dict[tuple[str, int], dict[str, Any]] = {}
    for run in formal_aggregate["runs"]:
        by_method_seed[(run["method"], int(run["seed"]))] = run
    task_ids = sorted(next(iter(by_method_seed.values()))["heldout_tasks"])
    per_task: dict[str, Any] = {}
    for task_id in task_ids:
        deltas = []
        for seed in SEEDS:
            baseline = by_method_seed[("baseline", seed)]["heldout_tasks"][task_id]["success_rate"]
            rlsd = by_method_seed[("rlsd", seed)]["heldout_tasks"][task_id]["success_rate"]
            deltas.append(float(rlsd) - float(baseline))
        per_task[task_id] = {"seed_deltas": deltas, "mean_delta": mean(deltas), "stratum": stratum(task_id)}
    strata = {}
    for name, task_set in (("harder", HARDER), ("boundary", BOUNDARY), ("easier", EASIER)):
        values = [per_task[task_id]["mean_delta"] for task_id in task_set if task_id in per_task]
        strata[name] = {"tasks": sorted(task_set & set(per_task)), "mean_task_delta": mean(values)}
    return {"per_task": per_task, "strata": strata}


def stratum(task_id: str) -> str:
    if task_id in HARDER:
        return "harder"
    if task_id in BOUNDARY:
        return "boundary"
    if task_id in EASIER:
        return "easier"
    return "unknown"


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fields = sorted({key for row in rows for key in row})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    formal_aggregate_path = root / "manifests" / "formal_results_aggregate.json"
    formal_analysis_path = root / "manifests" / "formal_results_analysis.json"
    oracle_path = root / "project" / "data" / "formal_oracle_guidelines.jsonl"
    formal_aggregate = read_json(formal_aggregate_path)
    formal_analysis = read_json(formal_analysis_path)
    oracle_rows = [json.loads(line) for line in oracle_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    seed_reports: dict[str, Any] = {}
    update_rows: list[dict[str, Any]] = []
    evidence_file_rows: list[dict[str, Any]] = []
    evidence_input_hashes: list[str] = []
    for seed in SEEDS:
        metrics_path = root / "rlsd" / f"seed_{seed}" / "metrics" / "training.json"
        evidence_dir = root / "rlsd" / f"seed_{seed}" / "evidence"
        metrics = read_json(metrics_path)
        records, nonfinite, file_rows = evidence_records(evidence_dir)
        seed_metric_summary = metric_summary(metrics)
        aggregate = summarize_records(records)
        by_step: dict[int, list[dict[str, Any]]] = {}
        for row in records:
            by_step.setdefault(int(row["step"]), []).append(row)
        for step, step_records in sorted(by_step.items()):
            row = {"seed": seed, "step": step}
            row.update({f"evidence_{key}": value for key, value in summarize_records(step_records).items() if key not in {"raw_weight_quantiles", "effective_reweight_quantiles", "A_hat_minus_A_abs_quantiles", "raw_advantage_abs_quantiles"}})
            update_rows.append(row)
        for row in file_rows:
            row["seed"] = seed
            evidence_file_rows.append(row)
        for path in sorted(evidence_dir.glob("terminal_rlsd_evidence_step_*.json")):
            evidence_input_hashes.append(f"{path.relative_to(root)}:{sha256(path)}")
        seed_reports[str(seed)] = {
            "metric_summary": seed_metric_summary,
            "evidence_summary": aggregate,
            "evidence_nonfinite_counts": nonfinite,
            "evidence_files": len(file_rows),
            "evidence_tokens": len(records),
            "positive_advantage_evidence": summarize_records([row for row in records if row["positive_advantage"]]),
            "negative_advantage_evidence": summarize_records([row for row in records if row["negative_advantage"]]),
            "evidence_sampling_limitations": {
                "row_ids": sorted({row_id for row in file_rows for row_id in row["row_ids"]}),
                "column_range": [min(row["column_min"] for row in file_rows), max(row["column_max"] for row in file_rows)],
                "all_loss_mask_values_one": all(row["loss_mask_all_one"] for row in file_rows),
                "task_ids_available": False,
                "trajectory_ids_available": False,
                "turn_boundaries_available": False,
            },
        }

    restart_events = load_restart_events(root)
    paired = formal_analysis["paired_differences"]
    baseline_auc = formal_analysis["training_reward_auc"]
    seed_table = []
    for seed in SEEDS:
        metric_summary_for_seed = seed_reports[str(seed)]["metric_summary"]
        evidence_summary = seed_reports[str(seed)]["evidence_summary"]
        seed_table.append(
            {
                "seed": seed,
                "heldout_paired_delta": float(paired[str(seed)]),
                "training_reward_auc_delta": float(baseline_auc[f"rlsd:{seed}"]["reward_auc"] - baseline_auc[f"baseline:{seed}"]["reward_auc"]),
                "final_five_reward_delta": float(baseline_auc[f"rlsd:{seed}"]["final_five_mean_reward"] - baseline_auc[f"baseline:{seed}"]["final_five_mean_reward"]),
                "homogeneous_group_fraction": metric_summary_for_seed["homogeneous_group_fraction"],
                "nonzero_gradient_update_fraction": metric_summary_for_seed["nonzero_gradient_update_fraction"],
                "mean_abs_delta": evidence_summary["delta_abs_mean"],
                "clip_low_ratio": metric_summary_for_seed["full_batch_means"]["clip_low_ratio"],
                "clip_high_ratio": metric_summary_for_seed["full_batch_means"]["clip_high_ratio"],
                "teacher_forward_time_total_s": metric_summary_for_seed["teacher_forward_time_total_s"],
                "restart_events": [event for event in restart_events if int(event.get("seed", -1)) == seed],
            }
        )

    provenance_paths = [formal_aggregate_path, formal_analysis_path, oracle_path]
    provenance_paths += [root / "rlsd" / f"seed_{seed}" / "metrics" / "training.json" for seed in SEEDS]
    provenance = {
        "root": str(root),
        "formal_aggregate_sha256": sha256(formal_aggregate_path),
        "formal_analysis_sha256": sha256(formal_analysis_path),
        "oracle_guidelines_sha256": sha256(oracle_path),
        "metrics_sha256": {str(seed): sha256(root / "rlsd" / f"seed_{seed}" / "metrics" / "training.json") for seed in SEEDS},
        "evidence_file_count": len(evidence_input_hashes),
        "evidence_combined_sha256": hashlib.sha256("\n".join(evidence_input_hashes).encode()).hexdigest(),
        "formal_results_unchanged": True,
    }

    payload = {
        "diagnosis_scope": "post-hoc existing Task 11 artifacts only",
        "new_training_performed": False,
        "new_rollouts_performed": False,
        "formal_results_unchanged": True,
        "provenance": provenance,
        "artifact_availability": {
            "rlsd_metrics": "available for all five seeds and 20 updates",
            "rlsd_compact_evidence": "available for all five seeds; 320 files/seed, 64 token slots/file",
            "training_input_dumps": "available for all five RLSD seeds and 20 updates; no task/trajectory metadata",
            "heldout_task_outcomes": "available through frozen aggregate only",
            "training_task_outcomes_by_task": "unavailable; retained dumps have no task IDs",
            "turn_boundaries_or_action_semantics": "unavailable in compact evidence",
            "success_failed_labels_for_compact_evidence": "unavailable",
        },
        "seed_reports": seed_reports,
        "seed_table": seed_table,
        "task_analysis": task_analysis(formal_aggregate),
        "oracle_audit": {
            "guideline_count": len(oracle_rows),
            "task_ids": sorted(row["task_id"] for row in oracle_rows),
            "teacher_only_all": all(row.get("teacher_only") is True for row in oracle_rows),
            "task_level_guidance_only_in_artifact": True,
        },
        "restart_events": restart_events,
    }
    (output_dir / "posthoc_diagnosis.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(output_dir / "seed_summary.csv", seed_table)
    write_csv(output_dir / "update_evidence_summary.csv", update_rows)
    write_csv(output_dir / "evidence_file_manifest.csv", evidence_file_rows)
    print(json.dumps({"status": "PASS", "seeds": len(SEEDS), "evidence_files": len(evidence_input_hashes), "output": str(output_dir / "posthoc_diagnosis.json")}))


if __name__ == "__main__":
    main()
