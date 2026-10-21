"""Task114 isolated Transformers 4.53.0 FSDP-v1 runtime binding.

Builds an immutable source overlay outside the repository and verifies the same
Trainer source in the parent and each torchrun child via sitecustomize. This
module does not load a model, initialize CUDA, create claims, or dispatch work.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import argparse
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
TASK114_ROOT = HERE.parent
HANDOFF = TASK114_ROOT.parent
REPO_ROOT = HANDOFF.parent
CONFIG_PATH = TASK114_ROOT / "config" / "task114_fsdp_v1_runtime.json"
BINDING_ENV = "TASK114_RUNTIME_BINDING_JSON"
ENFORCE_ENV = "TASK114_RUNTIME_ENFORCE"
RUN_ROOT_ENV = "TASK114_RUN_ROOT"
BASE_SHA = "59bfefda3c026dbf3c05ba1ff235ca2b9e044bc6c2c4f0603ac165218fd7812d"
PATCH_SHA = "8eed6017af279f169270889a13daecb4aac9a10178a16497db0d82e34660d9ee"
PATCHED_SHA = "5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88"
OVERLAY_SHA = "6baace54ec6cae370cd0074079a774edb9e11d3ed7ca864ad1891be2bb05d912"
OLD_LINE = b"                    self.model = self.accelerator.prepare(self.model)"
NEW_LINE = b"                    model = self.accelerator.prepare(self.model)"
MANIFEST_NAME = "TASK114_TRANSFORMERS_OVERLAY.json"
IMPORT_RECEIPT_PREFIX = "TASK114_PRE_FORWARD_IMPORT_RANK_"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_config() -> dict[str, Any]:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    expected = {
        "schema": "TASK114_FSDP_V1_RUNTIME_BINDING_V1",
        "transformers_version": "4.53.0",
        "fsdp_version": 1,
        "base_trainer_sha256": BASE_SHA,
        "patch_sha256": PATCH_SHA,
        "patched_trainer_sha256": PATCHED_SHA,
        "overlay_inventory_sha256": OVERLAY_SHA,
        "patch_path": "handoff/task114/patches/transformers-4.53.0-fsdp-v1.patch",
        "sitecustomize_path": "handoff/task114/runtime/sitecustomize.py",
        "runtime_binding_key": "task114_fsdp_runtime",
    }
    if value != expected:
        raise ValueError("Task114 frozen FSDP runtime config mismatch")
    return value


def _tree_inventory(package_root: Path, overlay_root: Path) -> str:
    records: list[str] = []
    if not package_root.is_dir() or package_root.is_symlink():
        raise FileNotFoundError("Task114 isolated Transformers package is missing")
    for path in sorted(package_root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Task114 Transformers overlay contains symlink: {path}")
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        records.append(f"{path.relative_to(overlay_root).as_posix()}\t{sha256_file(path)}")
    if not records or "transformers/trainer.py" not in {
        row.split("\t", 1)[0] for row in records
    }:
        raise ValueError("Task114 overlay inventory is incomplete")
    return hashlib.sha256(("\n".join(records) + "\n").encode("utf-8")).hexdigest()


def _reject_symlink_tree(root: Path) -> None:
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Task114 source tree is absent or indirect: {root}")
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Task114 refuses symlink in Transformers source: {path}")


def _overlay_root_for(run_root: Path, repo_root: Path) -> Path:
    target = Path(run_root)
    if not target.is_absolute():
        raise ValueError("Task114 run root must be absolute")
    normalized = Path(os.path.abspath(str(target)))
    parent = normalized.parent
    if normalized.exists() or normalized.is_symlink():
        raise FileExistsError("Task114 refuses an existing run root")
    if not parent.is_dir() or parent.is_symlink():
        raise FileNotFoundError("Task114 run-root parent must be an existing real directory")
    parent = parent.resolve(strict=True)
    root = Path(repo_root).resolve(strict=True)
    overlay = parent / f".{normalized.name}.task114-transformers-overlay"
    if overlay.is_relative_to(root):
        raise ValueError("Task114 overlay must be outside the clean source checkout")
    return overlay


def _source_package() -> Path:
    if importlib.metadata.version("transformers") != "4.53.0":
        raise RuntimeError("Task114 requires the frozen Transformers 4.53.0 package")
    package = Path(importlib.metadata.distribution("transformers").locate_file("transformers")).resolve(strict=True)
    _reject_symlink_tree(package)
    trainer = package / "trainer.py"
    if sha256_file(trainer) != BASE_SHA:
        raise ValueError("Task114 installed Trainer does not match the frozen Task86 base SHA")
    return package


def _manifest_for(overlay: Path, inventory_sha: str) -> dict[str, Any]:
    return {
        "schema": "TASK114_TRANSFORMERS_OVERLAY_V1",
        "overlay_root": str(overlay.resolve(strict=False)),
        "transformers_version": "4.53.0",
        "base_trainer_sha256": BASE_SHA,
        "patch_sha256": PATCH_SHA,
        "patched_trainer_sha256": PATCHED_SHA,
        "overlay_inventory_sha256": inventory_sha,
        "sitecustomize_sha256": sha256_file(HERE / "sitecustomize.py"),
        "fsdp_version": 1,
    }


def _write_exclusive(path: Path, value: Mapping[str, Any]) -> str:
    payload = (json.dumps(dict(value), sort_keys=True, separators=(",", ":")) + "\n").encode()
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return hashlib.sha256(payload).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(f"Task114 required file is missing or indirect: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Task114 JSON object required: {path}")
    return value


def build_or_verify_overlay(*, run_root: Path, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Build the exact one-line overlay, or verify an identical existing overlay."""
    config = _load_config()
    overlay = _overlay_root_for(run_root, repo_root)
    patch_path = Path(repo_root).resolve(strict=True) / config["patch_path"]
    if sha256_file(patch_path) != PATCH_SHA:
        raise ValueError("Task114 patch bytes differ from the Task86 Recovery-03 patch")
    patch_bytes = patch_path.read_bytes()
    if (patch_bytes.count(OLD_LINE) != 1 or patch_bytes.count(NEW_LINE) != 1
            or b"-" + OLD_LINE not in patch_bytes or b"+" + NEW_LINE not in patch_bytes):
        raise ValueError("Task114 patch is not the exact approved single-line assignment fix")
    source_package = _source_package()
    package_root = overlay / "transformers"
    if overlay.exists() or overlay.is_symlink():
        if overlay.is_symlink() or not overlay.is_dir():
            raise FileExistsError("Task114 overlay path exists but is not a real directory")
        inventory = _tree_inventory(package_root, overlay)
        if inventory != OVERLAY_SHA:
            raise ValueError("Task114 existing overlay inventory mismatch")
        trainer = package_root / "trainer.py"
        if sha256_file(trainer) != PATCHED_SHA:
            raise ValueError("Task114 existing overlay Trainer SHA mismatch")
        sitecustomize = overlay / "sitecustomize.py"
        if sha256_file(sitecustomize) != sha256_file(HERE / "sitecustomize.py"):
            raise ValueError("Task114 existing sitecustomize differs from source")
        manifest = _read_json(overlay / MANIFEST_NAME)
        expected = _manifest_for(overlay, inventory)
        if manifest != expected:
            raise ValueError("Task114 existing overlay receipt mismatch")
    else:
        temp_root = Path(tempfile.mkdtemp(prefix=".task114-overlay-build-", dir=overlay.parent))
        try:
            package_dest = temp_root / "transformers"
            shutil.copytree(
                source_package, package_dest,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                symlinks=False,
            )
            trainer = package_dest / "trainer.py"
            original = trainer.read_bytes()
            if hashlib.sha256(original).hexdigest() != BASE_SHA or original.count(OLD_LINE) != 1:
                raise ValueError("Task114 overlay source trainer does not contain exactly one target line")
            # Keep the exact base file as an audit artifact, matching the
            # already-qualified Recovery-03 overlay inventory.
            shutil.copyfile(trainer, package_dest / "trainer.py.orig")
            trainer.write_bytes(original.replace(OLD_LINE, NEW_LINE, 1))
            if sha256_file(trainer) != PATCHED_SHA:
                raise ValueError("Task114 patched Trainer does not match the Recovery-03 SHA")
            shutil.copyfile(HERE / "sitecustomize.py", temp_root / "sitecustomize.py")
            inventory = _tree_inventory(package_dest, temp_root)
            if inventory != OVERLAY_SHA:
                raise ValueError("Task114 full overlay inventory differs from Recovery-03")
            manifest = _manifest_for(overlay, inventory)
            _write_exclusive(temp_root / MANIFEST_NAME, manifest)
            # Reserve the final path with mkdir (exclusive); never rename over
            # an existing directory or receipt.
            overlay.mkdir(mode=0o700, exist_ok=False)
            os.rename(package_dest, overlay / "transformers")
            os.rename(temp_root / "sitecustomize.py", overlay / "sitecustomize.py")
            os.rename(temp_root / MANIFEST_NAME, overlay / MANIFEST_NAME)
            temp_root.rmdir()
        except BaseException:
            if temp_root.exists() and temp_root.parent == overlay.parent:
                shutil.rmtree(temp_root)
            raise
    manifest_path = overlay / MANIFEST_NAME
    manifest = _read_json(manifest_path)
    manifest_sha = sha256_file(manifest_path)
    return {
        "schema": "TASK114_FSDP_V1_RUNTIME_BINDING_V1",
        "fsdp_version": 1,
        "transformers_version": "4.53.0",
        "overlay_root": str(overlay.resolve(strict=True)),
        "overlay_manifest_sha256": manifest_sha,
        "base_trainer_sha256": BASE_SHA,
        "patch_sha256": PATCH_SHA,
        "patched_trainer_sha256": PATCHED_SHA,
        "overlay_inventory_sha256": inventory,
        "sitecustomize_sha256": manifest["sitecustomize_sha256"],
        "runtime_config_sha256": sha256_file(CONFIG_PATH),
    }


def configure_process(binding: Mapping[str, Any], *, run_root: Path,
                      repo_root: Path = REPO_ROOT) -> None:
    """Bind environment and import the patched Trainer in the current parent."""
    overlay = Path(str(binding.get("overlay_root", ""))).resolve(strict=True)
    runtime_dir = (Path(repo_root).resolve(strict=True) / "handoff/task114/runtime").resolve(strict=True)
    for path in (str(overlay), str(runtime_dir)):
        if path in sys.path:
            sys.path.remove(path)
    sys.path.insert(0, str(runtime_dir))
    sys.path.insert(0, str(overlay))
    existing = os.environ.get("PYTHONPATH", "")
    os.environ["PYTHONPATH"] = os.pathsep.join(
        [str(overlay), str(runtime_dir), *([existing] if existing else [])])
    os.environ["FSDP_VERSION"] = "1"
    os.environ[ENFORCE_ENV] = "1"
    os.environ[RUN_ROOT_ENV] = str(Path(os.path.abspath(str(run_root))))
    os.environ[BINDING_ENV] = json.dumps(dict(binding), sort_keys=True, separators=(",", ":"))
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    verify_active_runtime()


def prepare_parent_runtime(*, run_root: Path, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    binding = build_or_verify_overlay(run_root=run_root, repo_root=repo_root)
    configure_process(binding, run_root=run_root, repo_root=repo_root)
    return binding


def _active_binding() -> dict[str, Any]:
    raw = os.environ.get(BINDING_ENV, "")
    if not raw:
        raise PermissionError("Task114 FSDP runtime binding is absent")
    value = json.loads(raw)
    if not isinstance(value, dict) or value.get("schema") != "TASK114_FSDP_V1_RUNTIME_BINDING_V1":
        raise ValueError("Task114 runtime binding schema mismatch")
    return value


def verify_active_runtime() -> dict[str, Any]:
    """Verify import source and overlay identity in a parent or torchrun child."""
    if os.environ.get(ENFORCE_ENV) != "1" or os.environ.get("FSDP_VERSION") != "1":
        raise PermissionError("Task114 requires enforced, explicit FSDP-v1 runtime mode")
    binding = _active_binding()
    _load_config()
    overlay = Path(binding["overlay_root"]).resolve(strict=True)
    if overlay.is_symlink() or not overlay.is_dir():
        raise ValueError("Task114 overlay root is absent or indirect")
    manifest_path = overlay / MANIFEST_NAME
    manifest = _read_json(manifest_path)
    if sha256_file(manifest_path) != binding.get("overlay_manifest_sha256"):
        raise ValueError("Task114 overlay manifest SHA mismatch")
    if manifest.get("overlay_root") != str(overlay):
        raise ValueError("Task114 overlay path identity mismatch")
    if manifest.get("overlay_inventory_sha256") != OVERLAY_SHA:
        raise ValueError("Task114 overlay manifest inventory mismatch")
    if _tree_inventory(overlay / "transformers", overlay) != OVERLAY_SHA:
        raise ValueError("Task114 runtime overlay inventory changed")
    if sha256_file(overlay / "transformers" / "trainer.py") != PATCHED_SHA:
        raise ValueError("Task114 patched Trainer changed")
    if sha256_file(overlay / "sitecustomize.py") != binding.get("sitecustomize_sha256"):
        raise ValueError("Task114 sitecustomize identity mismatch")
    if sha256_file(CONFIG_PATH) != binding.get("runtime_config_sha256"):
        raise ValueError("Task114 config SHA mismatch")
    if importlib.metadata.version("transformers") != "4.53.0":
        raise RuntimeError("Task114 Transformers package version mismatch")
    trainer_module = importlib.import_module("transformers.trainer")
    actual_path = Path(trainer_module.__file__).resolve(strict=True)
    expected_path = (overlay / "transformers" / "trainer.py").resolve(strict=True)
    if actual_path != expected_path or sha256_file(actual_path) != PATCHED_SHA:
        raise RuntimeError("Task114 process imported the unpatched/shared Trainer")
    from transformers import Trainer
    if Trainer.__module__ != "transformers.trainer":
        raise RuntimeError("Task114 Trainer class module identity mismatch")
    import torch
    if torch.cuda.is_initialized():
        raise RuntimeError("Task114 CPU qualification unexpectedly initialized CUDA")
    return {
        "trainer_module_path": str(actual_path),
        "trainer_sha256": sha256_file(actual_path),
        "transformers_version": "4.53.0",
        "fsdp_version": 1,
        "cuda_initialized": False,
    }


def active_runtime_binding() -> dict[str, Any]:
    """Return the runtime identity to bind into the one-shot SFT claim."""
    verify_active_runtime()
    return _active_binding()


def make_pre_forward_probe(*, run_root: Path, rank: int, world_size: int):
    """Build a once-only, fail-closed diagnostic immediately before first forward."""
    state = {"written": False}
    root = Path(run_root)

    def probe(trainer: Any, forward_model: Any) -> None:
        if state["written"]:
            return
        import torch.distributed as dist
        import transformers.trainer as trainer_module

        actual_path = Path(trainer_module.__file__).resolve(strict=True)
        plugin = getattr(getattr(trainer, "accelerator", None), "state", None)
        plugin = getattr(plugin, "fsdp_plugin", None)
        fsdp_version = getattr(plugin, "fsdp_version", None)
        observed_rank = dist.get_rank() if dist.is_available() and dist.is_initialized() else rank
        observed_world = dist.get_world_size() if dist.is_available() and dist.is_initialized() else world_size
        checks = {
            "rank_matches": observed_rank == rank,
            "world_size_matches": observed_world == world_size == 8,
            "trainer_path_matches": actual_path == (Path(_active_binding()["overlay_root"]) / "transformers/trainer.py").resolve(),
            "trainer_sha_matches": sha256_file(actual_path) == PATCHED_SHA,
            "fsdp_v1": fsdp_version == 1,
            "forward_model_is_model_wrapped": forward_model is getattr(trainer, "model_wrapped", None),
            "trainer_model_is_model_wrapped": getattr(trainer, "model", None) is getattr(trainer, "model_wrapped", None),
        }
        record = {
            "schema": "TASK114_PRE_FORWARD_DIAGNOSTIC_V1",
            "rank": int(observed_rank),
            "world_size": int(observed_world),
            "status": "READY" if all(checks.values()) else "REJECTED_BEFORE_FIRST_FORWARD",
            "trainer_module_path": str(actual_path),
            "trainer_module_sha256": sha256_file(actual_path),
            "fsdp_plugin_type": (
                f"{type(plugin).__module__}.{type(plugin).__qualname__}" if plugin is not None else None
            ),
            "fsdp_version": fsdp_version,
            "trainer_type": f"{type(trainer).__module__}.{type(trainer).__qualname__}",
            "trainer_model_type": (
                f"{type(trainer.model).__module__}.{type(trainer.model).__qualname__}"
                if getattr(trainer, "model", None) is not None else None
            ),
            "model_wrapped_type": (
                f"{type(trainer.model_wrapped).__module__}.{type(trainer.model_wrapped).__qualname__}"
                if getattr(trainer, "model_wrapped", None) is not None else None
            ),
            "forward_model_type": f"{type(forward_model).__module__}.{type(forward_model).__qualname__}",
            "object_identity_checks": checks,
        }
        if not root.is_dir() or root.is_symlink():
            raise FileNotFoundError("Task114 run root is unavailable for pre-forward diagnostics")
        path = root / f"{IMPORT_RECEIPT_PREFIX}{rank}.json"
        payload = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        state["written"] = True
        if not all(checks.values()):
            raise RuntimeError("Task114 FSDP Trainer/model binding failed before first forward")

    return probe


def runtime_binding_from_env() -> dict[str, Any]:
    return active_runtime_binding()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("prepare-overlay",), required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    binding = build_or_verify_overlay(
        run_root=args.run_root, repo_root=args.repo_root.resolve(strict=True))
    print(json.dumps(binding, sort_keys=True, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
