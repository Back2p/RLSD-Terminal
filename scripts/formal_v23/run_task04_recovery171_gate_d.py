#!/usr/bin/env python3
"""Qualify exact V5 Python/environment/bootstrap/trainer imports without models."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
V5_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
RUN_ROOT = TASK04_ROOT / "runs/lr_low_recovery169_v5"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exclusive(path: Path, payload: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise RuntimeError(f"Gate D evidence already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


PROBE = r'''
import ast, importlib, importlib.util, inspect, json, os, runpy, sys
from pathlib import Path

task04_root = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
task03_root = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
bundle = Path(os.environ["TASK04_PROTOCOL171_BUNDLE_ROOT"]).resolve(strict=True)
evidence_runtime = bundle / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/runtime"
bootstrap = evidence_runtime / "task04_train_bootstrap.py"
trainer_source = task03_root / "runtime/turn_credit_pilot_train.py"
if Path.cwd() != task04_root:
    raise RuntimeError(f"wrong working directory: {Path.cwd()}")
expected_pythonpath = [str(evidence_runtime), str(task03_root / "runtime"), str(task03_root / "runtime/terminal_overlay"),
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train",
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts",
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts",
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src",
    "/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train",
    "/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"]
observed_pythonpath = os.environ["PYTHONPATH"].split(os.pathsep)
if observed_pythonpath != expected_pythonpath:
    raise RuntimeError("effective PYTHONPATH differs from the frozen ordered Protocol167 contract")
if any(not Path(path).is_dir() for path in observed_pythonpath):
    missing = [path for path in observed_pythonpath if not Path(path).is_dir()]
    raise RuntimeError(f"one or more frozen PYTHONPATH entries are missing: {missing}")
if os.environ.get("PYTORCH_CUDA_ALLOC_CONF") != "expandable_segments:True" or os.environ.get("PYTHONUNBUFFERED") != "1" or os.environ.get("TASK04_LR_ARM") != "LR-LOW":
    raise RuntimeError("frozen V5 trainer environment variables differ")
if os.environ.get("TASK03_TRAINER_SOURCE") != str(trainer_source):
    raise RuntimeError("TASK03_TRAINER_SOURCE differs from frozen source path")

# Match script execution's sys.path[0], then reproduce bootstrap's exact
# common-runtime insertion before resolving the unique LOW contract.
if not sys.path:
    raise RuntimeError("Python import path is unexpectedly empty")
sys.path[0] = str(evidence_runtime)
bootstrap_ns = runpy.run_path(str(bootstrap), run_name="task04_protocol171_bootstrap_probe")
sys.path.insert(0, str(evidence_runtime))
contract = importlib.import_module("task04_lr_low_optimizer_contract")
contract_path = evidence_runtime / "task04_lr_low_optimizer_contract.py"
if Path(contract.__file__).resolve(strict=True) != contract_path.resolve(strict=True):
    raise RuntimeError(f"unique LOW contract resolved from the wrong path: {contract.__file__}")
parameters = [p for p in inspect.signature(contract.projected_free_bytes).parameters.values()
    if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)]
if len(parameters) != 2 or tuple(contract.MILESTONE_STEPS) != (10,) or contract.FUTURE_ARM_PAIRS != 1:
    raise RuntimeError("unique LOW optimizer/reservation contract changed")

trainer_spec = importlib.util.find_spec("turn_credit_pilot_train")
if trainer_spec is None or trainer_spec.origin is None or Path(trainer_spec.origin).resolve(strict=True) != trainer_source.resolve(strict=True):
    raise RuntimeError(f"TASK03 trainer module resolves from an unexpected path: {None if trainer_spec is None else trainer_spec.origin}")
trainer_tree = ast.parse(trainer_source.read_text(encoding="utf-8"), filename=str(trainer_source))
top_level_imports = []
for node in trainer_tree.body:
    if isinstance(node, ast.Import):
        top_level_imports.extend(alias.name.split(".")[0] for alias in node.names)
    elif isinstance(node, ast.ImportFrom) and node.module:
        top_level_imports.append(node.module.split(".")[0])
non_stdlib = sorted(set(name for name in top_level_imports if name not in sys.stdlib_module_names and name != "__future__"))
if non_stdlib:
    raise RuntimeError(f"unexpected non-stdlib top-level trainer imports: {non_stdlib}")
trainer = importlib.import_module("turn_credit_pilot_train")
if Path(trainer.__file__).resolve(strict=True) != trainer_source.resolve(strict=True):
    raise RuntimeError("TASK03 trainer import was shadowed")

# Confirm deferred runtime dependency names resolve against the full frozen
# path without importing/initializing any model/runtime package.
runtime_modules = ("torch", "ray", "vllm", "torchdata", "omegaconf", "hydra", "skyrl_train", "skyrl_gym", "terminal_rlsd", "formal_v22_stage0a_action_format")
resolution = {}
for name in runtime_modules:
    spec = importlib.util.find_spec(name)
    resolution[name] = None if spec is None else (spec.origin or next(iter(spec.submodule_search_locations or []), None))
missing = sorted(name for name, origin in resolution.items() if origin is None)
if missing:
    raise RuntimeError(f"frozen runtime modules are unresolved: {missing}")

heavy = sorted(name for name in ("torch", "ray", "vllm", "transformers") if name in sys.modules)
if heavy:
    raise RuntimeError(f"model/runtime modules were imported during Gate D: {heavy}")
compat_builder = bootstrap_ns.get("build_lr_low_compat_trainer_bytes")
if not callable(compat_builder):
    raise RuntimeError("frozen bootstrap compatibility builder is absent")
compat_bytes = compat_builder(trainer_source.read_bytes())
if compat_bytes.count(b"from task04_lr_low_optimizer_contract import") != 2 or b"from task03_optimizer_contract import" in compat_bytes:
    raise RuntimeError("exact-two trainer contract import replacement changed")
print(json.dumps({"status":"TASK04_RECOVERY171_GATE_D_RUNTIME_IMPORT_PROBE_PASS","cwd":str(Path.cwd()),
    "pythonpath":observed_pythonpath,"pythonpath_count":len(observed_pythonpath),"bootstrap":str(bootstrap),
    "bootstrap_loaded_without_main":True,"optimizer_contract_path":str(Path(contract.__file__).resolve()),
    "optimizer_contract_positional_parameters":len(parameters),"milestone_steps":list(contract.MILESTONE_STEPS),
    "future_arm_pairs":contract.FUTURE_ARM_PAIRS,"task03_trainer_path":str(Path(trainer.__file__).resolve()),
    "trainer_top_level_imports":sorted(set(top_level_imports)),"runtime_module_resolution":resolution,
    "compat_trainer_sha256":__import__("hashlib").sha256(compat_bytes).hexdigest(),
    "compat_import_replacements":2,"heavy_modules_loaded":heavy},sort_keys=True))
'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--attestation", type=Path, required=True)
    args = parser.parse_args()
    bundle = args.bundle_root.resolve(strict=True)
    inventory = args.inventory.resolve(strict=True)
    if socket.gethostname() != "lh4090-node031" or not PYTHON.is_file() or not os.access(PYTHON, os.X_OK):
        raise SystemExit("Protocol171 Gate D requires pinned Python on lh4090-node031")
    if V5_AUTH.exists() or V5_AUTH.is_symlink() or RUN_ROOT.exists() or RUN_ROOT.is_symlink():
        raise SystemExit("Protocol171 Gate D requires official V5 authorization and run root absent")
    sys.path.insert(0, str(bundle / "scripts/formal_v23"))
    sys.path.insert(0, str(bundle / EVIDENCE_REL / "runtime"))
    from task04_lr_low_recovery171_runtime_env import build_trainer_environment
    from verify_task04_recovery171_bundle import verify_bundle

    bundle_report = verify_bundle(bundle, inventory, args.source_commit)
    env_report_path = bundle / EVIDENCE_REL / "manifests/task04_lr_low_recovery171_runtime_environment_diff.json"
    env_report = json.loads(env_report_path.read_text(encoding="utf-8"))
    env = build_trainer_environment(os.environ, bundle_root=bundle)
    env["TASK04_PROTOCOL171_BUNDLE_ROOT"] = str(bundle)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    command = [str(PYTHON), "-B", "-c", PROBE]
    result = subprocess.run(command, cwd="/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01", env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"Gate D exact-environment import probe failed: {result.stdout}\n{result.stderr}")
    probe = json.loads(result.stdout.strip().splitlines()[-1])
    if probe.get("status") != "TASK04_RECOVERY171_GATE_D_RUNTIME_IMPORT_PROBE_PASS":
        raise SystemExit("Gate D runtime probe status mismatch")
    if V5_AUTH.exists() or V5_AUTH.is_symlink() or RUN_ROOT.exists() or RUN_ROOT.is_symlink():
        raise SystemExit("Gate D created official V5 authorization or run root")
    payload = {
        "status": "TASK04_RECOVERY171_GATE_D_RUNTIME_IMPORT_PASS",
        "protocol": 171,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "python": sys.version.split()[0],
        "pinned_python_path": str(PYTHON),
        "source_git_commit": args.source_commit,
        "bundle_inventory_sha256": sha256_file(inventory),
        "bundle_verified_file_count": bundle_report["verified_file_count"],
        "runtime_environment_report_sha256": sha256_file(env_report_path),
        "runtime_environment_status": env_report["status"],
        "runtime_probe": probe,
        "command": command,
        "cwd": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01",
        "v5_authorization_created": False,
        "run_root_created": False,
        "model_free": True,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    encoded = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    write_exclusive(args.attestation, encoded)
    print(json.dumps({**payload, "attestation_sha256": hashlib.sha256(encoded).hexdigest()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
