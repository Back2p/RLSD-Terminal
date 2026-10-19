"""Task98 Ray-task-only Qwen3 template repair and child attestation.

The frozen Task83 driver selects its generator template by checking whether
the model path contains ``qwen3``.  M2's path does not.  This module is called
only inside the wrapped Task83 ``run(cfg)`` Ray task; it never loads a model,
starts vLLM, generates, or trains.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import socket
import sys
import traceback
from pathlib import Path
from typing import Any, Callable


class RayChildTemplateError(RuntimeError):
    pass


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_exact_module(name: str, path: Path):
    if not path.is_file() or path.is_symlink():
        raise RayChildTemplateError(f"expected a regular source file: {path}")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RayChildTemplateError(f"cannot load source module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _env_path(name: str) -> Path:
    value = os.environ.get(name)
    if not value:
        raise RayChildTemplateError(f"missing required child binding: {name}")
    return Path(value).resolve(strict=True)


def _canonical_plan_sha(plan: dict[str, Any]) -> str:
    unsigned = {key: value for key, value in plan.items() if key != "plan_sha256"}
    raw = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _verify_child_plan(preflight: Any) -> dict[str, Any]:
    """Bind child model/config/helper paths to the exact parent-sealed plan."""
    plan_path = _env_path("TASK98_RAY_CHILD_PLAN_PATH")
    expected_sha = os.environ.get("TASK98_RAY_CHILD_PLAN_SHA256", "")
    task83_sha = os.environ.get("TASK83_PLAN_SHA256", "")
    if not expected_sha or expected_sha != task83_sha or len(expected_sha) != 64:
        raise RayChildTemplateError("Ray child has no consistent parent-sealed Task98 plan digest")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("plan_sha256") != expected_sha or _canonical_plan_sha(plan) != expected_sha:
        raise RayChildTemplateError("Ray child execution plan bytes/digest mismatch")
    bindings = plan.get("source_bindings")
    if not isinstance(bindings, dict):
        raise RayChildTemplateError("Ray child plan has no source_bindings")
    expected = {
        "m2prime_model_tree_sha256": os.environ.get("TASK98_RAY_CHILD_M2_TREE_SHA256"),
        "m2_config_json_sha256": os.environ.get("TASK98_RAY_CHILD_M2_CONFIG_SHA256"),
        "task98_ray_child_template_hook_sha256": os.environ.get("TASK98_RAY_CHILD_TEMPLATE_HOOK_SHA256"),
        "task98_template_fix_sha256": os.environ.get("TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256"),
        "task98_preflight_helper_sha256": os.environ.get("TASK98_RAY_CHILD_PREFLIGHT_SHA256"),
    }
    if any(bindings.get(key) != value for key, value in expected.items()):
        raise RayChildTemplateError("Ray child environment differs from plan-bound Task98 source/model identity")
    if Path(plan.get("run_root", "")).resolve(strict=False).parent != preflight.ATTEMPT_ROOT.resolve(strict=False):
        raise RayChildTemplateError("Ray child plan run root escaped the selected Task98 attempt")
    return plan


def attest_model_free_child_imports() -> dict[str, Any]:
    """Ray-child probe used before claims; imports real pinned modules, no model/CUDA."""
    hook_path = Path(__file__).resolve(strict=True)
    if hook_path != _env_path("TASK98_RAY_CHILD_TEMPLATE_HOOK_PATH"):
        raise RayChildTemplateError("Ray child imported an unexpected Task98 hook path")
    if _sha256_file(hook_path) != os.environ.get("TASK98_RAY_CHILD_TEMPLATE_HOOK_SHA256"):
        raise RayChildTemplateError("Ray child hook SHA256 differs from the sealed binding")
    override_path = _env_path("TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_PATH")
    if _sha256_file(override_path) != os.environ.get("TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256"):
        raise RayChildTemplateError("Ray child template override SHA256 mismatch")
    preflight_path = _env_path("TASK98_RAY_CHILD_PREFLIGHT_PATH")
    if _sha256_file(preflight_path) != os.environ.get("TASK98_RAY_CHILD_PREFLIGHT_SHA256"):
        raise RayChildTemplateError("Ray child Task98 preflight SHA256 mismatch")
    preflight = _load_exact_module("task98_raychild_probe_preflight", preflight_path)
    preflight.verify_sources()
    plan = _verify_child_plan(preflight)
    if any(name == "vllm" or name.startswith("vllm.") for name in sys.modules):
        raise RayChildTemplateError("vLLM imported during model-free Ray-child probe")
    torch = sys.modules.get("torch")
    cuda_initialized = bool(torch.cuda.is_initialized()) if torch is not None else False
    if cuda_initialized:
        raise RayChildTemplateError("CUDA initialized during model-free Ray-child probe")
    return {
        "status": "TASK98_RAY_CHILD_IMPORT_IDENTITY_PASS",
        "pid": os.getpid(),
        "hostname": socket.gethostname(),
        "hook_path": str(hook_path),
        "hook_sha256": _sha256_file(hook_path),
        "override_path": str(override_path),
        "override_sha256": _sha256_file(override_path),
        "preflight_path": str(preflight_path),
        "preflight_sha256": _sha256_file(preflight_path),
        "execution_plan_sha256": plan["plan_sha256"],
        "attempt_id": plan.get("source_bindings", {}).get("task98_attempt_id"),
        "source_environment": preflight.verify_sources(),
        "cuda_initialized": cuda_initialized,
        "vllm_imported": False,
        "model_loads": 0,
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
    }


def install_m2_template_in_current_ray_task() -> dict[str, Any]:
    """Verify M2/config/source identity and install the exact M0 template here."""
    hook_path = Path(__file__).resolve(strict=True)
    if hook_path != _env_path("TASK98_RAY_CHILD_TEMPLATE_HOOK_PATH"):
        raise RayChildTemplateError("Ray child imported an unexpected hook path")
    if _sha256_file(hook_path) != os.environ.get("TASK98_RAY_CHILD_TEMPLATE_HOOK_SHA256"):
        raise RayChildTemplateError("Ray child hook SHA256 differs from the sealed binding")

    override_path = _env_path("TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_PATH")
    if _sha256_file(override_path) != os.environ.get("TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256"):
        raise RayChildTemplateError("template override source SHA256 differs from the sealed binding")
    override = _load_exact_module("task98_raychildfix_exact_override", override_path)

    preflight_path = _env_path("TASK98_RAY_CHILD_PREFLIGHT_PATH")
    if _sha256_file(preflight_path) != os.environ.get("TASK98_RAY_CHILD_PREFLIGHT_SHA256"):
        raise RayChildTemplateError("Task98 preflight source SHA256 differs from the sealed binding")
    preflight = _load_exact_module("task98_raychildfix_exact_preflight", preflight_path)
    plan = _verify_child_plan(preflight)
    preflight.bind_verified_m2_tree_from_environment()

    model_root = _env_path("TASK98_RAY_CHILD_MODEL_ROOT")
    baseline_root = _env_path("TASK98_RAY_CHILD_BASELINE_MODEL_ROOT")
    config_path = model_root / "config.json"
    config_sha = _sha256_file(config_path)
    expected_config_sha = os.environ.get("TASK98_RAY_CHILD_M2_CONFIG_SHA256")
    if config_sha != expected_config_sha:
        raise RayChildTemplateError("M2 config.json SHA256 mismatch in Ray child")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3":
        raise RayChildTemplateError("checksum-bound M2 config is not model_type=qwen3")

    # The exact tree hash is computed in the pre-model driver bootstrap and is
    # carried in the sealed plan.  Re-hash only config.json here to avoid
    # making every Ray process reread the 16GB model tree.
    expected_tree_sha = os.environ.get("TASK98_RAY_CHILD_M2_TREE_SHA256")
    if expected_tree_sha != preflight.M2_TREE_SHA256 or expected_tree_sha != plan["source_bindings"]["m2prime_model_tree_sha256"]:
        raise RayChildTemplateError("M2 tree binding differs from the parent-sealed Task98 execution plan")

    expected_skyrl_root = _env_path("TASK98_RAY_CHILD_SKYRL_ROOT")
    expected_utils = (expected_skyrl_root / "skyrl_train/generators/utils.py").resolve(strict=True)
    expected_generator = (
        expected_skyrl_root / "skyrl_train/generators/skyrl_gym_generator.py"
    ).resolve(strict=True)
    if _sha256_file(expected_utils) != os.environ.get("TASK98_RAY_CHILD_UTILS_SHA256"):
        raise RayChildTemplateError("pinned SkyRL selector source SHA256 mismatch")
    if _sha256_file(expected_generator) != os.environ.get("TASK98_RAY_CHILD_GENERATOR_SHA256"):
        raise RayChildTemplateError("pinned SkyRL generator source SHA256 mismatch")

    import importlib

    utils = importlib.import_module("skyrl_train.generators.utils")
    generator_module = importlib.import_module("skyrl_train.generators.skyrl_gym_generator")
    utils_path = Path(utils.__file__).resolve(strict=True)
    generator_path = Path(generator_module.__file__).resolve(strict=True)
    if utils_path != expected_utils or generator_path != expected_generator:
        raise RayChildTemplateError("SkyRL Ray-child module import path differs from the frozen source root")
    if utils.get_custom_chat_template is not generator_module.get_custom_chat_template:
        raise RayChildTemplateError("SkyRL selector aliases differ inside the Ray child")

    original_selector = utils.get_custom_chat_template
    m0_template = original_selector(str(baseline_root))
    m2_before = original_selector(str(model_root))
    templates = getattr(utils, "CUSTOM_CHAT_TEMPLATES", None)
    expected_template = templates.get("qwen3_thinking") if isinstance(templates, dict) else None
    if not isinstance(expected_template, str) or not expected_template:
        raise RayChildTemplateError("pinned qwen3_thinking template is unavailable in the Ray child")
    if m0_template != expected_template:
        raise RayChildTemplateError("M0 no longer selects the pinned Qwen3 template")
    if m2_before is not None:
        raise RayChildTemplateError("the path-name selection defect does not reproduce for frozen M2")
    if original_selector("/tmp/task98-non-family-negative-guard") is not None:
        raise RayChildTemplateError("non-Qwen3 negative guard did not fail closed")

    selector = override.make_path_scoped_selector(
        original_selector, model_root=model_root, qwen3_template=expected_template
    )
    utils.get_custom_chat_template = selector
    generator_module.get_custom_chat_template = selector
    selected_m2 = generator_module.get_custom_chat_template(str(model_root))
    if selected_m2 != m0_template or not selected_m2:
        raise RayChildTemplateError("M2 did not select byte-identical Qwen3 template inside the Ray child")
    if generator_module.get_custom_chat_template("/tmp/task98-non-family-negative-guard") is not None:
        raise RayChildTemplateError("path-scoped override changed non-Qwen3 selection")

    torch = sys.modules.get("torch")
    cuda_initialized = bool(torch.cuda.is_initialized()) if torch is not None else False
    if cuda_initialized:
        raise RayChildTemplateError("CUDA initialized during the model-free Ray child gate")
    if any(name == "vllm" or name.startswith("vllm.") for name in sys.modules):
        raise RayChildTemplateError("vLLM imported during the model-free Ray child gate")

    return {
        "status": "TASK98_RAY_CHILD_M2PRIME_QWEN3_TEMPLATE_PASS",
        "pid": os.getpid(),
        "hostname": socket.gethostname(),
        "task98_plan_sha256": os.environ.get("TASK83_PLAN_SHA256"),
        "hook_path": str(hook_path),
        "hook_sha256": _sha256_file(hook_path),
        "override_path": str(override_path),
        "override_sha256": _sha256_file(override_path),
        "preflight_path": str(preflight_path),
        "preflight_sha256": _sha256_file(preflight_path),
        "m2prime_model_root": str(model_root),
        "m2_model_tree_sha256_from_sealed_parent_plan": expected_tree_sha,
        "m2_config_sha256_rechecked_in_ray_child": config_sha,
        "m2_model_type": config["model_type"],
        "selector_source_path": str(utils_path),
        "selector_source_sha256": _sha256_file(utils_path),
        "generator_source_path": str(generator_path),
        "generator_source_sha256": _sha256_file(generator_path),
        "m0_template_sha256": hashlib.sha256(m0_template.encode("utf-8")).hexdigest(),
        "m2_template_sha256": hashlib.sha256(selected_m2.encode("utf-8")).hexdigest(),
        "same_template_bytes_as_m0": selected_m2 == m0_template,
        "non_qwen3_negative_guard": "PASS",
        "cuda_initialized": cuda_initialized,
        "vllm_imported": False,
        "model_loads": 0,
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
    }


def _write_child_attestation(record: dict[str, Any]) -> Path:
    directory = _env_path("TASK83_SOURCE_ATTESTATION_DIR")
    if not directory.is_dir() or directory.is_symlink():
        raise RayChildTemplateError("Ray child attestation directory is absent or unsafe")
    path = directory / f"raychild.{os.getpid()}.json"
    raw = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return path


def invoke_task_with_template(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Ray-serializable wrapper: attest/patch before the frozen Task83 run()."""
    if os.environ.get("TASK98_RAY_CHILD_PROBE_ONLY") == "1":
        try:
            if os.environ.get("TASK98_GRPO_STAGE_CLAIM_SHA256"):
                raise RayChildTemplateError("Ray-child preflight must precede the GRPO-stage claim")
            import inspect
            import ray
            if ray.is_initialized() is not True:
                raise RayChildTemplateError("serialization probe did not execute in a real initialized Ray child")
            torch = sys.modules.get("torch")
            cuda_initialized = bool(torch.cuda.is_initialized()) if torch is not None else False
            if cuda_initialized or any(name == "vllm" or name.startswith("vllm.") for name in sys.modules):
                raise RayChildTemplateError("model/CUDA activity occurred during Ray serialization probe")
            source_file = inspect.getsourcefile(function)
            if (function.__name__ != "run" or function.__module__ != "task83_frozen_n20_grpo_entrypoint"
                    or function.__qualname__ != "main.<locals>.run"
                    or source_file is None):
                raise RayChildTemplateError("Ray child did not deserialize the exact nested Task83 run(cfg) function identity")
            child_imports = attest_model_free_child_imports()
            return {
                "status": "TASK98_REAL_RAY_NESTED_TRAIN_TASK_DESERIALIZED",
                "execution_plan_sha256": child_imports["execution_plan_sha256"],
                "pid": os.getpid(),
                "hostname": socket.gethostname(),
                "function_module": function.__module__,
                "function_qualname": function.__qualname__,
                "function_source_path": str(Path(source_file).resolve()),
                "function_code_sha256": hashlib.sha256(function.__code__.co_code).hexdigest(),
                "child_import_attestation": child_imports,
                "args_received": len(args),
                "cuda_initialized": cuda_initialized,
                "vllm_imported": False,
                "model_loads": 0,
                "forward_calls": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
            }
        except Exception as exc:
            # Never let a dynamically loaded Task98 PreflightError cross Ray's
            # pickle boundary. Return only primitive diagnostics; the driver
            # rejects this status and surfaces the child traceback.
            return {
                "status": "TASK98_REAL_RAY_CHILD_PROBE_FAILED",
                "pid": os.getpid(),
                "hostname": socket.gethostname(),
                "child_exception_type": type(exc).__name__,
                "child_exception_module": type(exc).__module__,
                "child_exception_message": str(exc),
                "child_traceback": traceback.format_exc(),
                "cuda_initialized": False,
                "vllm_imported": False,
                "model_loads": 0,
                "forward_calls": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
            }
    attestation = install_m2_template_in_current_ray_task()
    path = _write_child_attestation(attestation)
    attestation["attestation_path"] = str(path)
    return function(*args, **kwargs)
