"""Task89-only Ray child pre-run identity hook; never loads a model."""
from __future__ import annotations

import hashlib
import json
import os
import socket
from pathlib import Path
from typing import Any, Callable


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _model_path(cfg: Any) -> str:
    value = cfg
    for key in ("trainer", "policy", "model", "path"):
        value = value[key] if isinstance(value, dict) else getattr(value, key)
    return str(value)


def _write_attestation(record: dict[str, Any]) -> str:
    root = Path(os.environ["TASK89_RAY_ATTESTATION_DIR"]).resolve(strict=True)
    path = root / f"task89_ray_child.{os.getpid()}.json"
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
    hook = Path(__file__).resolve(strict=True)
    if hook != Path(os.environ["TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH"]).resolve(strict=True):
        raise RuntimeError("Task89 Ray hook path mismatch")
    if _sha(hook) != os.environ["TASK86_RAY_CHILD_TEMPLATE_HOOK_SHA256"]:
        raise RuntimeError("Task89 Ray hook hash mismatch")

    import task83_frozen_n20_grpo_entrypoint as entry
    import torch
    if Path(entry.__file__).resolve(strict=True) != Path(os.environ["TASK89_TRAINER_PATH"]).resolve(strict=True):
        raise RuntimeError("Ray child imported an unexpected Task83 trainer path")
    if _sha(Path(entry.__file__)) != os.environ["TASK89_TRAINER_SHA256"]:
        raise RuntimeError("Ray child Task83 trainer bytes changed")
    shim = Path(entry.__spec__.origin).resolve(strict=True)
    if shim != Path(os.environ["TASK89_ENTRYPOINT_SHIM_PATH"]).resolve(strict=True):
        raise RuntimeError("Ray child stable entrypoint shim path mismatch")
    if _sha(shim) != os.environ["TASK89_ENTRYPOINT_SHIM_SHA256"]:
        raise RuntimeError("Ray child stable entrypoint shim hash mismatch")
    if getattr(entry, "__task89_trainer_sha256__", None) != os.environ["TASK89_TRAINER_SHA256"]:
        raise RuntimeError("Ray child shim did not bind the frozen Task83 trainer")

    model_root = Path(os.environ["TASK89_M3_MODEL_ROOT"]).resolve(strict=True)
    cfg_model = Path(_model_path(args[0])).resolve(strict=True)
    if cfg_model != model_root:
        raise RuntimeError("Ray child config model path is not the sealed M3 metadata view")
    config_path = model_root / "config.json"
    if _sha(config_path) != os.environ["TASK89_M3_CONFIG_SHA256"]:
        raise RuntimeError("Ray child M3 config hash mismatch")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3" or config.get("architectures") != ["Qwen3ForCausalLM"]:
        raise RuntimeError("Ray child M3 metadata is not native Qwen3")

    skyrl_root = Path(os.environ["TASK89_SKYRL_ROOT"]).resolve(strict=True)
    utils_path = skyrl_root / "skyrl_train/generators/utils.py"
    generator_path = skyrl_root / "skyrl_train/generators/skyrl_gym_generator.py"
    if _sha(utils_path) != os.environ["TASK89_SKYRL_UTILS_SHA256"]:
        raise RuntimeError("Ray child Qwen template selector hash mismatch")
    if _sha(generator_path) != os.environ["TASK89_SKYRL_GENERATOR_SHA256"]:
        raise RuntimeError("Ray child generator hash mismatch")
    import skyrl_train.generators.utils as utils
    import skyrl_train.generators.skyrl_gym_generator as generator
    if Path(utils.__file__).resolve(strict=True) != utils_path or Path(generator.__file__).resolve(strict=True) != generator_path:
        raise RuntimeError("Ray child imported an unexpected SkyRL template module")
    if utils.get_custom_chat_template is not generator.get_custom_chat_template:
        raise RuntimeError("Ray child Qwen template selector aliases diverged")
    template = utils.get_custom_chat_template(str(model_root))
    expected_template = getattr(utils, "CUSTOM_CHAT_TEMPLATES", {}).get("qwen3_thinking")
    if not isinstance(template, str) or not template or template != expected_template:
        raise RuntimeError("Ray child did not select the frozen Qwen3 thinking template")
    if torch.cuda.is_initialized() or any(name == "vllm" or name.startswith("vllm.") for name in __import__("sys").modules):
        raise RuntimeError("Ray child imported vLLM or initialized CUDA before the pre-run gate")

    record = {
        "status": "TASK89_RAY_CHILD_M3_TEMPLATE_ENTRYPOINT_PASS_PRE_RUN",
        "pid": os.getpid(),
        "hostname": socket.gethostname(),
        "entrypoint_module": entry.__name__,
        "trainer_path": str(Path(entry.__file__).resolve()),
        "trainer_sha256": _sha(Path(entry.__file__)),
        "entrypoint_shim_path": str(shim),
        "entrypoint_shim_sha256": _sha(shim),
        "model_root": str(model_root),
        "m3_tree_sha256": os.environ["TASK89_M3_TREE_SHA256"],
        "m3_config_sha256": _sha(config_path),
        "skyrl_utils_path": str(Path(utils.__file__).resolve()),
        "skyrl_utils_sha256": _sha(utils_path),
        "skyrl_generator_path": str(Path(generator.__file__).resolve()),
        "skyrl_generator_sha256": _sha(generator_path),
        "qwen3_template_sha256": hashlib.sha256(template.encode()).hexdigest(),
        "cuda_initialized": False,
        "vllm_imported": False,
        "model_loads": 0,
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
    }
    record["attestation_path"] = _write_attestation(record)
    return function(*args, **kwargs)
