#!/usr/bin/env python3
"""Model-free import-origin and hash preflight for the frozen TASK03 runtime."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any


SKYRL_MODULES = {
    "skyrl_train.distributed.fsdp_strategy": "fsdp_strategy.py",
    "skyrl_train.distributed.fsdp_utils": "fsdp_utils.py",
    "skyrl_train.workers.fsdp.fsdp_worker": "fsdp_worker.py",
    "skyrl_train.models": "models.py",
    "skyrl_train.trainer": "trainer.py",
    "skyrl_train.inference_engines.vllm.vllm_engine": "vllm_engine.py",
    "skyrl_train.workers.worker": "worker.py",
}
TERMINAL_MODULES = {
    "terminal_rlsd": "__init__.py",
    "terminal_rlsd.advantages": "advantages.py",
    "terminal_rlsd.alignment": "alignment.py",
    "terminal_rlsd.hierarchical_credit": "hierarchical_credit.py",
    "terminal_rlsd.hindsight_credit": "hindsight_credit.py",
    "terminal_rlsd.provenance": "provenance.py",
    "terminal_rlsd.termigen_env": "termigen_env.py",
    "terminal_rlsd.termigen_skyrl_env": "termigen_skyrl_env.py",
    "terminal_rlsd.turn_credit": "turn_credit.py",
}


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    manifest_path = root / "manifests/task03_premodel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "STAGED_PENDING_GITHUB_REVERSE_VERIFICATION":
        raise RuntimeError("unexpected TASK03 premodel package status")
    source_inputs = manifest["source_inputs"]
    runtime = source_inputs["effective_skyrl_runtime"]
    terminal = source_inputs["effective_terminal_rlsd_overlay"]
    plan = manifest["effective_runtime_import_plan"]
    expected_path = os.pathsep.join(plan["pythonpath_order"])
    if os.environ.get("PYTHONPATH", "") != expected_path:
        raise RuntimeError("runtime preflight PYTHONPATH does not exactly match the frozen order")
    if platform.python_version() != "3.12.14":
        raise RuntimeError(f"expected Python 3.12.14, got {platform.python_version()}")
    if Path(sys.executable).resolve() != Path(source_inputs["runtime"]["python"]).resolve():
        raise RuntimeError("runtime preflight interpreter is not the pinned Python executable")
    for directory in plan["pythonpath_order"]:
        if not Path(directory).is_dir():
            raise RuntimeError(f"frozen runtime import directory missing: {directory}")

    origins: dict[str, dict[str, Any]] = {}
    for module_name, basename in SKYRL_MODULES.items():
        spec = importlib.util.find_spec(module_name)
        if spec is None or not spec.origin:
            raise RuntimeError(f"cannot resolve frozen SkyRL module: {module_name}")
        item = runtime[basename]
        origin = Path(spec.origin).resolve(strict=True)
        expected = Path(item["path"]).resolve(strict=True)
        if origin != expected or sha_file(origin) != item["sha256"]:
            raise RuntimeError(f"effective SkyRL import origin/hash mismatch: {module_name}: {origin}")
        origins[module_name] = {"path": str(origin), "sha256": item["sha256"]}

    for module_name, basename in TERMINAL_MODULES.items():
        spec = importlib.util.find_spec(module_name)
        if spec is None or not spec.origin:
            raise RuntimeError(f"cannot resolve frozen terminal_rlsd module: {module_name}")
        item = terminal[basename]
        origin = Path(spec.origin).resolve(strict=True)
        expected = (root / "runtime/terminal_overlay/terminal_rlsd" / basename).resolve(strict=True)
        if origin != expected or sha_file(origin) != item["sha256"]:
            raise RuntimeError(f"effective terminal_rlsd import origin/hash mismatch: {module_name}: {origin}")
        origins[module_name] = {"path": str(origin), "sha256": item["sha256"]}

    local_modules = {
        "formal_v22_stage0a_action_format": root / "runtime/formal_v22_stage0a_action_format.py",
        "n20_termigen_adapter": root / "runtime/n20_termigen_adapter.py",
        "turn_credit_pilot_train": root / "runtime/turn_credit_pilot_train.py",
        "task03_optimizer_contract": root / "runtime/task03_optimizer_contract.py",
    }
    for module_name, expected in local_modules.items():
        spec = importlib.util.find_spec(module_name)
        if spec is None or not spec.origin:
            raise RuntimeError(f"cannot resolve TASK03 local runtime module: {module_name}")
        origin = Path(spec.origin).resolve(strict=True)
        expected = expected.resolve(strict=True)
        if origin != expected:
            raise RuntimeError(f"TASK03 local module shadowed by another path: {module_name}: {origin}")
        rel = origin.relative_to(root).as_posix()
        frozen = manifest["artifacts"]["files"].get(rel)
        if not frozen or sha_file(origin) != frozen["sha256"]:
            raise RuntimeError(f"TASK03 local module hash mismatch: {module_name}")
        origins[module_name] = {"path": str(origin), "sha256": frozen["sha256"]}

    package_names = ("torch", "transformers", "vllm", "ray", "pyarrow", "hydra-core", "omegaconf")
    versions = {name: importlib.metadata.version(name) for name in package_names}
    result = {
        "status": "TASK03_RUNTIME_IMPORT_PREFLIGHT_PASS",
        "root": str(root),
        "premodel_manifest_sha256": sha_file(manifest_path),
        "python": str(Path(sys.executable).resolve()),
        "python_version": platform.python_version(),
        "pythonpath": plan["pythonpath_order"],
        "package_versions": versions,
        "resolved_import_origins": origins,
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "model_instantiated": False,
        "status_scope": "IMPORT_SPEC_AND_SOURCE_HASH_ONLY_NO_MODEL_OR_FORWARD",
    }
    payload = (json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(args.output), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        try:
            with os.fdopen(fd, "wb", closefd=False) as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
        finally:
            os.close(fd)
    print(payload.decode("utf-8"), end="")


if __name__ == "__main__":
    main()
