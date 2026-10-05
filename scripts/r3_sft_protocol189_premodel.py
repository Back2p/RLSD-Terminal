#!/usr/bin/env python3
"""Protocol189 model-free rehearsal of the real R3 trainer pre-model path.

This command has no training, endpoint, authorization, or retry mode. It
validates the exact pinned inputs, then runs four CPU/Gloo ranks through the
real ``r3_train_sft.train()`` implementation and stops at the AST-identified
line immediately before ``AutoTokenizer.from_pretrained``.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from typing import Any


EXPECTED_HOST = "lh4090-node031"
EXPECTED_BASE_COMMIT = "35cd6df836a0ded088a5f9dc01c8762868f8e60a"
EXPECTED_RUNTIME = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
R3_ROOT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002")
P187_RUN_ROOT = R3_ROOT / "runs/sft_attempt05_selective_logits_seed17_3epoch"
P187_RUN_STARTED_SHA256 = "3ff3de56af084ff96d9559b91bca5501415d7eaf72d8126946356ea9ee11f677"
P187_BINDING_SHA256 = "bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae"
P189_RUN_ROOT = R3_ROOT / "runs/sft_protocol189_selective_logits_seed17_3epoch"
P189_ENDPOINT_ROOT = R3_ROOT / "runs/endpoint_sft_protocol189_u15_seed17_eval40"
P189_STATUS_ROOT = R3_ROOT / "status_protocol189_premodel_20261005"
P189_SCRATCH_RUN_ROOT = P189_STATUS_ROOT / "dryrun_scratch_run_root"
P189_EXECUTION_BINDING = (
    R3_ROOT / "protocol189_premodel_20261005/execution_manifest_protocol189.json"
)
PINNED_PROJECT_SOURCE = R3_ROOT / "source"
EXPECTED_TRAINING_MANIFEST_SHA256 = "e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336"
EXPECTED_TRAINING_JSONL_SHA256 = "ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507"
EXPECTED_MODEL_INVENTORY_SHA256 = "3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d"
EXPECTED_MODEL_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
EXPECTED_ENDPOINT_MANIFEST_SHA256 = "4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def require_absent(path: Path, label: str) -> None:
    if path.is_symlink() or path.exists():
        raise FileExistsError(f"{label} must be absent; refusing reuse: {path}")


def write_new_json(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def require_exact_binding(observed: dict[str, Any], expected: dict[str, Any]) -> None:
    if observed != expected:
        mismatches = sorted(
            key for key in set(observed) | set(expected) if observed.get(key) != expected.get(key)
        )
        raise RuntimeError(f"Protocol189 operational binding differs at keys: {mismatches}")


def build_protocol189_binding(trainer: Any, legacy_binding_path: Path) -> dict[str, Any]:
    if legacy_binding_path.is_symlink() or not legacy_binding_path.is_file():
        raise RuntimeError("preserved Protocol187 binding is missing or unsafe")
    legacy_sha = sha256_file(legacy_binding_path)
    if legacy_sha != P187_BINDING_SHA256:
        raise RuntimeError("preserved Protocol187 sidecar hash differs from its immutable record")

    for path, expected, label in (
        (trainer.MANIFEST, EXPECTED_TRAINING_MANIFEST_SHA256, "training manifest"),
        (trainer.JSONL, EXPECTED_TRAINING_JSONL_SHA256, "training JSONL"),
        (trainer.MODEL_INVENTORY, EXPECTED_MODEL_INVENTORY_SHA256, "Qwen3-8B inventory"),
        (trainer.MODEL_DIR / "config.json", EXPECTED_MODEL_CONFIG_SHA256, "Qwen3-8B config"),
        (trainer.ENDPOINT_MANIFEST, EXPECTED_ENDPOINT_MANIFEST_SHA256, "endpoint manifest"),
    ):
        if path.is_symlink() or not path.is_file() or sha256_file(path) != expected:
            raise RuntimeError(f"frozen {label} is missing, unsafe, or has changed bytes")

    manifest = json.loads(trainer.MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("r3_execution_commit") != EXPECTED_BASE_COMMIT:
        raise RuntimeError("training manifest does not retain the frozen Protocol187 base commit")
    if manifest.get("training_config") != trainer.TRAINING_CONFIG:
        raise RuntimeError("Protocol189 training configuration differs from the frozen training manifest")
    if trainer.canonical_sha(trainer.TRAINING_CONFIG) != "45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5":
        raise RuntimeError("Protocol189 training configuration canonical hash changed")
    if manifest.get("execution_source_sha256") != trainer.frozen_base_execution_source_hashes(manifest):
        raise RuntimeError("frozen base-source hashes differ from the original manifest")
    base_evidence = trainer.verify_base_endpoint_evidence()
    runtime = trainer.runtime_identity()
    source_hashes = trainer.execution_source_hashes()
    return {
        "status": "R3_PROTOCOL189_EXECUTION_BINDING_FROZEN",
        "protocol": "Protocol189",
        "base_commit": EXPECTED_BASE_COMMIT,
        "legacy_protocol187_binding_sha256": legacy_sha,
        "original_training_manifest_sha256": EXPECTED_TRAINING_MANIFEST_SHA256,
        "training_jsonl_sha256": EXPECTED_TRAINING_JSONL_SHA256,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY_SHA256,
        "model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST_SHA256,
        "base_endpoint_evidence_sha256": base_evidence,
        "training_config": trainer.TRAINING_CONFIG,
        "training_config_canonical_sha256": trainer.canonical_sha(trainer.TRAINING_CONFIG),
        "runtime_identity": runtime,
        "execution_source_sha256": source_hashes,
        "premodel_executor_sha256": sha256_file(Path(__file__)),
        "premodel_worker_sha256": sha256_file(Path(__file__).with_name("r3_sft_protocol189_premodel_worker.py")),
    }


def attach_protocol189_binding(trainer: Any) -> dict[str, Any]:
    """Bind the unchanged trainer to a new, exact Protocol189 sidecar.

    The legacy Protocol187 sidecar stays untouched. This adapter is only for
    the Protocol189 rehearsal process; it is not a training authorization.
    """
    legacy_path = Path(trainer.PROTOCOL187_EXECUTION_MANIFEST)
    if P189_EXECUTION_BINDING.is_symlink() or not P189_EXECUTION_BINDING.is_file():
        raise RuntimeError("Protocol189 execution sidecar is missing or unsafe")
    expected = build_protocol189_binding(trainer, legacy_path)
    observed = json.loads(P189_EXECUTION_BINDING.read_text(encoding="utf-8"))
    require_exact_binding(observed, expected)
    trainer.PROTOCOL187_EXECUTION_MANIFEST = P189_EXECUTION_BINDING

    def validate_binding(manifest: dict[str, Any]) -> dict[str, Any]:
        current = build_protocol189_binding(trainer, legacy_path)
        stored = json.loads(P189_EXECUTION_BINDING.read_text(encoding="utf-8"))
        require_exact_binding(stored, current)
        if manifest.get("r3_execution_commit") != EXPECTED_BASE_COMMIT:
            raise RuntimeError("Protocol189 binding received a manifest for another base commit")
        return stored

    trainer.load_protocol187_execution_binding = validate_binding
    return observed


def create_protocol189_binding(trainer: Any) -> dict[str, Any]:
    """Create the distinct operational binding once; never rewrite it."""
    legacy_path = Path(trainer.PROTOCOL187_EXECUTION_MANIFEST)
    if P189_EXECUTION_BINDING.is_symlink() or P189_EXECUTION_BINDING.exists():
        raise FileExistsError("Protocol189 execution binding already exists; refusing overwrite")
    binding = build_protocol189_binding(trainer, legacy_path)
    write_new_json(P189_EXECUTION_BINDING, binding)
    return attach_protocol189_binding(trainer)


def load_trainer(project_root: Path) -> Any:
    scripts = project_root / "scripts"
    source_paths = [str(scripts), str(PINNED_PROJECT_SOURCE), str(project_root / "src")]
    for source_path in reversed(source_paths):
        if source_path in sys.path:
            sys.path.remove(source_path)
        sys.path.insert(0, source_path)
    import r3_train_sft as trainer

    if Path(trainer.__file__).resolve() != scripts / "r3_train_sft.py":
        raise RuntimeError("import resolved a trainer outside the isolated Protocol189 checkout")
    return trainer


def safe_job_environment(project_root: Path) -> dict[str, str]:
    allowed = (
        "HOME", "PATH", "LANG", "LC_ALL", "LD_LIBRARY_PATH", "CUDA_HOME",
        "CUDA_PATH", "NCCL_SOCKET_IFNAME", "NCCL_IB_DISABLE", "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
    )
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    env["PATH"] = os.environ.get(
        "PATH", "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin:/usr/local/bin:/usr/bin:/bin"
    )
    env["HOME"] = os.environ.get("HOME", str(Path.home()))
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    env["PYTHONPATH"] = os.pathsep.join(
        [str(project_root / "scripts"), str(PINNED_PROJECT_SOURCE), str(project_root / "src")]
    )
    if os.environ.get("PYTORCH_ALLOC_CONF"):
        raise RuntimeError("unexpected allocator environment conflicts with frozen attempt05 profile")
    return env


def immutable_preflight(project_root: Path) -> dict[str, Any]:
    if socket.gethostname() != EXPECTED_HOST:
        raise RuntimeError(f"expected host {EXPECTED_HOST}, got {socket.gethostname()}")
    if Path(os.path.abspath(sys.executable)) != Path(EXPECTED_RUNTIME):
        raise RuntimeError(f"expected pinned Python {EXPECTED_RUNTIME}, got {sys.executable}")
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=project_root, check=True, capture_output=True, text=True
    ).stdout.strip()
    if commit != EXPECTED_BASE_COMMIT:
        raise RuntimeError(f"isolated worktree HEAD mismatch: {commit}")

    trainer = load_trainer(project_root)
    if trainer.PROJECT_ROOT.resolve() != project_root.resolve():
        raise RuntimeError("trainer PROJECT_ROOT differs from the isolated detached-base checkout")
    if trainer.TRAINING_CONFIG.get("seed") != 17 or trainer.MODEL_DIR != Path(
        "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B"
    ):
        raise RuntimeError("frozen model or seed identity differs from Protocol187")

    # The old Protocol187 sidecar is immutable, but Protocol188 added the
    # run-root helper to the runtime source hash contract. Protocol189 seals a
    # distinct exact binding instead of weakening or rewriting the old one.
    legacy_binding_path = Path(trainer.PROTOCOL187_EXECUTION_MANIFEST)
    if legacy_binding_path.is_symlink() or not legacy_binding_path.is_file():
        raise RuntimeError("preserved Protocol187 sidecar is missing or unsafe")
    if sha256_file(legacy_binding_path) != P187_BINDING_SHA256:
        raise RuntimeError("preserved Protocol187 sidecar hash changed")

    require_absent(P189_EXECUTION_BINDING, "new Protocol189 execution binding")
    original_run_dir = trainer.RUN_DIR
    trainer.RUN_DIR = P189_RUN_ROOT
    try:
        host_audit = trainer.live_host_audit()
    finally:
        trainer.RUN_DIR = original_run_dir
    if not host_audit.get("output_root_absent"):
        raise RuntimeError("Protocol189 training output root is not absent in the fresh host audit")

    binding = create_protocol189_binding(trainer)
    # This is the same full frozen-data verifier reached by train(). It hashes
    # the inventory-listed Qwen files but never loads/deserializes weights.
    manifest, rows = trainer.load_data()
    if len(rows) != 19:
        raise RuntimeError(f"expected the frozen 19-row training set, got {len(rows)}")
    base_hashes = trainer.verify_base_endpoint_evidence()
    if trainer.PREFLIGHT.is_symlink() or not trainer.PREFLIGHT.is_file():
        raise RuntimeError("existing immutable Protocol187 model-free preflight is missing/unsafe")
    old_preflight = json.loads(trainer.PREFLIGHT.read_text(encoding="utf-8"))
    if old_preflight.get("status") != "R3_SFT_MODEL_FREE_PRELAUNCH_PASS":
        raise RuntimeError("preserved Protocol187 preflight is not a PASS record")

    if P187_RUN_ROOT.is_symlink() or not P187_RUN_ROOT.is_dir():
        raise RuntimeError("preserved Protocol187 attempt05 root is missing or unsafe")
    old_entries = sorted(path.name for path in P187_RUN_ROOT.iterdir())
    if old_entries != ["RUN_STARTED.json", "exports", "metrics"]:
        raise RuntimeError(f"Protocol187 attempt05 root differs from its preserved sealed tree: {old_entries}")
    for directory_name in ("exports", "metrics"):
        directory = P187_RUN_ROOT / directory_name
        if directory.is_symlink() or not directory.is_dir() or any(directory.iterdir()):
            raise RuntimeError(f"Protocol187 historical {directory_name} directory is not empty/regular")
    old_marker = P187_RUN_ROOT / "RUN_STARTED.json"
    if old_marker.is_symlink() or sha256_file(old_marker) != P187_RUN_STARTED_SHA256:
        raise RuntimeError("Protocol187 attempt05 RUN_STARTED marker changed")

    require_absent(P189_RUN_ROOT, "new Protocol189 SFT run root")
    require_absent(P189_ENDPOINT_ROOT, "new Protocol189 endpoint root")
    require_absent(P189_STATUS_ROOT, "new Protocol189 model-free status root")

    observed_inputs = {
        "training_manifest_sha256": trainer.sha_file(trainer.MANIFEST),
        "training_jsonl_sha256": trainer.sha_file(trainer.JSONL),
        "model_inventory_sha256": trainer.sha_file(trainer.MODEL_INVENTORY),
        "model_config_sha256": trainer.sha_file(trainer.MODEL_DIR / "config.json"),
        "endpoint_manifest_sha256": trainer.sha_file(trainer.ENDPOINT_MANIFEST),
        "protocol189_execution_binding_sha256": sha256_file(P189_EXECUTION_BINDING),
        "legacy_protocol187_binding_sha256": P187_BINDING_SHA256,
        "base_endpoint_evidence_sha256": base_hashes,
    }
    return {
        "host": socket.gethostname(),
        "python": trainer.runtime_identity(),
        "project_root": str(project_root),
        "base_commit": commit,
        "trainer_sha256": sha256_file(Path(trainer.__file__)),
        "run_root_helper_sha256": sha256_file(project_root / "scripts/r3_sft_run_root.py"),
        "dryrun_worker_sha256": sha256_file(Path(__file__).with_name("r3_sft_protocol189_premodel_worker.py")),
        "training_config": trainer.TRAINING_CONFIG,
        "training_config_canonical_sha256": canonical_sha(trainer.TRAINING_CONFIG),
        "training_examples": len(rows),
        "frozen_inputs": observed_inputs,
        "protocol189_execution_binding": binding,
        "preserved_protocol187_preflight_sha256": sha256_file(trainer.PREFLIGHT),
        "preserved_protocol187_run_root_entries": old_entries,
        "preserved_protocol187_empty_subdirectories": ["exports", "metrics"],
        "preserved_protocol187_run_started_sha256": P187_RUN_STARTED_SHA256,
        "protocol189_run_root_absent": True,
        "protocol189_endpoint_root_absent": True,
        "protocol189_status_root_absent": True,
        "host_audit": host_audit,
    }


def run_dryrun(project_root: Path) -> dict[str, Any]:
    binding = immutable_preflight(project_root)
    P189_STATUS_ROOT.mkdir(parents=True, exist_ok=False)
    command = [
        sys.executable,
        "-m",
        "torch.distributed.run",
        "--standalone",
        "--nnodes=1",
        "--nproc_per_node=4",
        "--max_restarts=0",
        str(Path(__file__).with_name("r3_sft_protocol189_premodel_worker.py")),
        "--status-root",
        str(P189_STATUS_ROOT),
        "--scratch-run-root",
        str(P189_SCRATCH_RUN_ROOT),
        "--intended-run-root",
        str(P189_RUN_ROOT),
        "--intended-endpoint-root",
        str(P189_ENDPOINT_ROOT),
    ]
    env = safe_job_environment(project_root)
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["R3_PROTOCOL189_MODE"] = "PREMODEL_DRY_RUN_ONLY"
    started = time.monotonic()
    child = subprocess.Popen(
        command,
        cwd=project_root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    try:
        output, _ = child.communicate(timeout=300)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGTERM)
        try:
            output, _ = child.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            output, _ = child.communicate()
        log_path = P189_STATUS_ROOT / "torchrun_output.log"
        log_path.write_text(output, encoding="utf-8")
        write_new_json(
            P189_STATUS_ROOT / "DRYRUN_FAILURE.json",
            {
                "status": "R3_SFT_PROTOCOL189_PREMODEL_DRYRUN_TIMEOUT",
                "command": command,
                "elapsed_seconds": time.monotonic() - started,
                "model_loads": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
                "output_log_sha256": sha256_file(log_path),
            },
        )
        raise TimeoutError("four-rank Protocol189 pre-model rehearsal timed out; evidence preserved")

    log_path = P189_STATUS_ROOT / "torchrun_output.log"
    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(output)
        handle.flush()
        os.fsync(handle.fileno())
    if child.returncode != 0:
        write_new_json(
            P189_STATUS_ROOT / "DRYRUN_FAILURE.json",
            {
                "status": "R3_SFT_PROTOCOL189_PREMODEL_DRYRUN_FAILED",
                "returncode": child.returncode,
                "elapsed_seconds": time.monotonic() - started,
                "output_log_sha256": sha256_file(log_path),
                "model_loads": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
            },
        )
        raise RuntimeError(f"four-rank model-free rehearsal failed; see {log_path}")

    ranks = []
    for rank in range(4):
        path = P189_STATUS_ROOT / f"rank{rank}.json"
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"missing/unsafe worker attestation: {path}")
        ranks.append(json.loads(path.read_text(encoding="utf-8")))
    if [row.get("rank") for row in ranks] != [0, 1, 2, 3]:
        raise RuntimeError("worker rank attestations are incomplete or out of order")
    expected_status = "R3_SFT_PROTOCOL189_PREMODEL_BOUNDARY_REACHED"
    if any(row.get("status") != expected_status for row in ranks):
        raise RuntimeError("one or more worker ranks failed before the pre-model boundary")
    if any(
        row.get("world_size") != 4
        or row.get("first_loader_owner") != "AutoTokenizer"
        or not row.get("source_boundary_reached")
        or not row.get("run_root_claim_broadcast_passed")
        or row.get("requested_backend") != "nccl"
        or row.get("actual_backend") != "gloo"
        or not row.get("cuda_set_device_intercepted")
        or row.get("cuda_initialized")
        or row.get("tokenizer_from_pretrained_calls") != 0
        or row.get("qwen_from_pretrained_calls") != 0
        or row.get("real_run_started_marker")
        or not row.get("synthetic_root_claim_marker")
        or any(row.get(key) != 0 for key in (
            "model_loads", "model_forwards", "generation_requests", "optimizer_updates",
            "critic_calls", "teacher_forwards", "endpoint_trajectories"
        ))
        for row in ranks
    ):
        raise RuntimeError("one or more rank attestations violate the model-free boundary contract")

    trainer = load_trainer(project_root)
    original_run_dir = trainer.RUN_DIR
    trainer.RUN_DIR = P189_RUN_ROOT
    try:
        post_audit = trainer.live_host_audit()
    finally:
        trainer.RUN_DIR = original_run_dir
    scratch_entries = sorted(path.name for path in P189_SCRATCH_RUN_ROOT.iterdir())
    if scratch_entries != ["PREMODEL_DRYRUN_ROOT_CLAIMED.json", "exports", "metrics"]:
        raise RuntimeError(f"dry-run scratch tree has unexpected contents: {scratch_entries}")
    if (P189_SCRATCH_RUN_ROOT / "RUN_STARTED.json").exists():
        raise RuntimeError("dry-run created a real RUN_STARTED marker")
    if P189_RUN_ROOT.exists() or P189_ENDPOINT_ROOT.exists():
        raise RuntimeError("dry-run touched a real Protocol189 experiment root")

    attestation = {
        "status": "R3_SFT_PROTOCOL189_REAL_TRAIN_PATH_PREMODEL_DRYRUN_PASS",
        "protocol": "Protocol189",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        **binding,
        "command": command,
        "environment_overrides": {"CUDA_VISIBLE_DEVICES": "", "R3_PROTOCOL189_MODE": "PREMODEL_DRY_RUN_ONLY"},
        "rank_attestations": ranks,
        "rank_count": len(ranks),
        "actual_trainer_function_executed": True,
        "stop_boundary": "immediately before AutoTokenizer.from_pretrained in r3_train_sft.train",
        "qwen_checkpoint_opened": False,
        "qwen_model_constructed": False,
        "tokenizer_loaded": False,
        "post_host_audit": post_audit,
        "dryrun_scratch_entries": scratch_entries,
        "elapsed_seconds": time.monotonic() - started,
        "torchrun_output_sha256": sha256_file(log_path),
        "model_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
        "execution_authorization_created": False,
        "dispatch_claim_created": False,
    }
    write_new_json(P189_STATUS_ROOT / "premodel_dryrun_attestation.json", attestation)
    print(json.dumps(attestation, sort_keys=True), flush=True)
    return attestation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--dry-run-before-model-load", action="store_true")
    args = parser.parse_args()
    if not args.dry_run_before_model_load:
        parser.error("Protocol189 exposes only --dry-run-before-model-load")
    run_dryrun(args.project_root.resolve())


if __name__ == "__main__":
    main()
