#!/usr/bin/env python3
"""Protocol 162 one-shot U10/U20 endpoint router.

This router reuses the already frozen TASK03 evaluator and U5 compatibility
gate helpers. It creates no model in preflight mode and allows exactly one
frozen 40-key endpoint run for update 10 or 20 after committed authorization.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
BASE_MODEL = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
PROTOCOL = ROOT / "compat_recovery_162/Protocol162_TASK03_EXPORT_ARCHITECTURE_COMPAT_RECOVERY.md"
PROTOCOL_SHA256 = "388a2e7924145ed23a7a4975d6ca94b18a1329e3a54326540a2f4092699c595f"
MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
BASE_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
SOURCE_CONFIG_SHA256 = "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"
COMPAT_CONFIG_SHA256 = "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393"
EVALUATOR_SHA256 = "f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476"
ADAPTER_SHA256 = "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051"
OPTIMIZER_CONTRACT_SHA256 = "68de7982aab989cf962dff0f81a04ff1fcc5c96a4589bbe9da91b1a098dd833e"
U5_SUMMARY_SHA256 = "f44eadc6cb6c879b1d77a51015972238080a64a5abd2cf8dc6d81669a8225b79"
U5_DIFF_SHA256 = "495d722ff7c46628faa985b9d0b57d20a51841edd2823024df94154e8cd4cc42"
U5_LOADABILITY_SHA256 = "4595c1b36a47e3474171b429d386f7542afca7881825473405cef134278c7451"

GATE_E_HASHES = {
    10: {
        "original_export_file_hashes_u10.json": "4ac59ebd80bbcf1e690f39f6a07f21640ed0e41bce24feb0ff4e3d6a2d6ff09b",
        "compat_export_file_hashes_u10.json": "f8817582bb96d0c5a96c6dbc275eba8753f89db36a70e0f7f0a50984aa6c43bb",
        "metadata_only_diff_u10.json": "a58d774f7ce1c686c4ec0ef11c82f206b50284276f9ce8fb05db7c04e92087c6",
        "model_free_preflight_u10.json": "d05ada55f0ac231e08d2b45e9951f9fb05574aa51829e98dc2d6e9bd6f8e139d",
    },
    20: {
        "original_export_file_hashes_u20.json": "a348cce723a2ae4b4addc48533eedd2d143d77031669045835fe04adff2ecd03",
        "compat_export_file_hashes_u20.json": "34debc406726bf50914603b2549d9a5b3dc94e2c73bf2652c8561325cfb5e2c0",
        "metadata_only_diff_u20.json": "8db0336e137c61c3e02d2355ed148e3d87b9b7a9b8893f6dba684f2ea97359de",
        "model_free_preflight_u20.json": "5550268aa84ff80069f8b0368fb281482ddeee3a46101cdac5913360d4f9d83b",
    },
}

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task03_compat_eval_162 as u5_router  # noqa: E402
import task03_compat_recovery_followups_162 as recovery  # noqa: E402


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def paths(update: int) -> dict[str, Path | str]:
    if update not in (10, 20):
        raise ValueError("Protocol 162 endpoint follow-ups are exactly U10 and U20")
    condition = f"TASK03_GRPO_UPDATE_{update}"
    evidence = ROOT / "compat_recovery_162" / f"evidence_u{update}"
    return {
        "update": update,
        "condition": condition,
        "compat": ROOT / "compat_recovery_162" / f"update_{update}_compat_export",
        "run_dir": ROOT / "compat_recovery_162" / f"u{update}_endpoint_eval",
        "evidence": evidence,
        "preflight": evidence / f"eval_preflight_u{update}.json",
        "resource": evidence / f"eval_resource_preflight_u{update}.json",
        "authorization": evidence / f"TASK03_U{update}_COMPAT_EVAL_AUTHORIZED.json",
    }


def require_u5_and_gate_e(update: int) -> dict[str, Path | str]:
    p = paths(update)
    u5_router.require_gate_records()
    recovery.require_u5_pass(ROOT)
    u5_evidence = ROOT / "compat_recovery_162"
    if sha256_file(u5_evidence / "endpoint_u5_summary.json") != U5_SUMMARY_SHA256:
        raise RuntimeError("reverse-verified U5 endpoint summary hash mismatch")
    if sha256_file(u5_evidence / "metadata_only_diff_u5.json") != U5_DIFF_SHA256:
        raise RuntimeError("reverse-verified U5 compatibility diff hash mismatch")
    if sha256_file(u5_evidence / "vllm_loadability_u5.json") != U5_LOADABILITY_SHA256:
        raise RuntimeError("reverse-verified U5 loadability hash mismatch")
    if sha256_file(PROTOCOL) != PROTOCOL_SHA256:
        raise RuntimeError("Protocol 162 hash mismatch")
    if sha256_file(ROOT / "manifests/task03_eval_manifest.json") != MANIFEST_SHA256:
        raise RuntimeError("frozen 40-key evaluation manifest hash mismatch")

    evidence = p["evidence"]
    expected = GATE_E_HASHES[update]
    for name, digest in expected.items():
        if sha256_file(evidence / name) != digest:
            raise RuntimeError(f"committed Gate E evidence hash mismatch: U{update}/{name}")
    diff = json.loads((evidence / f"metadata_only_diff_u{update}.json").read_text())
    preflight = json.loads((evidence / f"model_free_preflight_u{update}.json").read_text())
    if diff.get("status") != f"TASK03_U{update}_COMPAT_COPY_METADATA_ONLY_PASS":
        raise RuntimeError(f"U{update} Gate A record is not PASS")
    if diff.get("only_changed_file") != "config.json" or diff.get("all_non_config_file_hashes_equal") is not True:
        raise RuntimeError(f"U{update} compatibility diff is broader than authorized")
    if diff.get("compat_config_sha256") != COMPAT_CONFIG_SHA256:
        raise RuntimeError(f"U{update} compatibility config hash mismatch")
    if preflight.get("status") != f"TASK03_U{update}_COMPAT_MODEL_FREE_PASS":
        raise RuntimeError(f"U{update} Gate B record is not PASS")
    if preflight.get("model_instantiated") is not False or any(
        preflight.get(key) != 0
        for key in ("generation_requests", "optimizer_updates", "critic_calls", "teacher_forwards")
    ):
        raise RuntimeError(f"U{update} model-free counters are not zero")
    return p


def prepare_evaluator(update: int) -> tuple[Any, dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any]]:
    p = require_u5_and_gate_e(update)
    update = int(p["update"])
    condition = str(p["condition"])
    compat = Path(p["compat"])
    run_dir = Path(p["run_dir"])
    preflight_path = Path(p["preflight"])

    sys.path.insert(0, str(ROOT / "runtime"))
    evaluator = importlib.import_module("task03_eval")
    evaluator.EVAL_TARGETS[condition] = (compat, run_dir)
    evaluator.configure_eval_target(condition)
    evaluator.PREFLIGHT_PATH = preflight_path

    evaluator_path = Path(evaluator.__file__).resolve()
    adapter_path = evaluator_path.parent / "n20_termigen_adapter.py"
    optimizer_contract_path = evaluator_path.parent / "task03_optimizer_contract.py"
    for path, expected, label in (
        (evaluator_path, EVALUATOR_SHA256, "frozen TASK03 evaluator"),
        (adapter_path, ADAPTER_SHA256, "frozen N20 environment adapter"),
        (optimizer_contract_path, OPTIMIZER_CONTRACT_SHA256, "frozen optimizer/disk contract"),
        (compat / "config.json", COMPAT_CONFIG_SHA256, f"U{update} compatibility config"),
        (ROOT / f"runs/task03_grpo_seed17_fullft_20updates/exports/global_step_{update}/policy/config.json", SOURCE_CONFIG_SHA256, f"U{update} original export config"),
        (BASE_MODEL / "config.json", BASE_CONFIG_SHA256, "pristine Qwen3-8B config"),
    ):
        if sha256_file(path) != expected:
            raise RuntimeError(f"{label} SHA256 mismatch: {path}")

    source, compat_path, evidence = recovery.paths(ROOT, update)
    source_rows = recovery.tree_manifest(source)
    compat_rows = recovery.tree_manifest(compat_path)
    source_manifest = json.loads((evidence / f"original_export_file_hashes_u{update}.json").read_text())
    compat_manifest = json.loads((evidence / f"compat_export_file_hashes_u{update}.json").read_text())
    if source_manifest.get("files") != source_rows or compat_manifest.get("files") != compat_rows:
        raise RuntimeError(f"U{update} current export bytes differ from Gate A manifests")
    source_map = {row["path"]: row["sha256"] for row in source_rows}
    compat_map = {row["path"]: row["sha256"] for row in compat_rows}
    if source_map.keys() != compat_map.keys() or any(
        source_map[name] != compat_map[name] for name in source_map if name != "config.json"
    ):
        raise RuntimeError(f"U{update} current non-config bytes differ")
    if len(source_rows) != 17 or len(compat_rows) != 17:
        raise RuntimeError(f"U{update} export file inventory differs from frozen 17-file layout")

    manifest, entries, rows, report = evaluator.load_and_verify()
    if len(entries) != 40 or len(rows) != 20:
        raise RuntimeError("frozen endpoint grid is not exactly 40 trajectories over 20 tasks")
    if report.get("evaluation_model_identity", {}).get("path") != str(compat):
        raise RuntimeError(f"U{update} evaluator resolved a different model path")
    if report.get("teacher_only_guideline_in_student_inputs") is not False:
        raise RuntimeError("teacher-only guideline was detected in student inputs")
    if any(report.get(key) != 0 for key in ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")):
        raise RuntimeError("U endpoint model-free preflight counters are not zero")

    report["evaluator_script_sha256"] = sha256_file(evaluator_path)
    report["adapter_module_sha256"] = sha256_file(adapter_path)
    report["optimizer_contract_sha256"] = sha256_file(optimizer_contract_path)
    report["base_model_config_sha256"] = BASE_CONFIG_SHA256
    report["model_config_sha256"] = COMPAT_CONFIG_SHA256
    report["checkpoint_identity"] = condition
    report["checkpoint_optimizer_updates"] = update
    report["compatibility_metadata_only"] = True
    report["original_export_config_sha256"] = SOURCE_CONFIG_SHA256
    report["compat_export_config_sha256"] = COMPAT_CONFIG_SHA256
    report["compatibility_copy_metadata_diff_sha256"] = sha256_file(evidence / f"metadata_only_diff_u{update}.json")
    report["compatibility_copy_file_manifest_sha256"] = sha256_file(evidence / f"compat_export_file_hashes_u{update}.json")
    report["gate_e_model_free_preflight_sha256"] = sha256_file(evidence / f"model_free_preflight_u{update}.json")
    report["compatibility_evaluation_run_dir"] = str(run_dir)
    report["generation_requests_before_eval"] = 0
    report["optimizer_updates"] = 0
    report["critic_calls"] = 0
    report["teacher_forwards"] = 0
    evaluator.EXPECTED_MODEL_CONFIG_SHA256 = COMPAT_CONFIG_SHA256
    return evaluator, manifest, entries, rows, report


def model_free_preflight(update: int) -> dict[str, Any]:
    p = require_u5_and_gate_e(update)
    for key in ("preflight", "resource", "authorization", "run_dir"):
        target = Path(p[key])
        if target.exists() or target.is_symlink():
            raise RuntimeError(f"U{update} one-shot target already exists; refusing reuse: {target}")

    sys.path.insert(0, str(ROOT / "runtime"))
    contract_path = ROOT / "runtime/task03_optimizer_contract.py"
    if sha256_file(contract_path) != OPTIMIZER_CONTRACT_SHA256:
        raise RuntimeError("frozen optimizer/disk contract SHA256 mismatch")

    evaluator, manifest, entries, rows, report = prepare_evaluator(update)
    if report.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("frozen evaluator model-free preflight did not pass")
    if report.get("evaluation_model_identity", {}).get("path") != str(p["compat"]):
        raise RuntimeError("preflight resolved an unexpected compatibility-copy path")

    resource = u5_router.resource_snapshot()
    if resource.get("status") != "TASK03_U5_COMPAT_EVAL_RESOURCE_PREFLIGHT_PASS":
        raise RuntimeError("frozen live resource check did not pass")
    resource["status"] = f"TASK03_U{update}_COMPAT_EVAL_RESOURCE_PREFLIGHT_PASS"
    resource["checkpoint_update"] = update
    resource["endpoint_trajectories"] = 40
    evaluator.write_new_json(Path(p["resource"]), resource)
    evaluator.write_new_json(Path(p["preflight"]), report)
    return {
        "status": f"TASK03_U{update}_COMPAT_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS",
        "checkpoint_update": update,
        "checkpoint_identity": p["condition"],
        "trajectory_target": 40,
        "preflight": str(p["preflight"]),
        "resource_preflight": str(p["resource"]),
        "model_instantiated": False,
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "disk_free_bytes": resource["free_bytes"],
        "projected_free_bytes": resource["projected_free_bytes"],
        "gpu_memory_used_mib": resource["gpu_memory_used_mib"],
        "manifest_sha256": MANIFEST_SHA256,
    }


def validate_authorization(update: int, p: dict[str, Path | str], runner_sha256: str) -> dict[str, Any]:
    auth_path = Path(p["authorization"])
    auth = json.loads(auth_path.read_text())
    expected = {
        "status": f"TASK03_U{update}_COMPAT_EVAL_AUTHORIZED",
        "protocol": 162,
        "protocol_162_sha256": PROTOCOL_SHA256,
        "github_reverse_verified": True,
        "gate_e_reverse_verified_commit": "26d3c1d5329621d987a8a7a380cef394fd5b7838",
        "checkpoint_identity": p["condition"],
        "model_path": str(p["compat"]),
        "eval_manifest_sha256": MANIFEST_SHA256,
        "endpoint_trajectories": 40,
        "compat_router_sha256": runner_sha256,
        "preflight_sha256": sha256_file(Path(p["preflight"])),
        "resource_preflight_sha256": sha256_file(Path(p["resource"])),
        "training_rerun_authorized": False,
        "optimizer_updates_authorized": 0,
        "critic_calls_authorized": 0,
        "teacher_forwards_authorized": 0,
        "task04_authorized": False,
        "retry_authorized": False,
        "failure_disposition": "Preserve evidence and stop on any runtime/model failure or incomplete canonical result; no retry.",
    }
    for key, value in expected.items():
        if auth.get(key) != value:
            raise RuntimeError(f"U{update} one-shot authorization field mismatch: {key}")
    for key in ("reverse_verified_preflight_commit",):
        if not isinstance(auth.get(key), str) or len(auth[key]) != 40:
            raise RuntimeError(f"U{update} authorization lacks reverse-verified commit: {key}")
    return auth


def run_endpoint(update: int) -> None:
    p = require_u5_and_gate_e(update)
    runner_sha = sha256_file(Path(__file__).resolve())
    auth = validate_authorization(update, p, runner_sha)
    if Path(p["run_dir"]).exists() or Path(p["run_dir"]).is_symlink():
        raise RuntimeError(f"U{update} endpoint output already exists; no retry is permitted")

    evaluator, manifest, entries, rows, report = prepare_evaluator(update)
    saved = json.loads(Path(p["preflight"]).read_text())
    stable_saved = {key: value for key, value in saved.items() if key != "free_bytes"}
    stable_current = {key: value for key, value in report.items() if key != "free_bytes"}
    if stable_saved != stable_current:
        raise RuntimeError(f"U{update} endpoint preflight no longer matches frozen inputs")
    if saved.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError(f"U{update} endpoint model-free preflight is not PASS")
    if sha256_file(Path(p["resource"])) != auth["resource_preflight_sha256"]:
        raise RuntimeError(f"U{update} resource preflight hash differs from authorization")
    live = u5_router.resource_snapshot()
    if live.get("status") != "TASK03_U5_COMPAT_EVAL_RESOURCE_PREFLIGHT_PASS":
        raise RuntimeError("frozen live resource guard failed before endpoint")
    if live.get("projected_free_bytes", 0) < 1_100_000_000_000:
        raise RuntimeError("projected free disk is below the 1.1 TB guard")

    # Exactly one call into the frozen endpoint runner. Its unique output root
    # and run_base's no-reuse guard make failures non-retryable.
    evaluator.run_base(manifest, entries, rows, report)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=("preflight", "eval"))
    parser.add_argument("--checkpoint-update", type=int, required=True, choices=(10, 20))
    args = parser.parse_args()
    result = model_free_preflight(args.checkpoint_update) if args.mode == "preflight" else run_endpoint(args.checkpoint_update)
    if result is not None:
        print(json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
