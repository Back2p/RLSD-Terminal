"""Task88-only Ray child identity/template attestation; no model operation."""

from __future__ import annotations

import hashlib
import json
import os
import socket
from pathlib import Path
from typing import Any, Callable


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _cfg_path(cfg: Any) -> str:
    value = cfg
    for key in ("trainer", "policy", "model", "path"):
        value = value[key] if isinstance(value, dict) else getattr(value, key)
    return str(value)


def _write_attestation(record: dict[str, Any]) -> str:
    root = Path(os.environ["TASK83_SOURCE_ATTESTATION_DIR"]).resolve(strict=True)
    path = root / f"task88_ray_child.{os.getpid()}.json"
    raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dfd = os.open(root, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return str(path)


def invoke_task_with_template(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Fail closed before the frozen trainer run() can initialize a model."""
    hook = Path(__file__).resolve(strict=True)
    expected_hook = Path(os.environ["TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH"]).resolve(strict=True)
    if hook != expected_hook or _sha(hook) != os.environ["TASK86_RAY_CHILD_TEMPLATE_HOOK_SHA256"]:
        raise RuntimeError("Task88 Ray child hook identity mismatch")

    task88_root = Path(os.environ["TASK88_ROOT"]).resolve(strict=True)
    expected_model = Path(os.environ["TASK88_MODEL_ROOT"]).resolve(strict=True)
    arm = os.environ["TASK88_ARM"]
    if arm == "A":
        required_model = (task88_root / "models/m3_native_qwen3_architecture_view").resolve(strict=True)
        required_tree_sha = "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
    elif arm == "B":
        required_model = Path(
            "/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/"
            "sft_candidate1_qwen3_8b_merged_seed17"
        ).resolve(strict=True)
        required_tree_sha = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
    else:
        raise RuntimeError("unknown Task88 arm in Ray child")
    if expected_model != required_model:
        raise RuntimeError("Task88 Ray child model root differs from the exact arm binding")
    if os.environ.get("TASK88_MODEL_SOURCE_TREE_SHA256") != required_tree_sha:
        raise RuntimeError("Task88 Ray child source model tree binding mismatch")
    trainer = Path(os.environ["TASK86_RAY_CHILD_TRAINER_PATH"]).resolve(strict=True)
    if trainer != Path(os.environ["TASK88_TRAINER_PATH"]).resolve(strict=True):
        raise RuntimeError("Task88 Ray child trainer path mismatch")
    if _sha(trainer) != os.environ["TASK88_TRAINER_SHA256"]:
        raise RuntimeError("Task88 Ray child trainer SHA mismatch")
    if Path(_cfg_path(args[0])).resolve(strict=True) != expected_model:
        raise RuntimeError("Ray child cfg policy.model.path differs from the bound Task88 model")
    skyrl_root = Path(os.environ["TASK86_RAY_CHILD_SKYRL_ROOT"]).resolve(strict=True)
    utils_path = skyrl_root / "skyrl_train/generators/utils.py"
    generator_path = skyrl_root / "skyrl_train/generators/skyrl_gym_generator.py"
    if _sha(utils_path) != os.environ["TASK86_RAY_CHILD_UTILS_SHA256"]:
        raise RuntimeError("Task88 selector source SHA mismatch in Ray child")
    if _sha(generator_path) != os.environ["TASK86_RAY_CHILD_GENERATOR_SHA256"]:
        raise RuntimeError("Task88 generator source SHA mismatch in Ray child")

    import skyrl_train.generators.utils as utils
    import skyrl_train.generators.skyrl_gym_generator as generator
    if Path(utils.__file__).resolve(strict=True) != utils_path.resolve(strict=True):
        raise RuntimeError("Task88 Ray child imported an unexpected selector module")
    if Path(generator.__file__).resolve(strict=True) != generator_path.resolve(strict=True):
        raise RuntimeError("Task88 Ray child imported an unexpected generator module")
    if utils.get_custom_chat_template is not generator.get_custom_chat_template:
        raise RuntimeError("Task88 Ray child selector aliases diverged")

    config = json.loads((expected_model / "config.json").read_text())
    if config.get("model_type") != "qwen3" or config.get("architectures") != ["Qwen3ForCausalLM"]:
        raise RuntimeError("Task88 Ray child model config is not native Qwen3 metadata")
    template = utils.get_custom_chat_template(str(expected_model))
    canonical = getattr(utils, "CUSTOM_CHAT_TEMPLATES", {}).get("qwen3_thinking")
    if not isinstance(template, str) or not template or template != canonical:
        raise RuntimeError("Task88 Ray child did not select the pinned Qwen3 template")
    if utils.get_custom_chat_template("/tmp/task88-family-negative") is not None:
        raise RuntimeError("Task88 Ray child negative family guard unexpectedly selected Qwen3")

    import torch
    if torch.cuda.is_initialized():
        raise RuntimeError("Task88 identity hook reached after CUDA initialization")
    if any(name == "vllm" or name.startswith("vllm.") for name in __import__("sys").modules):
        raise RuntimeError("Task88 identity hook reached after vLLM import")

    receipt = {
        "status": "TASK88_RAY_CHILD_MODEL_AND_TEMPLATE_IDENTITY_PASS_PRE_RUN",
        "pid": os.getpid(),
        "hostname": socket.gethostname(),
        "task88_arm": os.environ["TASK88_ARM"],
        "plan_sha256": os.environ["TASK83_PLAN_SHA256"],
        "trainer_path": str(trainer),
        "trainer_sha256": _sha(trainer),
        "model_root": str(expected_model),
        "model_source_tree_sha256": required_tree_sha,
        "model_config_sha256": _sha(expected_model / "config.json"),
        "model_type": config["model_type"],
        "architecture": config["architectures"],
        "selector_path": str(Path(utils.__file__).resolve()),
        "selector_sha256": _sha(utils_path),
        "generator_path": str(Path(generator.__file__).resolve()),
        "generator_sha256": _sha(generator_path),
        "qwen3_template_sha256": hashlib.sha256(template.encode()).hexdigest(),
        "cuda_initialized": False,
        "vllm_imported": False,
        "model_loads": 0,
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
    }
    receipt["attestation_path"] = _write_attestation(receipt)
    return function(*args, **kwargs)
