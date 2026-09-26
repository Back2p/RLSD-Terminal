#!/usr/bin/env python3
"""Preflight or freeze one fresh Hindsight-family DEV4 gate attempt.

This utility is intentionally restricted to the two methods authorized after
PURE_RLSD_METHOD_GATE_PASS.  Preflight mode is read-only and model-free;
--prepare writes a method-specific config and immutable attempt manifest using
exclusive-create + fsync semantics.  It never starts Ray or loads a model.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXEC_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d"
)
CONFIG_DIR = EXEC_ROOT / "configs/dev4_common_worker_identity_74c5b8e"
OVERLAY_ROOT = EXEC_ROOT / "runtime_overlay_actor_mask_4529511"
RUNTIME_ROOT = Path("/mnt/data/ywj/rlsd_terminal_runtime08")
ACTIVE_SKYRL_ROOT = RUNTIME_ROOT / "tmp/skyrl-upstream/skyrl-train/skyrl_train"
ROW_ALIGNMENT_ROOT = EXEC_ROOT / "row_alignment_recovery_143_v1"
ACTOR_MASK_ROOT = EXEC_ROOT / "actor_mask_evidence_4529511"
MODEL_PATH = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
DATA_PATH = EXEC_ROOT / "prepared/dev4_seed17.parquet"
SOURCE_PROVENANCE = EXEC_ROOT / "prepared/dev4_seed17_common_worker_source_only.provenance.jsonl"
SOURCE_MANIFEST = CONFIG_DIR / "pure_rlsd_actor_mask_retry1.attempt_manifest.json"
CONFIG_MANIFEST = CONFIG_DIR / "config_manifest.json"
PURE_PASS_EVIDENCE = (
    EXEC_ROOT
    / "actor_mask_evidence_4529511/pure_rlsd_actor_mask_retry1.json"
)
HINDSIGHT_STARTUP_FAILURE_EVIDENCE = (
    ACTOR_MASK_ROOT / "hindsight_actor_mask_gate1_startup_failure.json"
)
LAUNCH_SCRIPT = ACTOR_MASK_ROOT / "launch_monday_followon_actor_mask_shorttmp_gate.sh"
PREFLIGHT_SCRIPT = OVERLAY_ROOT / "scripts/preflight_monday_actor_mask_evidence.py"
PREFLIGHT_REPORT = ACTOR_MASK_ROOT / "preflight.out"
ROWALIGN_PREFLIGHT_REPORT = ROW_ALIGNMENT_ROOT / "row_alignment_preflight_v1.json"
ROWALIGN_PREFLIGHT_TEST = ROW_ALIGNMENT_ROOT / "test_monday_row_alignment_preflight.py"
ROWALIGN_PATCH = ROW_ALIGNMENT_ROOT / "skyrl_fc591709_monday_row_alignment_only.patch"
ROWALIGN_VERIFIER = ROW_ALIGNMENT_ROOT / "verify_monday_row_alignment_overlay.py"

GUARD_BYTES = 1_100_000_000_000
EXPECTED_CONFIG_MANIFEST_SHA256 = "51753bc72b4f1a1be039bf6337f847ca297a66ee2b8c4f6880133b8bbfd61275"
EXPECTED_SOURCE_CONFIG_SHA256 = {
    "hindsight": "3d1d1e38791da713202c7e8cc94d3c56eafad755885ecd3fc871a9f36701f9b7",
    "hindsight_rlsd": "733129c3248fd9344a79a88ce15a46d486506b8303efde0b048966c450f44e5c",
}
EXPECTED_SOURCE_PROVENANCE_SHA256 = "97943a4965400132b0ab5511de3f67e530c9da3a0867d5325bcfa7ab67919464"
EXPECTED_PURE_ATTEMPT_SHA256 = "c6a26f46469a55c12f84148f763ba63919e7213e791d4b7e2887d523d3888413"
EXPECTED_HINDSIGHT_STARTUP_FAILURE_SHA256 = "d2958d37750ff3472846a2e1136df39fbbb68c581ceb80926c1165a9bfa1ebc2"
EXPECTED_ROW_ALIGNMENT_COMMIT = "96eeeda99d166cc022ebb35f695c7abe666c3d16"
EXPECTED_ACTOR_MASK_COMMIT = "45295111b740630f04e4dbe093aa2774f6859fb0"
EXPECTED_ADAPTER_SHA256 = "4abaae2631e0fc29256330fdb776c8662f740e454f8b9fd3491353e01b24b855"
EXPECTED_ACTOR_PREFLIGHT_SCRIPT_SHA256 = "d550709fe141a8fd7d2b8e8c383d1ce1fb95e7a793bda3444b48845efa53b4d7"
EXPECTED_ACTOR_PREFLIGHT_REPORT_SHA256 = "d210dec4baf2cf1f75d0830e238fda3e476b89da4ceece24e9e56cd77b9561cd"
EXPECTED_ROWALIGN_PREFLIGHT_SHA256 = "59b3545733228d56c33c0d431722ce62e7aeff9968324e9d36b15911eb21c08d"
EXPECTED_ROWALIGN_TEST_SHA256 = "112be5132b353ebb2410617c8500c4de25e74bbb2b0b3b61327d799496ad19f2"
EXPECTED_ROWALIGN_PATCH_SHA256 = "d6c62cbf69b8356a982be6271fd8420eab94ad0d1b499eef26d5cb59e609b9d9"
EXPECTED_ROWALIGN_VERIFIER_SHA256 = "646ba0e4d1c722175cdd49fd084aede7f0bf59a62d0c28da8f82ae83d7199372"
EXPECTED_SKYRL_HASHES = {
    "PolicyLoss.forward_source": "57a6da4bd3f704e7714be621c24450a14b28bcc5bfe561b4fb5fec10ef2b7281",
    "worker_py": "5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477",
    "worker_utils_py": "d517b7583439fb366ae5cd48d12e92af447663b1f2572a064926b5da2c0a87ce",
    "training_batch_py": "c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53",
    "replay_buffer_py": "1439f92c0f9a72dc5c134f54d47f705f674cc4d4a085525823398d2226e9a178",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def write_exclusive(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def replace_prefix(value: Any, old: str, new: str, count: list[int]) -> Any:
    if isinstance(value, str):
        if value.startswith(old):
            count[0] += 1
            return new + value[len(old) :]
        return value
    if isinstance(value, list):
        return [replace_prefix(item, old, new, count) for item in value]
    if isinstance(value, dict):
        return {key: replace_prefix(item, old, new, count) for key, item in value.items()}
    return value


def gpu_memory_used_mib() -> int:
    result = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    )
    return sum(int(line.strip()) for line in result.splitlines() if line.strip())


def target_runner_active() -> bool:
    result = subprocess.check_output(["ps", "-eo", "args="], text=True)
    self_name = Path(__file__).name
    return any(
        "turn_credit_pilot_train.py" in line
        for line in result.splitlines()
        if self_name not in line
    )


def config_value(config: dict[str, Any], dotted: str) -> Any:
    value: Any = config
    for part in dotted.split("."):
        value = value[part]
    return value


def validate_method_config(config: dict[str, Any], method: str) -> None:
    condition = "hindsight" if method == "hindsight" else "hierarchical"
    rlsd_enabled = method == "hindsight_rlsd"
    expected = {
        "turn_credit.condition": condition,
        "trainer.turn_credit.condition": condition,
        "trainer.terminal_rlsd.enabled": rlsd_enabled,
        "trainer.policy.model.path": str(MODEL_PATH),
        "trainer.policy.sequence_parallel_size": 2,
        "generator.inference_engine_tensor_parallel_size": 4,
        "trainer.seed": 17,
        "trainer.resume_mode": "none",
        "trainer.epochs": 1,
        "trainer.update_epochs_per_batch": 1,
        "trainer.train_batch_size": 4,
        "trainer.policy_mini_batch_size": 4,
        "trainer.micro_train_batch_size_per_gpu": 1,
        "generator.max_turns": 8,
        "generator.n_samples_per_prompt": 4,
        "data.train_data": [str(DATA_PATH)],
    }
    for key, value in expected.items():
        if config_value(config, key) != value:
            raise ValueError(f"frozen method profile mismatch: {key}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", choices=("hindsight", "hindsight_rlsd"), required=True)
    parser.add_argument(
        "--attempt-variant",
        choices=("actor_mask_gate1", "actor_mask_startupfix1"),
        required=True,
    )
    parser.add_argument("--authoritative-main-commit", required=True)
    parser.add_argument("--prepare", action="store_true", help="write fresh config and manifest")
    args = parser.parse_args()
    if len(args.authoritative_main_commit) != 40 or any(
        c not in "0123456789abcdef" for c in args.authoritative_main_commit
    ):
        raise ValueError("authoritative main commit must be a full lowercase SHA")
    method = args.method
    variant = args.attempt_variant
    if (method, variant) not in {
        ("hindsight", "actor_mask_startupfix1"),
        ("hindsight_rlsd", "actor_mask_gate1"),
    }:
        raise ValueError("attempt variant is not authorized for this method in the frozen order")
    attempt_id = f"{method}_{variant}_dev4_20260926"
    variant_suffix = f"_{variant}"
    config_path = CONFIG_DIR / f"{method}{variant_suffix}.json"
    manifest_path = CONFIG_DIR / f"{method}{variant_suffix}.attempt_manifest.json"
    run_root = EXEC_ROOT / f"runs/dev4_common_worker_gate_74c5b8e/gate/{method}_{variant}"
    log_path = EXEC_ROOT / f"logs/dev4_gate/{method}_{variant}.common-worker-74c5b8e.log"
    scratch_root = Path(f"/mnt/data/ywj/m36_cwg_74c5b8e_{method}_{variant}")
    if method == "hindsight" and variant == "actor_mask_startupfix1":
        ray_tmp_root = Path("/tmp/mh1")
    elif method == "hindsight_rlsd" and variant == "actor_mask_gate1":
        ray_tmp_root = Path("/tmp/mhr1")
    else:
        ray_tmp_root = Path(f"/tmp/m{method[:2]}g1")

    for path in (config_path, manifest_path, run_root, log_path, scratch_root, ray_tmp_root):
        if path.exists():
            raise FileExistsError(f"fresh attempt path already exists: {path}")
    if not LAUNCH_SCRIPT.is_file():
        raise FileNotFoundError(LAUNCH_SCRIPT)

    # Match the pinned Ray session/socket layout with conservative maximum
    # timestamp and PID widths. Linux AF_UNIX paths must remain below 108 bytes.
    socket_probe = ray_tmp_root / "ray/session_2026-12-31_23-59-59_9999999_99999999/sockets/plasma_store"
    socket_probe_bytes = len(os.fsencode(socket_probe))
    temp_probe_bytes = len(os.fsencode(ray_tmp_root / "tmp"))
    if socket_probe_bytes >= 108 or temp_probe_bytes >= 108:
        raise ValueError(
            f"temporary path exceeds AF_UNIX safety budget: socket={socket_probe_bytes}, tmp={temp_probe_bytes}"
        )

    config_manifest_bytes = CONFIG_MANIFEST.read_bytes()
    if sha256_bytes(config_manifest_bytes) != EXPECTED_CONFIG_MANIFEST_SHA256:
        raise ValueError("frozen DEV4 config manifest hash changed")
    config_manifest = json.loads(config_manifest_bytes.decode("utf-8"))
    source_config_path = CONFIG_DIR / f"{method}.json"
    source_config_bytes = source_config_path.read_bytes()
    source_config_sha = sha256_bytes(source_config_bytes)
    expected_source_sha = EXPECTED_SOURCE_CONFIG_SHA256[method]
    if source_config_sha != expected_source_sha:
        raise ValueError("frozen method source config hash changed")
    method_row = config_manifest["methods"][method]
    if method_row["sha256"] != source_config_sha or method_row["condition"] != (
        "hindsight" if method == "hindsight" else "hierarchical"
    ):
        raise ValueError("method source config does not match frozen config manifest")
    if config_manifest["frozen_inputs"]["dev4_dataset_sha256"] != "490cca4034453cbb8a6e024ef9e6c1ad7d7c7d40b64beaeaf739a34de0e4c5a6":
        raise ValueError("frozen DEV4 dataset hash mismatch")
    if sha256_file(DATA_PATH) != config_manifest["frozen_inputs"]["dev4_dataset_sha256"]:
        raise ValueError("DEV4 dataset bytes changed")
    if sha256_file(SOURCE_PROVENANCE) != EXPECTED_SOURCE_PROVENANCE_SHA256:
        raise ValueError("source-only DEV4 provenance changed")

    pure_manifest_bytes = SOURCE_MANIFEST.read_bytes()
    if sha256_bytes(pure_manifest_bytes) != EXPECTED_PURE_ATTEMPT_SHA256:
        raise ValueError("preserved PURE_RLSD attempt manifest hash changed")
    pure_manifest = json.loads(pure_manifest_bytes.decode("utf-8"))
    if pure_manifest.get("status") != "PRELAUNCH_VALIDATED_NOT_STARTED" or pure_manifest.get("attempt_id") != "pure_rlsd_actor_mask_retry1_dev4_20260926":
        raise ValueError("attempt template is not the frozen PURE_RLSD attempt manifest")

    pure_evidence_bytes = PURE_PASS_EVIDENCE.read_bytes()
    pure_evidence = json.loads(pure_evidence_bytes.decode("utf-8"))
    if pure_evidence.get("event") != "PURE_RLSD_METHOD_GATE_PASS" or pure_evidence.get("attempt_id") != "pure_rlsd_actor_mask_retry1_dev4_20260926":
        raise ValueError("PURE_RLSD method-gate pass evidence is missing or mismatched")

    if method == "hindsight":
        startup_event_bytes = HINDSIGHT_STARTUP_FAILURE_EVIDENCE.read_bytes()
        startup_event = json.loads(startup_event_bytes.decode("utf-8"))
        if sha256_bytes(startup_event_bytes) != EXPECTED_HINDSIGHT_STARTUP_FAILURE_SHA256:
            raise ValueError("preserved HINDSIGHT pre-model startup event hash changed")
        if startup_event.get("event") != "HINDSIGHT_GATE_PRE_MODEL_STARTUP_FAILURE" or any(
            int(value) != 0 for value in startup_event.get("counters", {}).values()
        ):
            raise ValueError("preserved HINDSIGHT startup event is not a zero-counter pre-model failure")

    adapter_path = OVERLAY_ROOT / "scripts/turn_credit_pilot_train.py"
    if sha256_file(adapter_path) != EXPECTED_ADAPTER_SHA256:
        raise ValueError("common worker adapter hash changed")
    if sha256_file(PREFLIGHT_SCRIPT) != EXPECTED_ACTOR_PREFLIGHT_SCRIPT_SHA256:
        raise ValueError("actor-mask model-free preflight script hash changed")
    if sha256_file(PREFLIGHT_REPORT) != EXPECTED_ACTOR_PREFLIGHT_REPORT_SHA256:
        raise ValueError("actor-mask model-free preflight report hash changed")
    actor_report = json.loads(PREFLIGHT_REPORT.read_text(encoding="utf-8"))
    if actor_report.get("status") != "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS":
        raise ValueError("actor-mask evidence preflight no longer passes")
    if actor_report.get("skyrl", {}).get("sha256") != EXPECTED_SKYRL_HASHES:
        raise ValueError("pinned SkyRL hash set changed")
    row_report = json.loads(ROWALIGN_PREFLIGHT_REPORT.read_text(encoding="utf-8"))
    if sha256_file(ROWALIGN_PREFLIGHT_REPORT) != EXPECTED_ROWALIGN_PREFLIGHT_SHA256 or row_report.get("marker") != "MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS":
        raise ValueError("16-to-8-to-1 row-alignment model-free preflight failed")
    for path, expected_sha in (
        (ROWALIGN_PREFLIGHT_TEST, EXPECTED_ROWALIGN_TEST_SHA256),
        (ROWALIGN_PATCH, EXPECTED_ROWALIGN_PATCH_SHA256),
        (ROWALIGN_VERIFIER, EXPECTED_ROWALIGN_VERIFIER_SHA256),
    ):
        if sha256_file(path) != expected_sha:
            raise ValueError(f"row-alignment evidence hash changed: {path.name}")

    source_config = json.loads(source_config_bytes.decode("utf-8"))
    validate_method_config(source_config, method)
    source_run_root = Path(source_config["trainer"]["ckpt_path"]).parent
    if source_run_root.name != method or Path(source_config["trainer"]["ckpt_path"]) != source_run_root / "checkpoints":
        raise ValueError("frozen config does not have the expected source run root")
    new_config = copy.deepcopy(source_config)
    replacements = [0]
    new_config = replace_prefix(new_config, str(source_run_root), str(run_root), replacements)
    new_config["trainer"]["run_name"] = f"formal_v23_monday_gate_{method}_{variant}_dev4_seed17"
    if replacements[0] < 5:
        raise ValueError("not all method-specific output paths were isolated")
    restored = copy.deepcopy(new_config)
    restored = replace_prefix(restored, str(run_root), str(source_run_root), [0])
    restored["trainer"]["run_name"] = source_config["trainer"]["run_name"]
    if restored != source_config:
        raise ValueError("new config differs from frozen method config outside attempt output paths")
    validate_method_config(new_config, method)
    config_payload = (json.dumps(new_config, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    config_sha = sha256_bytes(config_payload)

    disk_free = shutil.disk_usage("/mnt/data/ywj").free
    gpu_used = gpu_memory_used_mib()
    runner_active = target_runner_active()
    if disk_free <= GUARD_BYTES:
        raise RuntimeError("storage guard is not above 1.1 TB")
    if gpu_used > 1024:
        raise RuntimeError("unexpected GPU memory allocation before method gate")
    if runner_active:
        raise RuntimeError("a pilot trainer is already active")
    if not MODEL_PATH.is_dir():
        raise FileNotFoundError(MODEL_PATH)

    manifest = copy.deepcopy(pure_manifest)
    manifest["attempt_id"] = attempt_id
    manifest["attempt_variant"] = variant
    manifest["method"] = method
    manifest["authorization"]["current_task_main_commit"] = args.authoritative_main_commit
    manifest["authorization"]["current_task_file_origin_commit"] = args.authoritative_main_commit
    manifest["authorization"]["row_alignment_code_commit"] = EXPECTED_ROW_ALIGNMENT_COMMIT
    manifest["authorization"]["actor_mask_evidence_commit"] = EXPECTED_ACTOR_MASK_COMMIT
    manifest["server"]["observed_authoritative_main_commit"] = args.authoritative_main_commit
    manifest["overlay"]["remote_root"] = str(OVERLAY_ROOT)
    manifest["overlay"]["worker_sha256"] = EXPECTED_ADAPTER_SHA256
    manifest["overlay"]["actor_mask_evidence_commit"] = EXPECTED_ACTOR_MASK_COMMIT
    manifest["overlay"]["actor_mask_preflight_script_sha256"] = EXPECTED_ACTOR_PREFLIGHT_SCRIPT_SHA256
    manifest["overlay"]["actor_mask_preflight_report_sha256"] = EXPECTED_ACTOR_PREFLIGHT_REPORT_SHA256
    manifest["actor_mask_evidence"] = {
        "status": "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS",
        "preflight_script_sha256": EXPECTED_ACTOR_PREFLIGHT_SCRIPT_SHA256,
        "preflight_report_sha256": EXPECTED_ACTOR_PREFLIGHT_REPORT_SHA256,
        "adapter_sha256": EXPECTED_ADAPTER_SHA256,
        "no_model_calls_or_optimizer_updates": True,
        "required_for_this_method": method == "hindsight_rlsd",
    }
    manifest["frozen_profile"]["attempt_method"] = method
    manifest["attempt_config"]["path"] = str(config_path)
    manifest["attempt_config"]["config_sha256"] = config_sha
    manifest["attempt_config"]["config_sha256_expected"] = config_sha
    manifest["attempt_paths"]["run_root"] = str(run_root)
    manifest["attempt_paths"]["log_path"] = str(log_path)
    manifest["attempt_paths"]["scratch_root"] = str(scratch_root)
    manifest["attempt_paths"]["launch_script_path"] = str(LAUNCH_SCRIPT)
    manifest["attempt_paths"]["launch_script_sha256"] = sha256_file(LAUNCH_SCRIPT)
    manifest["attempt_paths"]["prepare_script_path"] = str(Path(__file__).resolve())
    manifest["attempt_paths"]["prepare_script_sha256"] = sha256_file(Path(__file__).resolve())
    manifest["frozen_profile"]["ray_tmp_root"] = str(ray_tmp_root)
    manifest["frozen_profile"]["temporary_path_budget"] = {
        "ray_socket_probe": str(socket_probe),
        "ray_socket_probe_utf8_bytes": socket_probe_bytes,
        "unix_socket_limit_bytes_exclusive": 108,
        "tmpdir_probe": str(ray_tmp_root / "tmp"),
        "tmpdir_probe_utf8_bytes": temp_probe_bytes,
    }
    manifest["prelaunch_snapshot"] = {
        "observed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disk_available_bytes": disk_free,
        "disk_guard_minimum_bytes": GUARD_BYTES,
        "gpu_memory_used_mib_total": gpu_used,
        "target_runner_active": runner_active,
        "attempt_output_paths_absent": True,
        "ray_tmp_root_absent": True,
        "row_alignment_preflight_status": "MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS",
        "actor_mask_evidence_preflight_status": "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS",
        "pure_rlsd_gate_pass_evidence_sha256": sha256_bytes(pure_evidence_bytes),
        "new_rollouts_generated": False,
    }
    if any(int(v) != 0 for v in manifest["counters_before_launch"].values()):
        raise RuntimeError("fresh attempt counters must begin at zero")
    manifest_payload = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")

    result = {
        "status": "MONDAY_FOLLOWON_METHOD_GATE_PREFLIGHT_PASS",
        "method": method,
        "attempt_id": attempt_id,
        "attempt_variant": variant,
        "authoritative_main_commit": args.authoritative_main_commit,
        "source_config_sha256": source_config_sha,
        "new_config_sha256": config_sha,
        "config_manifest_sha256": sha256_bytes(config_manifest_bytes),
        "attempt_manifest_sha256": sha256_bytes(manifest_payload),
        "launch_script_sha256": manifest["attempt_paths"]["launch_script_sha256"],
        "prepare_script_sha256": manifest["attempt_paths"]["prepare_script_sha256"],
        "adapter_sha256": EXPECTED_ADAPTER_SHA256,
        "pure_rlsd_pass_evidence_sha256": sha256_bytes(pure_evidence_bytes),
        "path_replacements": replacements[0],
        "method_profile": {
            "model_path": str(MODEL_PATH),
            "seed": 17,
            "policy_sp": 2,
            "vllm_tp": 4,
            "horizon": 8,
            "fresh_rollouts": 16,
            "optimizer_updates_target": 1,
            "resume_mode": "none",
            "rlsd_token_teacher_enabled": method == "hindsight_rlsd",
        },
        "temporary_path_budget": manifest["frozen_profile"]["temporary_path_budget"],
        "prelaunch_snapshot": manifest["prelaunch_snapshot"],
        "counters_before_launch": manifest["counters_before_launch"],
        "will_write": bool(args.prepare),
    }
    if args.prepare:
        if config_path.exists() or manifest_path.exists():
            raise FileExistsError("attempt config or manifest appeared during preflight; refusing to overwrite")
        write_exclusive(config_path, config_payload)
        write_exclusive(manifest_path, manifest_payload)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
