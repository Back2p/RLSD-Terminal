#!/usr/bin/env python3
"""Protocol 162 U5 eval router; delegates trajectory logic to frozen TASK03 evaluator."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
CONDITION = "TASK03_GRPO_UPDATE_5"
COMPAT = ROOT / "compat_recovery_162/update_05_compat_export"
RUN_DIR = ROOT / "compat_recovery_162/u5_endpoint_eval"
PREFLIGHT = ROOT / "compat_recovery_162/eval_preflight_u5.json"
EVIDENCE = ROOT / "compat_recovery_162/evidence_u5"
RESOURCE_PREFLIGHT = EVIDENCE / "eval_resource_preflight_u5_attempt03.json"
AUTHORIZATION = EVIDENCE / "TASK03_U5_COMPAT_EVAL_AUTHORIZED_attempt02.json"
BASE_MODEL_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
SOURCE_EXPORT_CONFIG_SHA256 = "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"
COMPAT_CONFIG_SHA256 = "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393"
EXPECTED_FROZEN_EVALUATOR_SHA256 = "f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476"
EXPECTED_ADAPTER_SHA256 = "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051"
EXPECTED_GATEC_SHA256 = "4595c1b36a47e3474171b429d386f7542afca7881825473405cef134278c7451"
EXPECTED_MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
EXPECTED_GATE_AB_HASHES = {
    "original_export_file_hashes_u5.json": "2b27fdf0eec15c42a4cf11cb1edcba8e2528da56249af05fd0718dbde0521ffb",
    "compat_export_file_hashes_u5.json": "f8478b52cdc3c823faef2ea53fb2ac380c561d4b62cd9e08765e9ad1651c059c",
    "metadata_only_diff_u5.json": "495d722ff7c46628faa985b9d0b57d20a51841edd2823024df94154e8cd4cc42",
    "model_free_preflight_u5.json": "113e4772aa482c3fef7546de7394041efaf666c0154bb4454f49e622e6e45073",
}
PROTOCOL_162_SHA256 = "388a2e7924145ed23a7a4975d6ca94b18a1329e3a54326540a2f4092699c595f"
PROTOCOL_162_COPY = ROOT / "compat_recovery_162/Protocol162_TASK03_EXPORT_ARCHITECTURE_COMPAT_RECOVERY.md"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resource_snapshot() -> dict[str, Any]:
    completed = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        check=True,
        capture_output=True,
        text=True,
    )
    gpu_used = [int(line.strip()) for line in completed.stdout.splitlines() if line.strip()]
    if len(gpu_used) != 8:
        raise RuntimeError(f"expected eight GPUs, found {len(gpu_used)}: {gpu_used}")
    from task03_optimizer_contract import DISK_GUARD_BYTES, projected_free_bytes

    free = shutil.disk_usage("/mnt/data").free
    projected = projected_free_bytes(free, (5, 10, 20))
    if any(gpu_used):
        raise RuntimeError(f"all GPUs must be idle before TASK03 U5 eval: {gpu_used}")
    if projected < DISK_GUARD_BYTES:
        raise RuntimeError(f"projected disk free below 1.1 TB guard: {projected}")

    training = ROOT / "runs/task03_grpo_seed17_fullft_20updates"
    if (training / "status/exit_code").read_text().strip() != "0":
        raise RuntimeError("TASK03 training did not exit successfully")
    step_events = [
        json.loads(line)
        for line in (training / "metrics/optimizer_steps.jsonl").read_text().splitlines()
        if line.strip()
    ]
    from task03_optimizer_contract import validate_success_step_sequence

    successes = validate_success_step_sequence(step_events, through_step=20)
    if successes != list(range(1, 21)):
        raise RuntimeError(f"optimizer sequence is not the frozen 1..20: {successes}")
    accounting = [
        json.loads(line)
        for line in (training / "metrics/accounting.jsonl").read_text().splitlines()
        if line.strip()
    ]
    saved = [
        int(event["protocol_update"])
        for event in accounting
        if event.get("event") == "task03_checkpoint_export_pair_saved"
    ]
    if saved != [5, 10, 20]:
        raise RuntimeError(f"frozen checkpoint/export milestones mismatch: {saved}")
    for step in saved:
        export = training / f"exports/global_step_{step}/policy/config.json"
        checkpoint = training / f"checkpoints/global_step_{step}/data.pt"
        if not export.is_file() or not checkpoint.is_file():
            raise RuntimeError(f"frozen U{step} checkpoint/export pair is incomplete")

    return {
        "status": "TASK03_U5_COMPAT_EVAL_RESOURCE_PREFLIGHT_PASS",
        "gpu_memory_used_mib": gpu_used,
        "free_bytes": free,
        "reserved_remaining_bytes": free - projected,
        "projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "completed_checkpoint_steps": saved,
        "optimizer_success_steps": successes,
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    }


def require_gate_records() -> None:
    for name, expected in EXPECTED_GATE_AB_HASHES.items():
        if sha256_file(EVIDENCE / name) != expected:
            raise RuntimeError(f"Gate A/B evidence does not match reverse-verified GitHub blob: {name}")
    diff = json.loads((EVIDENCE / "metadata_only_diff_u5.json").read_text())
    preflight = json.loads((EVIDENCE / "model_free_preflight_u5.json").read_text())
    if diff.get("status") != "TASK03_U5_COMPAT_COPY_METADATA_ONLY_PASS":
        raise RuntimeError("Gate A evidence is not PASS")
    if preflight.get("status") != "TASK03_U5_COMPAT_MODEL_FREE_PASS":
        raise RuntimeError("Gate B evidence is not PASS")
    loadability = json.loads((EVIDENCE / "vllm_loadability_u5.json").read_text())
    if sha256_file(EVIDENCE / "vllm_loadability_u5.json") != EXPECTED_GATEC_SHA256:
        raise RuntimeError("Gate C evidence hash does not match its reverse-verified GitHub blob")
    if loadability.get("status") != "TASK03_U5_VLLM_LOADABILITY_PASS":
        raise RuntimeError("Gate C is not PASS")
    if loadability.get("exit_code") != 0 or loadability.get("clean_shutdown") is not True:
        raise RuntimeError("Gate C exit/shutdown record is not clean")
    if any(loadability.get(key) != 0 for key in ("generation_requests", "model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")):
        raise RuntimeError("Gate C unexpectedly performed generation or training")
    if sha256_file(ROOT / "manifests/task03_eval_manifest.json") != EXPECTED_MANIFEST_SHA256:
        raise RuntimeError("frozen endpoint manifest hash mismatch")
    if sha256_file(PROTOCOL_162_COPY) != PROTOCOL_162_SHA256:
        raise RuntimeError("Protocol 162 source hash mismatch")


def prepare_report(evaluator: Any) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any]]:
    evaluator.EVAL_TARGETS[CONDITION] = (COMPAT, RUN_DIR)
    evaluator.configure_eval_target(CONDITION)
    evaluator.PREFLIGHT_PATH = PREFLIGHT
    manifest, entries, rows, report = evaluator.load_and_verify()

    evaluator_path = Path(evaluator.__file__).resolve()
    adapter_path = evaluator_path.parent / "n20_termigen_adapter.py"
    if sha256_file(evaluator_path) != EXPECTED_FROZEN_EVALUATOR_SHA256:
        raise RuntimeError("frozen TASK03 evaluator source hash changed")
    if sha256_file(adapter_path) != EXPECTED_ADAPTER_SHA256:
        raise RuntimeError("frozen N20 environment adapter hash changed")
    if sha256_file(COMPAT / "config.json") != COMPAT_CONFIG_SHA256:
        raise RuntimeError("compatibility-copy config hash changed")
    if sha256_file(ROOT / "runs/task03_grpo_seed17_fullft_20updates/exports/global_step_5/policy/config.json") != SOURCE_EXPORT_CONFIG_SHA256:
        raise RuntimeError("original U5 export config changed")

    compat_manifest = json.loads((EVIDENCE / "compat_export_file_hashes_u5.json").read_text())
    manifest_hashes = {row["path"]: row["sha256"] for row in compat_manifest["files"]}
    observed_shards = report["evaluation_model_identity"].get("weight_shards", [])
    if len(observed_shards) != 7:
        raise RuntimeError(f"expected seven evaluated weight shards, found {len(observed_shards)}")
    for row in observed_shards:
        relative = Path(row["path"]).relative_to(COMPAT).as_posix()
        if manifest_hashes.get(relative) != row["sha256"]:
            raise RuntimeError(f"compatibility shard hash differs from Gate A: {relative}")

    report["evaluator_script_sha256"] = sha256_file(evaluator_path)
    report["adapter_module_sha256"] = sha256_file(adapter_path)
    report["model_config_sha256"] = COMPAT_CONFIG_SHA256
    report["base_model_config_sha256"] = BASE_MODEL_CONFIG_SHA256
    report["compatibility_copy_metadata_diff_sha256"] = sha256_file(EVIDENCE / "metadata_only_diff_u5.json")
    report["compatibility_copy_file_manifest_sha256"] = sha256_file(EVIDENCE / "compat_export_file_hashes_u5.json")
    report["evaluation_model_identity"]["checkpoint_identity"] = "TASK03_GRPO_UPDATE_5"
    report["evaluation_model_identity"]["compatibility_metadata_only"] = True
    report["evaluation_model_identity"]["original_export_config_sha256"] = SOURCE_EXPORT_CONFIG_SHA256
    report["evaluation_model_identity"]["compat_export_config_sha256"] = COMPAT_CONFIG_SHA256
    report["compatibility_evaluation_run_dir"] = str(RUN_DIR)
    if not RESOURCE_PREFLIGHT.is_file():
        raise RuntimeError("reverse-verifiable compatibility eval resource preflight is missing")
    report["resource_preflight_sha256"] = sha256_file(RESOURCE_PREFLIGHT)
    report["generation_requests_before_eval"] = 0
    report["optimizer_updates"] = 0
    report["critic_calls"] = 0
    report["teacher_forwards"] = 0

    # run_base writes these fields into RUN_STARTED.json and summary.json.
    # Override only after the frozen evaluator has verified the pristine base config.
    evaluator.EXPECTED_MODEL_CONFIG_SHA256 = COMPAT_CONFIG_SHA256
    return manifest, entries, rows, report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=("preflight", "eval"))
    args = parser.parse_args()
    require_gate_records()

    runtime = ROOT / "runtime"
    sys.path.insert(0, str(runtime))
    import task03_eval as evaluator

    if args.mode == "preflight":
        if PREFLIGHT.exists() or RESOURCE_PREFLIGHT.exists() or AUTHORIZATION.exists() or RUN_DIR.exists():
            raise RuntimeError("U5 compatibility preflight/eval already exists; refusing reuse")
        resources = resource_snapshot()
        evaluator.write_new_json(RESOURCE_PREFLIGHT, resources)
        manifest, entries, rows, report = prepare_report(evaluator)
        if len(entries) != 40 or len(rows) != 20:
            raise RuntimeError("frozen endpoint grid is not 20 tasks x 2 slots")
        if report.get("evaluation_model_identity", {}).get("path") != str(COMPAT):
            raise RuntimeError("preflight resolved a model path other than the compatibility copy")
        if report.get("teacher_only_guideline_in_student_inputs") is not False:
            raise RuntimeError("teacher-only guideline was detected in the student inputs")
        if any(report.get(key) != 0 for key in ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")):
            raise RuntimeError("model-free endpoint preflight counters are not zero")
        evaluator.write_new_json(PREFLIGHT, report)
        print(json.dumps({"status": report["status"], "preflight": str(PREFLIGHT), "run_dir": str(RUN_DIR)}, sort_keys=True))
        return 0

    if not PREFLIGHT.is_file():
        raise RuntimeError("reverse-verified U5 compatibility endpoint preflight is missing")
    if not AUTHORIZATION.is_file():
        raise RuntimeError("Protocol 162 U5 compatibility endpoint authorization is missing")
    if RUN_DIR.exists():
        raise RuntimeError("U5 compatibility endpoint run directory exists; no retry is permitted")
    auth = json.loads(AUTHORIZATION.read_text())
    if auth.get("status") != "TASK03_U5_COMPAT_EVAL_AUTHORIZED":
        raise RuntimeError("fresh U5 compatibility endpoint authorization is not PASS")
    if auth.get("github_reverse_verified") is not True or auth.get("protocol_162_sha256") != PROTOCOL_162_SHA256:
        raise RuntimeError("fresh U5 endpoint authorization was not reverse-verified against Protocol 162")
    if auth.get("eval_manifest_sha256") != EXPECTED_MANIFEST_SHA256 or auth.get("endpoint_trajectories") != 40:
        raise RuntimeError("fresh U5 endpoint authorization differs from frozen 40-key manifest")
    if auth.get("training_rerun_authorized") is not False or auth.get("task04_authorized") is not False:
        raise RuntimeError("authorization expands beyond Protocol 162")
    if auth.get("preflight_sha256") != sha256_file(PREFLIGHT):
        raise RuntimeError("authorized endpoint preflight hash mismatch")
    if auth.get("resource_preflight_sha256") != sha256_file(RESOURCE_PREFLIGHT):
        raise RuntimeError("authorized resource preflight hash mismatch")
    manifest, entries, rows, report = prepare_report(evaluator)
    saved = json.loads(PREFLIGHT.read_text())
    stable_saved = {key: value for key, value in saved.items() if key != "free_bytes"}
    stable_current = {key: value for key, value in report.items() if key != "free_bytes"}
    if stable_saved != stable_current:
        raise RuntimeError("compatibility endpoint preflight no longer matches current frozen inputs")
    if report.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("compatibility endpoint preflight is not PASS")
    live_resources = resource_snapshot()
    if live_resources.get("status") != "TASK03_U5_COMPAT_EVAL_RESOURCE_PREFLIGHT_PASS":
        raise RuntimeError("live U5 endpoint resource preflight is not PASS")
    evaluator.run_base(manifest, entries, rows, report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
