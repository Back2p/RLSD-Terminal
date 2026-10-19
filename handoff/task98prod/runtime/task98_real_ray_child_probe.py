#!/usr/bin/env python3
"""Launch one isolated CPU-only Ray child through the production wrapper.

This gate serializes the actual nested Task83 ``run(cfg)`` code object and
executes only the Task98 child attestation wrapper.  The original trainer body
is never called; the child rejects model/CUDA/vLLM activity and returns before
any training code.  It must run before the separate GRPO-stage claim.
"""
from __future__ import annotations

import ast
import json
import os
import sys
import time
import types
from pathlib import Path
from typing import Any, Mapping


def _nested_run_function(trainer_path: Path) -> Any:
    source = trainer_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(trainer_path))
    mains = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name == "main"]
    if len(mains) != 1:
        raise RuntimeError("frozen Task83 trainer must define exactly one top-level main()")
    candidates = [node for node in ast.walk(mains[0]) if isinstance(node, ast.FunctionDef)
                  and node.name == "run"]
    if len(candidates) != 1:
        raise RuntimeError("frozen Task83 main() must define exactly one nested run()")
    run_node = candidates[0]
    run_node.decorator_list = []
    wrapper = ast.FunctionDef(
        name="main",
        args=ast.arguments(posonlyargs=[], args=[], vararg=None, kwonlyargs=[],
                           kw_defaults=[], kwarg=None, defaults=[]),
        body=[run_node, ast.Return(value=ast.Name(id="run", ctx=ast.Load()))],
        decorator_list=[],
        returns=None,
        type_comment=None,
    )
    module_ast = ast.fix_missing_locations(ast.Module(body=[wrapper], type_ignores=[]))
    module = types.ModuleType("task83_frozen_n20_grpo_entrypoint")
    module.__file__ = str(trainer_path)
    sys.modules[module.__name__] = module
    exec(compile(module_ast, str(trainer_path), "exec"), module.__dict__)
    function = module.main()
    if (function.__name__, function.__module__, function.__qualname__,
            Path(function.__code__.co_filename).resolve()) != (
            "run", "task83_frozen_n20_grpo_entrypoint", "main.<locals>.run",
            trainer_path.resolve(strict=True)):
        raise RuntimeError("AST-isolated nested Task83 run() identity differs from the frozen production entry")
    return function


def run_probe(*, bundle_root: Path, plan: Mapping[str, Any], runner: Any) -> dict[str, Any]:
    bundle = Path(bundle_root).resolve(strict=True)
    run_root = Path(plan["run_root"])
    if run_root.exists() or run_root.is_symlink():
        raise RuntimeError("real Ray-child preflight requires absent GRPO run root")
    if (run_root / runner.CLAIM_NAME).exists():
        raise RuntimeError("real Ray-child preflight must run before GRPO-stage claim")
    if os.environ.get("TASK98_GRPO_STAGE_CLAIM_SHA256"):
        raise RuntimeError("real Ray-child preflight found a consumed GRPO-stage claim")

    # The probe must give its local Ray child the sealed runtime environment,
    # but must not leak that temporary environment back into the production
    # controller. In particular, leaving CUDA_VISIBLE_DEVICES="" behind made
    # a second launcher-equivalent preflight fail (and could hide GPUs from a
    # later, correctly authorized stage).
    previous_env = dict(os.environ)
    env = dict(plan["parent_environment"])
    env["TASK83_PLAN_SHA256"] = str(plan["plan_sha256"])
    env["TASK98_RAY_CHILD_PLAN_SHA256"] = str(plan["plan_sha256"])
    env["TASK98_RAY_CHILD_PROBE_ONLY"] = "1"
    # The probe is CPU-only even if the host currently exposes idle GPUs.
    env["CUDA_VISIBLE_DEVICES"] = ""
    ray_started = False
    ray = None
    started = time.time()
    try:
        os.environ.update(env)
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        if any(key == "vllm" or key.startswith("vllm.") for key in sys.modules):
            raise RuntimeError("vLLM was imported before the model-free Ray-child probe")

        import ray as ray_module
        ray = ray_module
        runner.install_ray_init_wrapper(ray, env)
        runner.install_ray_remote_task_wrapper(ray, env)
        ray.init(address=None, num_cpus=1, num_gpus=0, include_dashboard=False,
                 object_store_memory=100 * 1024 * 1024, log_to_driver=False,
                 logging_level="ERROR")
        ray_started = True
        target = _nested_run_function(Path(plan["source_bindings"]["n20_trainer_path"]))
        remote = ray.remote(num_cpus=1)(target)
        child = ray.get(remote.remote(None), timeout=180)
        if child.get("status") != "TASK98_REAL_RAY_NESTED_TRAIN_TASK_DESERIALIZED":
            if child.get("status") == "TASK98_REAL_RAY_CHILD_PROBE_FAILED":
                detail = json.dumps(child, sort_keys=True, ensure_ascii=False)
                raise RuntimeError(f"real Ray child model-free probe failed with serialized diagnostics: {detail}")
            raise RuntimeError("real Ray child did not attest nested Task83 task deserialization")
        if child.get("execution_plan_sha256") != plan["plan_sha256"]:
            raise RuntimeError("real Ray child attested a different Task98 execution plan")
        child_import = child.get("child_import_attestation", {})
        if (child_import.get("status") != "TASK98_RAY_CHILD_IMPORT_IDENTITY_PASS"
                or child_import.get("attempt_id") != plan["source_bindings"].get("task98_attempt_id")):
            raise RuntimeError("real Ray child failed Task98 preflight/source/attempt identity attestation")
        for key in ("cuda_initialized", "vllm_imported", "model_loads", "forward_calls",
                    "generation_requests", "optimizer_updates"):
            if child.get(key) not in (False, 0):
                raise RuntimeError(f"real Ray child probe recorded forbidden activity: {key}={child.get(key)}")
        return {
            "status": "TASK98_REAL_CPU_RAY_CHILD_IMPORT_PASS",
            "child": child,
            "driver_pid": os.getpid(),
            "driver_hostname": __import__("socket").gethostname(),
            "execution_plan_sha256": plan["plan_sha256"],
            "elapsed_seconds": time.time() - started,
            "ray_address": "new local CPU-only Ray cluster; address=None; num_gpus=0",
            "cuda_visible_devices": "",
            "model_loads": 0,
            "forward_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "claim_created": False,
            "grpo_run_root_created": False,
        }
    finally:
        try:
            if ray_started and ray is not None and ray.is_initialized():
                ray.shutdown()
        finally:
            os.environ.clear()
            os.environ.update(previous_env)


def main() -> None:
    raise SystemExit("invoke run_probe() from task98_grpo_runner; direct CLI is intentionally disabled")


if __name__ == "__main__":
    main()
