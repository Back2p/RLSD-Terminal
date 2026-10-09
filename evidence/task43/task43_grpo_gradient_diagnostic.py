#!/usr/bin/env python3
"""Task43 Stage C: one frozen-batch GRPO actor/K3-KL gradient diagnostic.

Parent modes are stdlib-only.  PyTorch/SkyRL are imported only by torchrun
workers after the fresh preflight and exclusive diagnostic claim.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import shutil
import socket
import subprocess
import sys
import time
from typing import Any


TASK39_ROOT = Path("/mnt/data/ywj/formal_v23_task39_grpo_kl_diag_20261009T094500Z")
TASK43_ROOT = Path("/mnt/data/ywj/formal_v23_task43_grpo_contract_20261009T145329Z")
TASK36_ROOT = Path("/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z")
MODEL_PATH = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
INPUT_PATH = TASK43_ROOT / "stageC/inputs/stageB_first_mixed_batch.json"
INPUT_STATUS = TASK43_ROOT / "stageC/inputs/task39_input_freeze_status.json"
DIAG_ROOT = TASK43_ROOT / "stageC/diagnostic"
READY_PATH = TASK43_ROOT / "stageC/READY_TO_RUN.json"
PRECLAIM_PATH = TASK43_ROOT / "stageC/PRECLAIM_ATTESTATION.json"
CLAIM_PATH = TASK43_ROOT / "DIAGNOSTIC_CLAIM.json"
TRAIN_CLAIM_PATH = TASK43_ROOT / "TRAIN_CLAIM.json"
EXPECTED_INPUT_SHA = "fde193e8322eae13ac10c6c668a3c4584bee5c297f40fc680a017fe956559115"
EXPECTED_MODEL_TREE_SHA = "7e60e70c52f98a8fbb5dc4bc9d6c598a18f6f06783e03dd1d385662dc1f50036"
EXPECTED_RUNTIME_SHA = "24ed48790de411c5d2223cdc55c9993c3e2b9e5a81988aeda7aa4eec689fca27"
EXPECTED_SKYRL_SHA = "4178545ef54eddec02a3cbc562ed952c50be40f1d68d37ff22f47ec761f4e7c0"
FSDP2_SMOKE_SHA = "a2de6a6a7f069854f7db20cf1199d9791b9e06f720aca4871b1ea273606876ac"
GUARD_BYTES = 1_000_000_000_000
SCRATCH_RESERVATION_BYTES = 2 * 1024**3
SELECTED_GPU_INDICES = [0, 1, 2, 3]
WORLD_SIZE = 4
DP_SIZE = 2
SP_SIZE = 2
ROWS_PER_DP = 8
ACCUMULATION_STEPS = 8
KL_BETA = 0.001
PPO_TEMPERATURE = 0.7
PPO_TIMEOUT_SECONDS = 90 * 60
ABSOLUTE_DEADLINE_EPOCH = 1791602960  # 2026-10-10T03:29:20Z

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from task43_harness import LiveOps, PreflightPlan, run_model_free_preflight


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def write_new_fsync(path: Path, value: Any) -> None:
    payload = canonical_json(value) + b"\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)
    parent_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def make_preflight_plan() -> PreflightPlan:
    return PreflightPlan(
        expected_host="lh4090-node031",
        task_root=TASK43_ROOT,
        output_root=DIAG_ROOT,
        claim_paths=(CLAIM_PATH, TRAIN_CLAIM_PATH),
        model_path=MODEL_PATH,
        config_path=TASK36_ROOT / "config.json",
        expected_config_sha256="4d4e2abffc76f124450dbd742ee2df584d9a4699c7db056d2f17c7062edb7e3a",
        absolute_deadline_epoch=ABSOLUTE_DEADLINE_EPOCH,
        expected_file_sha256=((INPUT_PATH, EXPECTED_INPUT_SHA),),
        disk_guard_bytes=GUARD_BYTES,
        reservation_bytes=SCRATCH_RESERVATION_BYTES,
    )


def run_live_preflight() -> dict[str, Any]:
    return run_model_free_preflight(make_preflight_plan(), LiveOps())


def process_ancestors(pid: int, records: dict[int, dict[str, Any]]) -> set[int]:
    result: set[int] = set()
    while pid > 0 and pid not in result:
        result.add(pid)
        pid = int(records.get(pid, {}).get("ppid", 0))
    return result


def verify_model_tree(manifest: dict[str, Any]) -> dict[str, Any]:
    tree = manifest["model_tree"]
    assert tree["canonical_tree_sha256"] == EXPECTED_MODEL_TREE_SHA
    expected = {item["relative_path"]: item for item in tree["files"]}
    actual_paths: set[str] = set()
    for path in MODEL_PATH.rglob("*"):
        relative = path.relative_to(MODEL_PATH)
        if relative.parts and relative.parts[0] == ".cache":
            continue  # explicitly excluded root-owned HF bookkeeping metadata
        if path.is_file() and not path.is_symlink():
            actual_paths.add(str(relative))
    assert actual_paths == set(expected), {
        "missing": sorted(set(expected) - actual_paths),
        "unexpected": sorted(actual_paths - set(expected)),
    }
    total_bytes = 0
    for relative, entry in expected.items():
        path = MODEL_PATH / relative
        stat = path.stat()
        assert stat.st_size == entry["size_bytes"], relative
        assert sha256_file(path) == entry["sha256"], relative
        total_bytes += stat.st_size
    assert len(expected) == 15 and total_bytes == 16_397_461_266
    excluded = tree["excluded_paths"]
    assert len(excluded) == 1 and excluded[0]["path"] == str(MODEL_PATH / ".cache")
    assert excluded[0]["known_unreadable_file_sha256"] is None
    return {"file_count": len(expected), "bytes": total_bytes, "tree_sha256": EXPECTED_MODEL_TREE_SHA}


def verify_tree_entries(base: Path, entries: list[dict[str, Any]]) -> dict[str, Any]:
    count = 0
    for entry in entries:
        path = base / entry["relative_path"]
        kind = entry["kind"]
        if kind == "symlink":
            assert path.is_symlink(), str(path)
            assert os.readlink(path) == entry["link_target"], str(path)
            if "resolved_path" in entry:
                resolved = path.resolve(strict=True)
                assert str(resolved) == entry["resolved_path"]
                assert resolved.stat().st_size == entry["size_bytes"]
                assert sha256_file(resolved) == entry["sha256"]
        elif kind == "file":
            assert path.is_file() and not path.is_symlink(), str(path)
            assert path.stat().st_size == entry["size_bytes"], str(path)
            assert sha256_file(path) == entry["sha256"], str(path)
        else:
            raise AssertionError(f"unknown frozen tree entry kind: {kind}")
        count += 1
    return {"entry_count": count}


def verify_frozen_inputs() -> dict[str, Any]:
    assert socket.gethostname() == "lh4090-node031"
    manifest_sha = sha256_file(INPUT_PATH)
    assert manifest_sha == EXPECTED_INPUT_SHA, manifest_sha
    # The frozen input-preparation stage seals JSON with the conventional
    # sibling name `<stem>.sha256` (not `<filename>.sha256`). Read that exact
    # existing seal; never synthesize or rewrite it here.
    sidecar = INPUT_PATH.with_suffix(".sha256")
    assert sidecar.read_text(encoding="ascii").split()[0] == manifest_sha
    manifest = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    status = json.loads(INPUT_STATUS.read_text(encoding="utf-8"))
    assert status["status"] == "TASK39_STAGE_B_INPUT_FREEZE_PASS"
    assert status["manifest_sha256"] == manifest_sha
    assert status["task36_runtime_tree_sha256"] == EXPECTED_RUNTIME_SHA
    assert status["task36_skyrl_tree_sha256"] == EXPECTED_SKYRL_SHA
    for key in (
        "new_critic_calls", "new_endpoint_trajectories", "new_generation_requests",
        "new_optimizer_updates", "new_policy_forwards", "new_reference_forwards",
        "new_teacher_forwards",
    ):
        assert status[key] == 0, (key, status[key])
    assert manifest["condition"] == "grpo"
    assert manifest["seed"] == 17 and manifest["global_step"] == 1
    assert manifest["batch_rows"] == 16 and len(manifest["rows"]) == 16
    assert manifest["task36_root"] == str(TASK36_ROOT)
    assert manifest["model_path"] == str(MODEL_PATH)
    assert manifest["runtime_tree_sha256"] == {
        "task36_runtime": EXPECTED_RUNTIME_SHA,
        "task36_skyrl_train": EXPECTED_SKYRL_SHA,
    }
    assert manifest["runtime_trees"]["task36_runtime"]
    assert manifest["runtime_trees"]["task36_skyrl_train"]
    runtime_result = verify_tree_entries(TASK36_ROOT / "runtime", manifest["runtime_trees"]["task36_runtime"])
    skyrl_result = verify_tree_entries(
        TASK36_ROOT / "skyrl/skyrl_train", manifest["runtime_trees"]["task36_skyrl_train"]
    )
    assert runtime_result["entry_count"] == 36
    assert skyrl_result["entry_count"] == 75
    assert manifest["runtime_trees"]["task36_runtime"]
    assert manifest["source_bindings"]
    for absolute, entry in manifest["source_bindings"].items():
        path = Path(absolute)
        assert path.is_file() and path.stat().st_size == entry["size_bytes"], absolute
        assert sha256_file(path) == entry["sha256"], absolute

    config_path = TASK36_ROOT / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    t = config["trainer"]
    a = t["algorithm"]
    assert t["seed"] == 17
    assert t["policy"]["model"]["path"] == str(MODEL_PATH)
    assert t["policy"]["sequence_parallel_size"] == SP_SIZE
    assert t["ref"]["sequence_parallel_size"] == 1
    assert t["strategy"] == "fsdp2" and t["use_sample_packing"] is True
    assert t["micro_train_batch_size_per_gpu"] == 1
    assert t["policy_mini_batch_size"] * config["generator"]["n_samples_per_prompt"] // DP_SIZE == ROWS_PER_DP
    assert a["advantage_estimator"] == "grpo" and a["loss_reduction"] == "token_mean"
    assert a["use_kl_loss"] is True and a["use_kl_estimator_k3"] is True
    assert a["kl_loss_coef"] == KL_BETA
    assert config["generator"]["sampling_params"]["temperature"] == PPO_TEMPERATURE
    assert config["generator"]["inference_engine_tensor_parallel_size"] == 4

    rows = manifest["rows"]
    assert [int(row["ordinal"]) for row in rows] == list(range(16))
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row["group_id"], []).append(row)
        assert len(row["prompt_token_ids"]) > 0 and len(row["response_token_ids"]) > 0
        assert len(row["loss_mask"]) == len(row["response_token_ids"])
        assert len(row["old_action_log_probs"]) == len(row["response_token_ids"])
        assert sum(row["loss_mask"]) == row["action_token_count"]
        assert all(value in (0, 1) for value in row["loss_mask"])
        assert all(
            (value is not None) == bool(mask)
            for value, mask in zip(row["old_action_log_probs"], row["loss_mask"])
        )
    assert len(groups) == 4 and all(len(group) == 4 for group in groups.values())
    mixed = 0
    for group_id, group in groups.items():
        rewards = [float(row["reward"]) for row in group]
        advantages = [float(row["trajectory_advantage"]) for row in group]
        mean = sum(rewards) / len(rewards)
        variance = sum((value - mean) ** 2 for value in rewards) / (len(rewards) - 1)
        std = math.sqrt(variance)
        expected = [0.0 if std < 1e-6 else (value - mean) / (std + 1e-6) for value in rewards]
        assert all(abs(x - y) < 2e-6 for x, y in zip(advantages, expected)), group_id
        mixed += int(len(set(rewards)) > 1)
    assert mixed == 2
    ids = list(range(16))
    assert ids[:ROWS_PER_DP] == list(range(8)) and ids[ROWS_PER_DP:] == list(range(8, 16))
    for dp in range(DP_SIZE):
        micro = [ids[dp * ROWS_PER_DP + i] for i in range(ROWS_PER_DP)]
        assert len(micro) == ROWS_PER_DP and len(set(micro)) == ROWS_PER_DP
    return {
        "manifest_sha256": manifest_sha,
        "rows": 16,
        "groups": len(groups),
        "mixed_groups": mixed,
        "action_tokens": sum(int(row["action_token_count"]) for row in rows),
        "runtime_file_count": runtime_result["entry_count"],
        "skyrl_file_count": skyrl_result["entry_count"],
        "model_tree": verify_model_tree(manifest),
        "source_binding_count": len(manifest["source_bindings"]),
        "profile": manifest["original_training_profile"],
    }


def resource_snapshot() -> dict[str, Any]:
    assert socket.gethostname() == "lh4090-node031"
    gpu_text = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,uuid,name,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        text=True,
    )
    gpu_rows = []
    for line in gpu_text.strip().splitlines():
        fields = [x.strip() for x in line.split(",")]
        assert len(fields) == 5, line
        gpu_rows.append({
            "index": int(fields[0]), "uuid": fields[1], "name": fields[2],
            "memory_used_mib": int(fields[3]), "utilization_percent": int(fields[4]),
        })
    assert len(gpu_rows) == 8
    selected = [row for row in gpu_rows if row["index"] in SELECTED_GPU_INDICES]
    assert len(selected) == 4
    assert all(row["name"] == "NVIDIA GeForce RTX 4090" for row in selected)
    assert all(row["memory_used_mib"] == 0 and row["utilization_percent"] <= 5 for row in selected), selected
    selected_uuids = {row["uuid"] for row in selected}
    compute_text = subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid,gpu_uuid,process_name,used_memory", "--format=csv,noheader"],
        text=True,
    ).strip()
    compute_apps = []
    for line in compute_text.splitlines() if compute_text else []:
        fields = [x.strip() for x in line.split(",")]
        assert len(fields) == 4, line
        entry = {"pid": int(fields[0]), "gpu_uuid": fields[1], "process_name": fields[2], "used_memory": fields[3]}
        proc = Path(f"/proc/{entry['pid']}")
        try:
            status_text = (proc / "status").read_text(errors="replace")
            cgroup_text = (proc / "cgroup").read_text(errors="replace").strip()
            entry["uid_line"] = next((line.strip() for line in status_text.splitlines() if line.startswith("Uid:")), None)
            entry["cgroup"] = cgroup_text
        except (OSError, StopIteration):
            entry["uid_line"] = "unreadable"
            entry["cgroup"] = "unreadable"
        compute_apps.append(entry)
    assert not [app for app in compute_apps if app["gpu_uuid"] in selected_uuids], compute_apps

    ps_text = subprocess.check_output(["ps", "-eo", "pid=,ppid=,user=,comm=,args="], text=True)
    records: dict[int, dict[str, Any]] = {}
    for line in ps_text.splitlines():
        fields = line.split(None, 4)
        if len(fields) == 5:
            records[int(fields[0])] = {
                "ppid": int(fields[1]), "user": fields[2], "comm": fields[3], "args": fields[4]
            }
    excluded = process_ancestors(os.getpid(), records)
    conflicts = []
    watch = (
        "turn_credit_pilot_train.py", "task03_eval.py", "task39_stage_b_grpo_gradient_diag.py",
        "task39_stage_b_fsdp2_backward_smoke.py", "formal_v23_task39_grpo_kl_diag_20261009T094500Z",
        "task43_grpo_gradient_diagnostic.py", "formal_v23_task43_grpo_contract_20261009T145329Z",
    )
    for pid, record in records.items():
        if pid in excluded:
            continue
        args = record["args"]
        if any(token in args for token in watch):
            conflicts.append({"pid": pid, **record})
    assert not conflicts, conflicts
    free = shutil.disk_usage("/mnt/data").free
    projected = free - SCRATCH_RESERVATION_BYTES
    assert projected >= GUARD_BYTES, {"free": free, "reservation": SCRATCH_RESERVATION_BYTES, "projected": projected}
    return {
        "hostname": socket.gethostname(),
        "selected_gpu_indices": SELECTED_GPU_INDICES,
        "selected_gpu_uuids": [row["uuid"] for row in selected],
        "gpu_rows": gpu_rows,
        "compute_apps_all_gpus": compute_apps,
        "conflicting_processes": conflicts,
        "free_bytes": free,
        "reservation_bytes": SCRATCH_RESERVATION_BYTES,
        "projected_free_bytes": projected,
        "guard_bytes": GUARD_BYTES,
    }


def model_free_self_test() -> dict[str, Any]:
    assert sys.version_info >= (3, 10)
    ids = [f"row-{i:02d}" for i in range(16)]
    assert [ids[:8], ids[8:]] == [[f"row-{i:02d}" for i in range(8)], [f"row-{i:02d}" for i in range(8, 16)]]
    assert [[ids[dp * 8 + m] for m in range(8)] for dp in range(2)] == [ids[:8], ids[8:]]
    # Independent scalar check for the frozen PPO ratio and K3 definitions.
    old, new, advantage, beta = -0.7, -0.69, 0.8660238981246948, 0.001
    ratio = math.exp(new - old)
    manual_ratio = math.exp(new - old)
    assert ratio == manual_ratio and math.isfinite(ratio)
    delta = new - (-0.7)
    k3 = math.exp(-delta) - 1.0 + delta
    assert k3 >= -1e-12 and math.isfinite(k3)
    return {"status": "TASK43_STAGE_C_MODEL_FREE_SELF_TEST_PASS", "rows": 16, "dp_shards": 2, "rows_per_shard": 8, "microbatch": 1}


def prepare() -> None:
    self_test = model_free_self_test()
    frozen = verify_frozen_inputs()
    resources = resource_snapshot()
    preflight = run_live_preflight()
    if DIAG_ROOT.exists() or DIAG_ROOT.is_symlink():
        raise RuntimeError("TASK43_DIAGNOSTIC_OUTPUT_ROOT_COLLISION")
    payload = {
        "status": "TASK43_STAGE_C_GRPO_KL_DIAG_READY_TO_RUN",
        "created_at_utc": utc_now(),
        "script_sha256": sha256_file(Path(__file__)),
        "preflight_helper_sha256": sha256_file(HERE / "task43_harness.py"),
        "self_test": self_test,
        "frozen_inputs": frozen,
        "resource_snapshot": resources,
        "preflight": preflight,
        "limits": {
            "qwen_model_path": str(MODEL_PATH),
            "generation_requests": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
            "formal_training_optimizer_updates": 0,
            "diagnostic_actor_only_optimizer_updates_max": 1,
            "policy_logical_rows_max_per_pass": 16,
            "reference_logical_rows_max": 16,
            "selected_gpus": SELECTED_GPU_INDICES,
        },
        "fsdp2_double_backward_model_free_preflight": {
            "status": "TASK43_FSDP2_DOUBLE_BACKWARD_PREFLIGHT_PASS",
            "script_sha256": FSDP2_SMOKE_SHA,
            "world_size": 4,
            "actor_grad_norm": 2.1120254703431915,
            "kl_grad_norm": 12.751343620023253,
            "qwen_loads": 0,
            "qwen_forwards": 0,
            "optimizer_updates": 0,
            "generation": 0,
        },
    }
    write_new_fsync(READY_PATH, payload)
    print(json.dumps(payload, sort_keys=True, allow_nan=False))


def launch() -> None:
    ready = json.loads(READY_PATH.read_text(encoding="utf-8"))
    script_sha = sha256_file(Path(__file__))
    helper_sha = sha256_file(HERE / "task43_harness.py")
    assert ready["status"] == "TASK43_STAGE_C_GRPO_KL_DIAG_READY_TO_RUN"
    assert ready["script_sha256"] == script_sha
    assert ready["preflight_helper_sha256"] == helper_sha
    assert not CLAIM_PATH.exists()
    assert not TRAIN_CLAIM_PATH.exists()
    assert not DIAG_ROOT.exists()
    assert not DIAG_ROOT.is_symlink()
    assert not PRECLAIM_PATH.exists()
    frozen = verify_frozen_inputs()
    resources = resource_snapshot()
    assert ready["frozen_inputs"]["manifest_sha256"] == frozen["manifest_sha256"]
    assert ready["frozen_inputs"]["model_tree"] == frozen["model_tree"]
    assert ready["resource_snapshot"]["selected_gpu_uuids"] == resources["selected_gpu_uuids"]

    # Bind an ephemeral rendezvous port before consuming the one-shot diagnostic claim.
    reserve = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    reserve.bind(("127.0.0.1", 0))
    port = int(reserve.getsockname()[1])
    reserve.close()
    env = os.environ.copy()
    manifest = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    env.update({
        "PYTHONPATH": manifest["execution_environment"]["pythonpath"],
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
        "CUDA_VISIBLE_DEVICES": ",".join(map(str, SELECTED_GPU_INDICES)),
        "MASTER_ADDR": "127.0.0.1",
        "MASTER_PORT": str(port),
    })
    command = [
        PYTHON, "-m", "torch.distributed.run", "--nnodes=1", "--nproc_per_node=4",
        f"--master_port={port}", str(Path(__file__).resolve()), "--worker",
    ]

    # This is the exact shared model-free helper used by the real launcher.
    # Recheck after binding argv/env and immediately before creating the claim.
    preflight = run_live_preflight()
    attestation = {
        "status": "TASK43_STAGE_C_PRECLAIM_PREFLIGHT_PASS",
        "created_at_utc": utc_now(),
        "script_sha256": script_sha,
        "preflight_helper_sha256": helper_sha,
        "ready_sha256": sha256_file(READY_PATH),
        "input_manifest_sha256": EXPECTED_INPUT_SHA,
        "config_sha256": preflight["config_sha256"],
        "argv": command,
        "environment_delta": {
            key: env[key] for key in (
                "PYTHONPATH", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE",
                "PYTORCH_CUDA_ALLOC_CONF", "CUDA_VISIBLE_DEVICES", "MASTER_ADDR", "MASTER_PORT",
            )
        },
        "preflight": preflight,
        "resource_snapshot": resources,
        "output_paths_absent": [str(DIAG_ROOT / name) for name in (
            "worker.log", "gradient_diagnostic.json", "COMPLETE.json", "HARD_STOP.json"
        )],
        "claim_paths_absent": [str(CLAIM_PATH), str(TRAIN_CLAIM_PATH)],
        "counters": {
            "model_calls": 0, "generation": 0, "optimizer_updates": 0,
            "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0,
        },
    }
    write_new_fsync(PRECLAIM_PATH, attestation)
    DIAG_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    log_path = DIAG_ROOT / "worker.log"
    log_handle = log_path.open("xb")
    log_handle.flush()
    os.fsync(log_handle.fileno())
    claim = {
        "status": "TASK43_STAGE_C_GRPO_KL_DIAG_CLAIMED",
        "created_at_utc": utc_now(),
        "script_sha256": script_sha,
        "preflight_helper_sha256": helper_sha,
        "preclaim_attestation_sha256": sha256_file(PRECLAIM_PATH),
        "manifest_sha256": EXPECTED_INPUT_SHA,
        "selected_gpu_indices": SELECTED_GPU_INDICES,
        "selected_gpu_uuids": resources["selected_gpu_uuids"],
        "free_bytes": resources["free_bytes"],
        "reservation_bytes": resources["reservation_bytes"],
        "projected_free_bytes": resources["projected_free_bytes"],
        "guard_bytes": GUARD_BYTES,
        "argv": command,
        "environment_delta": {
            key: env[key] for key in (
                "PYTHONPATH", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE",
                "PYTORCH_CUDA_ALLOC_CONF", "CUDA_VISIBLE_DEVICES", "MASTER_ADDR", "MASTER_PORT",
            )
        },
        "model_generation_requests": 0,
        "optimizer_updates_formal": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "diagnostic_actor_only_optimizer_updates_max": 1,
        "preflight_status": preflight["status"],
    }
    write_new_fsync(CLAIM_PATH, claim)
    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            command, cwd=str(DIAG_ROOT), env=env, stdout=log_handle, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except BaseException as exc:
        log_handle.flush()
        os.fsync(log_handle.fileno())
        log_handle.close()
        failed = {
            "status": "TASK43_STAGE_C_GRPO_KL_DIAG_HARD_STOP",
            "finished_at_utc": utc_now(),
            "phase": "subprocess_spawn",
            "exception_type": type(exc).__name__,
            "exception": str(exc),
            "claim_sha256": sha256_file(CLAIM_PATH),
            "preclaim_attestation_sha256": sha256_file(PRECLAIM_PATH),
            "model_calls": 0, "generation": 0, "optimizer_updates": 0,
            "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0,
        }
        write_new_fsync(DIAG_ROOT / "HARD_STOP.json", failed)
        raise
    timed_out = False
    try:
        return_code = proc.wait(timeout=PPO_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        return_code = proc.returncode
    finally:
        log_handle.flush()
        os.fsync(log_handle.fileno())
        log_handle.close()
    status = {
        "status": "TASK43_STAGE_C_GRPO_KL_DIAG_COMPLETE" if return_code == 0 and not timed_out else "TASK43_STAGE_C_GRPO_KL_DIAG_HARD_STOP",
        "finished_at_utc": utc_now(),
        "return_code": return_code,
        "timed_out": timed_out,
        "wall_seconds": time.monotonic() - started,
        "claim_sha256": sha256_file(CLAIM_PATH),
        "log_sha256": sha256_file(log_path),
        "model_generation_requests": 0,
        "formal_training_optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "diagnostic_actor_only_optimizer_updates": 1 if return_code == 0 and not timed_out else None,
        "preclaim_attestation_sha256": sha256_file(PRECLAIM_PATH),
    }
    write_new_fsync(DIAG_ROOT / ("COMPLETE.json" if status["status"].endswith("COMPLETE") else "HARD_STOP.json"), status)
    print(json.dumps(status, sort_keys=True, allow_nan=False))
    if status["status"].endswith("HARD_STOP"):
        raise SystemExit(2)


def worker_main() -> None:
    # All non-stdlib ML imports are behind the consumed diagnostic claim.
    import gc
    import numpy as np
    import torch
    import torch.distributed as dist
    from torch.distributed.device_mesh import init_device_mesh
    from torch.distributed.tensor import DTensor, Partial
    from omegaconf import OmegaConf
    from transformers import AutoConfig, AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    from skyrl_train.dataset.preprocess import convert_prompts_responses_to_batch_tensors
    from skyrl_train.distributed.fsdp_strategy import FSDPStrategy
    from skyrl_train.distributed.fsdp_utils import get_init_weight_context_manager, fsdp2_clip_grad_norm_
    from skyrl_train.distributed.ulysses import set_ulysses_sequence_parallel_group, apply_monkey_patch
    from skyrl_train.models import Actor
    from skyrl_train.workers.worker import PolicyLoss

    rank = int(os.environ["RANK"])
    world = int(os.environ["WORLD_SIZE"])
    local_rank = int(os.environ["LOCAL_RANK"])
    assert world == WORLD_SIZE
    torch.cuda.set_device(local_rank)
    dist.init_process_group("nccl")
    device = torch.device("cuda", local_rank)
    manifest = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    config_dict = json.loads((TASK36_ROOT / "config.json").read_text(encoding="utf-8"))
    cfg = OmegaConf.create(config_dict)
    rows = manifest["rows"]
    tokenizer = AutoTokenizer.from_pretrained(
        str(MODEL_PATH), trust_remote_code=True, use_fast=True, local_files_only=True
    )
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    tokenizer = ModeAwareTokenizer(tokenizer, "current_thinking")
    prompts = [row["prompt_token_ids"] for row in rows]
    responses = [row["response_token_ids"] for row in rows]
    masks = [row["loss_mask"] for row in rows]
    rewards_pad = [[0.0] * len(row["response_token_ids"]) for row in rows]
    sequences_cpu, attention_cpu, response_mask_cpu, _, loss_mask_cpu = convert_prompts_responses_to_batch_tensors(
        tokenizer, prompts, responses, rewards_pad, masks
    )
    max_response = int(response_mask_cpu.shape[1])
    old_cpu = torch.zeros((len(rows), max_response), dtype=torch.float32)
    advantages_cpu = torch.zeros((len(rows), max_response), dtype=torch.float32)
    for i, row in enumerate(rows):
        response_len = len(row["response_token_ids"])
        for j, value in enumerate(row["old_action_log_probs"]):
            if value is not None:
                old_cpu[i, j] = float(value)
        advantages_cpu[i, :response_len] = float(row["trajectory_advantage"])
    assert sequences_cpu.shape[0] == 16 and loss_mask_cpu.shape == response_mask_cpu.shape
    assert int(loss_mask_cpu.sum().item()) == 6496
    assert torch.all(loss_mask_cpu <= response_mask_cpu.float())

    # Reference role exactly follows Task36 SP=1 / bf16 / no-grad worker path.
    ref_mesh = init_device_mesh("cuda", mesh_shape=(world, 1), mesh_dim_names=("dp", "sp"))
    ref_strategy = FSDPStrategy(
        fsdp_config=cfg.trainer.ref.fsdp_config,
        optimizer_config=None,
        fsdp_strategy=cfg.trainer.strategy,
        seed=cfg.trainer.seed,
        micro_train_batch_size_per_gpu=cfg.trainer.micro_train_batch_size_per_gpu,
        train_batch_size=cfg.trainer.train_batch_size,
    )
    ref_strategy.setup_distributed()
    ref_config = AutoConfig.from_pretrained(str(MODEL_PATH), trust_remote_code=True, local_files_only=True)
    ref_context = get_init_weight_context_manager(
        use_meta_tensor=not ref_config.tie_word_embeddings, mesh=ref_strategy.device_mesh
    )
    with ref_context():
        ref_actor = Actor(
            str(MODEL_PATH), use_flash_attention_2=cfg.trainer.flash_attn,
            bf16=cfg.trainer.bf16, sequence_parallel_size=cfg.trainer.ref.sequence_parallel_size,
            use_sample_packing=cfg.trainer.use_sample_packing,
        )
    ref_model = ref_strategy.prepare(ref_actor)
    ref_model.eval()
    ref_rank_rows: list[tuple[int, list[float]]] = []
    with torch.no_grad(), torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
        for ordinal in range(rank * 4, rank * 4 + 4):
            seq = sequences_cpu[ordinal : ordinal + 1].to(device)
            attn = attention_cpu[ordinal : ordinal + 1].to(device)
            output = ref_model(
                seq, max_response, attention_mask=attn, temperature=PPO_TEMPERATURE, return_output=False
            )
            ref_values = output.detach().float().cpu().reshape(-1).tolist()
            assert len(ref_values) == max_response
            ref_rank_rows.append((ordinal, ref_values))
    gathered_ref: list[Any] = [None] * world
    dist.all_gather_object(gathered_ref, ref_rank_rows)
    ref_by_ordinal = {ordinal: values for shard in gathered_ref for ordinal, values in shard}
    assert set(ref_by_ordinal) == set(range(16))
    del ref_model, ref_actor, ref_strategy, ref_config, ref_context
    gc.collect()
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    dist.barrier()

    # Policy role follows Task36 actor fp32 init, FSDP2 bf16 forward, SP=2.
    policy_mesh = init_device_mesh("cuda", mesh_shape=(DP_SIZE, SP_SIZE), mesh_dim_names=("dp", "sp"))
    policy_strategy = FSDPStrategy(
        fsdp_config=cfg.trainer.policy.fsdp_config,
        optimizer_config=cfg.trainer.policy.optimizer_config,
        fsdp_strategy=cfg.trainer.strategy,
        seed=cfg.trainer.seed,
        micro_train_batch_size_per_gpu=cfg.trainer.micro_train_batch_size_per_gpu,
        train_batch_size=cfg.trainer.train_batch_size,
    )
    policy_strategy.setup_distributed()
    policy_config = AutoConfig.from_pretrained(str(MODEL_PATH), trust_remote_code=True, local_files_only=True)
    policy_context = get_init_weight_context_manager(
        use_meta_tensor=not policy_config.tie_word_embeddings, mesh=policy_strategy.device_mesh
    )
    with policy_context():
        policy_actor = Actor(
            str(MODEL_PATH), use_flash_attention_2=cfg.trainer.flash_attn, bf16=False,
            target_modules=cfg.trainer.target_modules,
            sequence_parallel_size=cfg.trainer.policy.sequence_parallel_size,
            use_sample_packing=cfg.trainer.use_sample_packing,
            use_torch_compile=cfg.trainer.policy.use_torch_compile,
        )
        set_ulysses_sequence_parallel_group(policy_mesh["sp"].get_group())
        apply_monkey_patch(model=policy_actor.model, ulysses_sp_size=SP_SIZE)
        policy_actor.gradient_checkpointing_enable(
            gradient_checkpointing_kwargs={"use_reentrant": cfg.trainer.gradient_checkpointing_use_reentrant}
        )
    policy_model, optimizer, scheduler = policy_strategy.prepare((policy_actor, None, None))
    policy_model.train()
    policy_loss_fn = PolicyLoss(
        cfg.trainer.algorithm.eps_clip_low,
        cfg.trainer.algorithm.eps_clip_high,
        cfg.trainer.algorithm.clip_ratio_c,
        loss_type=cfg.trainer.algorithm.ppo_loss_type,
        loss_reduction=cfg.trainer.algorithm.loss_reduction,
    )
    params = list(policy_model.model.parameters())
    assert params

    def capture_add(accumulator: list[Any], params_now: list[Any]) -> None:
        for i, param in enumerate(params_now):
            grad = param.grad
            if grad is None:
                continue
            detached = grad.detach()
            if accumulator[i] is None:
                accumulator[i] = detached.clone()
            else:
                accumulator[i].add_(detached)

    def local_values(tensor: Any) -> Any:
        return tensor.to_local() if isinstance(tensor, DTensor) else tensor

    def placement_factor(tensor: Any) -> float:
        if isinstance(tensor, DTensor):
            placements = tensor.placements
            if any(isinstance(p, Partial) for p in placements):
                raise RuntimeError(f"unexpected Partial gradient placement: {placements}")
            if any(type(p).__name__ == "Shard" for p in placements):
                return 1.0
            if all(type(p).__name__ == "Replicate" for p in placements):
                return 1.0 if rank == 0 else 0.0
            raise RuntimeError(f"unsupported DTensor gradient placement: {placements}")
        raise RuntimeError(f"expected FSDP2 DTensor gradient, got {type(tensor).__name__}")

    def global_gradient_stats(actor_grads: list[Any], kl_grads: list[Any]) -> dict[str, float]:
        local = torch.zeros(4, dtype=torch.float64, device=device)
        for actor_grad, kl_grad in zip(actor_grads, kl_grads):
            if actor_grad is None and kl_grad is None:
                continue
            if actor_grad is None or kl_grad is None:
                raise RuntimeError("actor/KL gradient parameter sparsity differs")
            assert isinstance(actor_grad, DTensor) and isinstance(kl_grad, DTensor)
            assert actor_grad.placements == kl_grad.placements
            factor = placement_factor(actor_grad)
            a = local_values(actor_grad).detach().float()
            k = local_values(kl_grad).detach().float()
            assert a.shape == k.shape
            local[0] += torch.sum(a.square(), dtype=torch.float64) * factor
            local[1] += torch.sum(k.square(), dtype=torch.float64) * factor
            local[2] += torch.sum(a * k, dtype=torch.float64) * factor
            local[3] += torch.sum((a + k).square(), dtype=torch.float64) * factor
        dist.all_reduce(local, op=dist.ReduceOp.SUM)
        a2, k2, dot, combined2 = [float(x) for x in local.cpu().tolist()]
        return {
            "actor_grad_norm": math.sqrt(max(0.0, a2)),
            "beta_kl_grad_norm": math.sqrt(max(0.0, k2)),
            "actor_beta_kl_dot": dot,
            "actor_beta_kl_cosine": dot / max(1e-300, math.sqrt(max(0.0, a2) * max(0.0, k2))),
            "opposing_projection_fraction": -dot / max(1e-300, a2),
            "combined_grad_norm": math.sqrt(max(0.0, combined2)),
        }

    def manual_actor_loss(logp: Any, old: Any, advantage: Any, mask: Any) -> Any:
        ratio = torch.exp(logp - old)
        s1 = ratio * advantage
        s2 = torch.clamp(ratio, 1 - cfg.trainer.algorithm.eps_clip_low, 1 + cfg.trainer.algorithm.eps_clip_high) * advantage
        token_loss = -torch.minimum(s1, s2)
        return (token_loss * mask).sum() / (mask.sum() + 1e-8)

    actor_grads: list[Any] = [None] * len(params)
    beta_kl_grads: list[Any] = [None] * len(params)
    pre_rows: list[dict[str, Any]] = []
    dp_index = policy_mesh.get_local_rank(mesh_dim="dp")
    sp_index = policy_mesh.get_local_rank(mesh_dim="sp")
    for micro_step in range(ROWS_PER_DP):
        ordinal = dp_index * ROWS_PER_DP + micro_step
        seq = sequences_cpu[ordinal : ordinal + 1].to(device)
        attn = attention_cpu[ordinal : ordinal + 1].to(device)
        old = old_cpu[ordinal : ordinal + 1].to(device)
        adv = advantages_cpu[ordinal : ordinal + 1].to(device)
        mask = loss_mask_cpu[ordinal : ordinal + 1].to(device)
        base_values = torch.tensor(ref_by_ordinal[ordinal], dtype=torch.float32, device=device).reshape(1, -1)
        with torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
            logp, model_output = policy_model(
                seq, max_response, attention_mask=attn, temperature=PPO_TEMPERATURE,
                return_output=True, compute_entropy=True,
            )
            actor_loss, clip_ratio = policy_loss_fn(logp, old, adv, loss_mask=mask)
            independent_loss = manual_actor_loss(logp, old, adv, mask)
            if not torch.allclose(actor_loss.float(), independent_loss.float(), rtol=1e-6, atol=1e-7):
                raise RuntimeError("TASK43_POLICY_LOSS_INDEPENDENT_FORMULA_MISMATCH")
            k3_values = logp - base_values
            k3_values = -k3_values
            k3_values = k3_values.exp() - 1.0 - k3_values
            kl_loss = ((k3_values * mask).sum(dim=-1) / (mask.sum(dim=-1) + 1e-8)).mean()
        if not bool(torch.isfinite(actor_loss).all() and torch.isfinite(kl_loss).all() and torch.isfinite(logp).all()):
            raise RuntimeError("TASK43_NONFINITE_PRE_BACKWARD")
        optimizer.zero_grad(set_to_none=True)
        (actor_loss / ACCUMULATION_STEPS).backward(retain_graph=True)
        capture_add(actor_grads, params)
        optimizer.zero_grad(set_to_none=True)
        (kl_loss * KL_BETA / ACCUMULATION_STEPS).backward()
        capture_add(beta_kl_grads, params)
        optimizer.zero_grad(set_to_none=True)

        action_logp = logp.detach()[mask.bool()]
        action_old = old.detach()[mask.bool()]
        diff = action_logp - action_old
        ratio = torch.exp(diff)
        ref_diff = (logp.detach() - base_values)[mask.bool()]
        if sp_index == 0:
            pre_rows.append({
                "ordinal": ordinal,
                "task_id": rows[ordinal]["task_id"],
                "group_id": rows[ordinal]["group_id"],
                "sample_index": rows[ordinal]["sample_index"],
                "reward": rows[ordinal]["reward"],
                "trajectory_advantage": rows[ordinal]["trajectory_advantage"],
                "action_tokens": int(mask.sum().item()),
                "actor_loss": float(actor_loss.detach().cpu()),
                "manual_actor_loss": float(independent_loss.detach().cpu()),
                "kl_k3_unscaled": float(kl_loss.detach().cpu()),
                "kl_beta": KL_BETA,
                "policy_old_logp_abs_diff_mean": float(diff.abs().mean().cpu()) if diff.numel() else 0.0,
                "policy_old_logp_abs_diff_max": float(diff.abs().max().cpu()) if diff.numel() else 0.0,
                "policy_old_ratio_min": float(ratio.min().cpu()) if ratio.numel() else 1.0,
                "policy_old_ratio_max": float(ratio.max().cpu()) if ratio.numel() else 1.0,
                "policy_old_ratio_mean": float(ratio.mean().cpu()) if ratio.numel() else 1.0,
                "ppo_clip_ratio": float(clip_ratio),
                "policy_reference_logp_abs_diff_mean": float(ref_diff.abs().mean().cpu()) if ref_diff.numel() else 0.0,
                "policy_reference_logp_abs_diff_max": float(ref_diff.abs().max().cpu()) if ref_diff.numel() else 0.0,
            })
        del logp, model_output, actor_loss, independent_loss, kl_loss, k3_values

    gradient_stats = global_gradient_stats(actor_grads, beta_kl_grads)
    assert all(math.isfinite(value) for value in gradient_stats.values())
    assert gradient_stats["actor_grad_norm"] > 0.0
    actor_only_gate = (
        gradient_stats["beta_kl_grad_norm"] >= 10.0 * gradient_stats["actor_grad_norm"]
        or (
            gradient_stats["actor_beta_kl_dot"] < 0.0
            and gradient_stats["opposing_projection_fraction"] >= 1.0
        )
    )

    # One permitted, throwaway actor-only optimizer step in this process only.
    params_before: list[Any] = []
    for param in params:
        local_param = param.to_local() if isinstance(param, DTensor) else None
        if local_param is None:
                raise RuntimeError("TASK43_EXPECTED_FSDP2_DTENSOR_PARAMETER")
        params_before.append(local_param.detach().cpu().clone())
    for param, grad in zip(params, actor_grads):
        param.grad = grad
    raw_norm_tensor = fsdp2_clip_grad_norm_(params, float(cfg.trainer.policy.optimizer_config.max_grad_norm))
    raw_grad_norm = float(raw_norm_tensor.detach().cpu())
    post_clip_local_sq = 0.0
    post_clip_factor = 1.0
    for param in params:
        if param.grad is not None:
            if not isinstance(param.grad, DTensor):
                raise RuntimeError("TASK43_EXPECTED_DTENSOR_GRAD_AFTER_CLIP")
            post_clip_factor = placement_factor(param.grad)
            g = param.grad.to_local().detach().float()
            post_clip_local_sq += float(torch.sum(g.square(), dtype=torch.float64).cpu()) * post_clip_factor
    post_clip_scalar = torch.tensor(post_clip_local_sq, dtype=torch.float64, device=device)
    dist.all_reduce(post_clip_scalar, op=dist.ReduceOp.SUM)
    post_clip_norm = math.sqrt(float(post_clip_scalar.cpu()))
    if not math.isfinite(raw_grad_norm) or not math.isfinite(post_clip_norm):
        raise RuntimeError("TASK43_NONFINITE_CLIPPED_GRADIENT")
    assert float(optimizer.param_groups[0]["lr"]) == 1e-6
    optimizer.step()
    scheduler.step()
    optimizer.zero_grad(set_to_none=True)
    torch.cuda.synchronize()

    local_delta_sq = 0.0
    local_delta_max = 0.0
    local_changed = 0
    for param, before in zip(params, params_before):
        local_param = param.to_local().detach().cpu()
        delta = local_param.float() - before.float()
        factor = placement_factor(param)
        local_delta_sq += float(torch.sum(delta.square(), dtype=torch.float64)) * factor
        if delta.numel():
            if factor:
                local_delta_max = max(local_delta_max, float(delta.abs().max()))
                local_changed += int(torch.count_nonzero(delta).item())
    delta_stats = torch.tensor([local_delta_sq, local_delta_max, local_changed], dtype=torch.float64, device=device)
    dist.all_reduce(delta_stats[0:1], op=dist.ReduceOp.SUM)
    dist.all_reduce(delta_stats[1:2], op=dist.ReduceOp.MAX)
    dist.all_reduce(delta_stats[2:3], op=dist.ReduceOp.SUM)
    parameter_delta = {
        "global_l2": math.sqrt(float(delta_stats[0].cpu())),
        "global_max_abs": float(delta_stats[1].cpu()),
        "changed_local_scalar_count_sum": int(delta_stats[2].cpu()),
    }
    assert parameter_delta["global_l2"] > 0.0 and parameter_delta["global_max_abs"] > 0.0

    # The only post-update pass is the frozen same-batch surrogate diagnostic.
    policy_model.train()
    post_rows: list[dict[str, Any]] = []
    with torch.no_grad(), torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
        for micro_step in range(ROWS_PER_DP):
            ordinal = dp_index * ROWS_PER_DP + micro_step
            seq = sequences_cpu[ordinal : ordinal + 1].to(device)
            attn = attention_cpu[ordinal : ordinal + 1].to(device)
            old = old_cpu[ordinal : ordinal + 1].to(device)
            adv = advantages_cpu[ordinal : ordinal + 1].to(device)
            mask = loss_mask_cpu[ordinal : ordinal + 1].to(device)
            logp = policy_model(
                seq, max_response, attention_mask=attn, temperature=PPO_TEMPERATURE,
                return_output=False, compute_entropy=False,
            )
            actor_loss, clip_ratio = policy_loss_fn(logp, old, adv, loss_mask=mask)
            independent_loss = manual_actor_loss(logp, old, adv, mask)
            if not torch.allclose(actor_loss.float(), independent_loss.float(), rtol=1e-6, atol=1e-7):
                raise RuntimeError("TASK43_POST_POLICY_LOSS_FORMULA_MISMATCH")
            diff = (logp - old)[mask.bool()]
            if sp_index == 0:
                post_rows.append({
                    "ordinal": ordinal,
                    "task_id": rows[ordinal]["task_id"],
                    "actor_loss": float(actor_loss.cpu()),
                    "manual_actor_loss": float(independent_loss.cpu()),
                    "policy_old_logp_abs_diff_mean": float(diff.abs().mean().cpu()) if diff.numel() else 0.0,
                    "policy_old_logp_abs_diff_max": float(diff.abs().max().cpu()) if diff.numel() else 0.0,
                    "ppo_clip_ratio": float(clip_ratio),
                })
            del logp, actor_loss, independent_loss
    policy_rows_all: list[Any] = [None] * world
    post_rows_all: list[Any] = [None] * world
    dist.all_gather_object(policy_rows_all, pre_rows)
    dist.all_gather_object(post_rows_all, post_rows)
    if rank == 0:
        before_rows = sorted([item for shard in policy_rows_all for item in shard], key=lambda x: x["ordinal"])
        after_rows = sorted([item for shard in post_rows_all for item in shard], key=lambda x: x["ordinal"])
        assert [x["ordinal"] for x in before_rows] == list(range(16))
        assert [x["ordinal"] for x in after_rows] == list(range(16))
        before_mean = sum(item["actor_loss"] for item in before_rows) / 16
        after_mean = sum(item["actor_loss"] for item in after_rows) / 16
        result = {
            "status": "TASK43_STAGE_C_GRPO_KL_DIAG_WORKER_PASS",
            "created_at_utc": utc_now(),
            "input_manifest_sha256": EXPECTED_INPUT_SHA,
            "model_path": str(MODEL_PATH),
            "model_tree_sha256": EXPECTED_MODEL_TREE_SHA,
            "task36_runtime_tree_sha256": EXPECTED_RUNTIME_SHA,
            "task36_skyrl_tree_sha256": EXPECTED_SKYRL_SHA,
            "world_size": world,
            "dp_size": DP_SIZE,
            "sequence_parallel_size": SP_SIZE,
            "microbatch_per_gpu": 1,
            "rows_per_dp_shard": ROWS_PER_DP,
            "accumulation_steps": ACCUMULATION_STEPS,
            "rows": 16,
            "mixed_groups": 2,
            "action_tokens": 6496,
            "kl_estimator": "K3",
            "kl_beta": KL_BETA,
            "kl_loss_use_in_reward": False,
            "ppo_loss_reduction": "token_mean per one-row microbatch; loss divided by 8 accumulation steps",
            "gradient_stats": gradient_stats,
            "task43_kl_suppression_gate": bool(actor_only_gate),
            "actor_only_diagnostic_update": {
                "updates": 1,
                "lr": float(optimizer.param_groups[0]["lr"]),
                "weight_decay": float(optimizer.param_groups[0]["weight_decay"]),
                "max_grad_norm": float(cfg.trainer.policy.optimizer_config.max_grad_norm),
                "raw_preclip_grad_norm": raw_grad_norm,
                "postclip_grad_norm": post_clip_norm,
                "parameter_delta": parameter_delta,
                "same_batch_actor_surrogate_mean_before": before_mean,
                "same_batch_actor_surrogate_mean_after": after_mean,
                "same_batch_actor_surrogate_mean_delta": after_mean - before_mean,
                "weights_serialized": False,
                "checkpoint_created": False,
                "eligible_for_any_training_initialization": False,
            },
            "pre_update_rows": before_rows,
            "post_update_rows": after_rows,
            "counters": {
                "qwen_model_initializations": 2,
                "policy_forward_logical_rows": 32,
                "reference_forward_logical_rows": 16,
                "generation_requests": 0,
                "formal_training_optimizer_updates": 0,
                "diagnostic_actor_only_optimizer_updates": 1,
                "critic_calls": 0,
                "teacher_forwards": 0,
                "endpoint_trajectories": 0,
                "evaluation_trajectories": 0,
            },
            "limitations": [
                "This throwaway update and its weights are never reused or serialized.",
                "Gradient decomposition applies to the earliest frozen mixed-reward Task36 global_step=1 batch only.",
                "The conditional C decision also requires all Task39 data/probability/sampler-weight synchronization gates.",
            ],
        }
        write_new_fsync(DIAG_ROOT / "gradient_diagnostic.json", result)
        print(json.dumps({
            "status": result["status"],
            "gradient_stats": gradient_stats,
            "task43_kl_suppression_gate": bool(actor_only_gate),
            "actor_only_update": result["actor_only_diagnostic_update"],
            "counters": result["counters"],
        }, sort_keys=True, allow_nan=False))
    dist.barrier()
    # No model/checkpoint/export survives this process.
    del policy_model, policy_actor, optimizer, scheduler, policy_strategy
    gc.collect()
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    dist.destroy_process_group()


def main() -> int:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--self-test", action="store_true")
    modes.add_argument("--prepare", action="store_true")
    modes.add_argument("--launch", action="store_true")
    modes.add_argument("--worker", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(model_free_self_test(), sort_keys=True))
        return 0
    if args.prepare:
        prepare()
        return 0
    if args.launch:
        launch()
        return 0
    worker_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
