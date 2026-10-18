"""Real local CPU Ray test for Task88's frozen Task83 entrypoint import (V7).

The test imports the versioned Task88 shim, extracts the actual nested
``main.<locals>.run(cfg)`` definition from the hash-frozen Task83 source, and
replaces only its executable body with a child identity attestation. It then
uses the exact Task86 Ray remote-task wrapper and a real local CPU Ray worker.
No trainer main, model, CUDA, vLLM, rollout, optimizer, or evaluation runs.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/task88_grpo_20261018")
TASK86 = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK86_RECOVERY = TASK86 / "recovery04_raychildfix"
TASK86_RUNNER = TASK86_RECOVERY / "task86_grpo_runner.py"
TASK86_PREFLIGHT = TASK86_RECOVERY / "task86_grpo_preflight.py"
TASK86_TEMPLATE_OVERRIDE = TASK86_RECOVERY / "task86_m2_qwen3_template_override.py"
TASK83_TRAINER = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/"
    "post_incident_n20_20260927/training/seed17_n20_controlled_20260927/"
    "runtime/n20_exec/turn_credit_pilot_train.py"
)
TASK83_EXEC = TASK83_TRAINER.parent
M0_ROOT = Path(
    "/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/"
    "sft_candidate1_qwen3_8b_merged_seed17"
)
ENTRYPOINT_MODULE = "task83_frozen_n20_grpo_entrypoint"
TRAINER_SHA256 = "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915"
TASK86_RUNNER_SHA256 = "2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd"
M0_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
RECEIPT_PATH = ROOT / "status/arm_b_v2/TASK88_RAY_IMPORT_GATE_V7.json"
FAILURE_PATH = ROOT / "status/arm_b_v2/TASK88_RAY_IMPORT_GATE_V7_FAILURE.json"
CHILD_ATTESTATION_DIR = ROOT / "status/arm_b_v2/ray_import_gate_v7/child_attestations"
# Ray's Unix-domain plasma socket path must stay below the platform's 107-byte
# limit; the failed V6 receipt is preserved at its original long path.
RAY_TMP_DIR = Path("/tmp/t88b2ray7")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _gpu_snapshot() -> dict[str, Any]:
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader"],
        check=True, capture_output=True, text=True, timeout=10).stdout.splitlines()
    apps = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        check=True, capture_output=True, text=True, timeout=10).stdout.splitlines()
    return {"gpus": [line.strip() for line in gpu],
            "compute_processes": [line.strip() for line in apps if line.strip()]}


def _controlled_environment() -> dict[str, str]:
    old_plan_path = ROOT / "status/ARM_B_EXECUTION_PLAN.json"
    if not old_plan_path.is_file() or old_plan_path.is_symlink():
        raise RuntimeError("preserved Arm B source plan is unavailable for test environment derivation")
    old_plan = json.loads(old_plan_path.read_text())
    env = dict(old_plan["parent_environment"])
    runtime_dir = Path(__file__).resolve().parent
    shim_path = runtime_dir / f"{ENTRYPOINT_MODULE}.py"
    hook_path = runtime_dir / "task86_ray_child_template_hook.py"
    parts = [part for part in env["PYTHONPATH"].split(os.pathsep)
             if part and "runtime_revision_2" not in part]
    env["PYTHONPATH"] = os.pathsep.join((str(runtime_dir), str(TASK83_EXEC), *parts))
    env.update({
        "TASK88_ROOT": str(ROOT),
        "TASK88_ARM": "B",
        "TASK88_MODEL_ROOT": str(M0_ROOT),
        "TASK88_MODEL_SOURCE_TREE_SHA256": M0_TREE_SHA256,
        "TASK88_TRAINER_PATH": str(TASK83_TRAINER),
        "TASK88_TRAINER_SHA256": TRAINER_SHA256,
        "TASK88_ENTRYPOINT_MODULE": ENTRYPOINT_MODULE,
        "TASK88_ENTRYPOINT_SHIM_PATH": str(shim_path),
        "TASK88_ENTRYPOINT_SHIM_SHA256": sha256_file(shim_path),
        "TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH": str(hook_path),
        "TASK86_RAY_CHILD_TEMPLATE_HOOK_SHA256": sha256_file(hook_path),
        "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_PATH": str(TASK86_TEMPLATE_OVERRIDE),
        "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256": sha256_file(TASK86_TEMPLATE_OVERRIDE),
        "TASK86_RAY_CHILD_PREFLIGHT_PATH": str(TASK86_PREFLIGHT),
        "TASK86_RAY_CHILD_PREFLIGHT_SHA256": sha256_file(TASK86_PREFLIGHT),
        "TASK86_RAY_CHILD_MODEL_ROOT": str(M0_ROOT),
        "TASK86_RAY_CHILD_BASELINE_MODEL_ROOT": str(M0_ROOT),
        "TASK86_RAY_CHILD_M2_TREE_SHA256": M0_TREE_SHA256,
        "TASK86_RAY_CHILD_M2_CONFIG_SHA256": sha256_file(M0_ROOT / "config.json"),
        "TASK86_RAY_CHILD_SKYRL_ROOT": "/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train",
        "TASK86_RAY_CHILD_UTILS_SHA256": "5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3",
        "TASK86_RAY_CHILD_GENERATOR_SHA256": "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b",
        "TASK86_RAY_CHILD_TRAINER_PATH": str(TASK83_TRAINER),
        "TASK86_RAY_CHILD_TRAINER_SHA256": TRAINER_SHA256,
        "TASK83_TRAINER_SHA256": TRAINER_SHA256,
        "TASK83_SOURCE_ATTESTATION_DIR": str(CHILD_ATTESTATION_DIR),
        "TASK83_PLAN_SHA256": "task88-cpu-ray-import-gate-v6-no-training-claim",
        "CUDA_VISIBLE_DEVICES": "",
        "PYTHONDONTWRITEBYTECODE": "1",
        "RAY_TMPDIR": str(RAY_TMP_DIR),
    })
    for stale_key in ("RAY_ADDRESS", "RAY_REDIS_ADDRESS", "RAY_JOB_ID"):
        env.pop(stale_key, None)
    Path(env["TASK83_SOURCE_ATTESTATION_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(env["RAY_TMPDIR"]).mkdir(parents=True, exist_ok=True)
    return env


def _bootstrap_under_sealed_env() -> None:
    if os.environ.get("TASK88_RAY_GATE_BOOTSTRAPPED") == "1":
        return
    env = _controlled_environment()
    env["TASK88_RAY_GATE_BOOTSTRAPPED"] = "1"
    os.execve(sys.executable, [sys.executable, str(Path(__file__).resolve())], env)


def _build_actual_run_stub(trainer_path: Path) -> tuple[Any, dict[str, Any]]:
    source = trainer_path.read_text()
    if sha256_file(trainer_path) != TRAINER_SHA256:
        raise RuntimeError("frozen trainer source SHA changed before AST capture")
    module_ast = ast.parse(source, filename=str(trainer_path))
    main_node = next((node for node in module_ast.body
                      if isinstance(node, ast.FunctionDef) and node.name == "main"), None)
    if main_node is None:
        raise RuntimeError("frozen trainer has no top-level main()")
    run_node = next((node for node in main_node.body
                     if isinstance(node, ast.FunctionDef) and node.name == "run"), None)
    if run_node is None or not run_node.decorator_list:
        raise RuntimeError("frozen trainer main() does not define its decorated nested run(cfg)")
    decorator = ast.unparse(run_node.decorator_list[0])
    if decorator != "ray.remote(num_cpus=1)":
        raise RuntimeError(f"frozen trainer Ray decorator changed: {decorator}")
    original_line = run_node.lineno
    run_stub = copy.deepcopy(run_node)
    run_stub.decorator_list = []
    run_stub.args = ast.arguments(
        posonlyargs=[], args=[ast.arg(arg="cfg")], vararg=None,
        kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[])
    run_stub.returns = None
    run_stub.body = ast.parse(
        """
entry = importlib.import_module(ENTRYPOINT_MODULE)
frame = __import__('inspect').currentframe()
module_path = Path(entry.__file__).resolve(strict=True)
shim_path = Path(entry.__spec__.origin).resolve(strict=True)
hook_path = Path(os.environ['TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH']).resolve(strict=True)
import torch
return {
    'pid': os.getpid(),
    'hostname': socket.gethostname(),
    'module_name': entry.__name__,
    'trainer_file': str(module_path),
    'trainer_sha256': sha256_file(module_path),
    'shim_path': str(shim_path),
    'shim_sha256': sha256_file(shim_path),
    'template_hook_path': str(hook_path),
    'template_hook_sha256': sha256_file(hook_path),
    'serialized_callable_module': frame.f_globals.get('__name__'),
    'serialized_callable_name': frame.f_code.co_name,
    'serialized_callable_code_filename': frame.f_code.co_filename,
    'cuda_initialized': torch.cuda.is_initialized(),
    'vllm_imported': any(name == 'vllm' or name.startswith('vllm.') for name in sys.modules),
    'model_calls': 0,
    'generation_requests': 0,
    'rollouts': 0,
    'optimizer_updates': 0,
    'evaluations': 0,
}
"""
    ).body
    outer = ast.FunctionDef(
        name="_capture_run", args=ast.arguments(posonlyargs=[], args=[], vararg=None,
        kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
        body=[run_stub, ast.Return(value=ast.Name(id="run", ctx=ast.Load()))],
        decorator_list=[])
    synthetic = ast.Module(body=[outer], type_ignores=[])
    ast.fix_missing_locations(synthetic)
    namespace = {
        "__name__": ENTRYPOINT_MODULE,
        "__file__": str(trainer_path),
        "ENTRYPOINT_MODULE": ENTRYPOINT_MODULE,
        "importlib": importlib,
        "Path": Path,
        "os": os,
        "socket": socket,
        "sys": sys,
        "sha256_file": sha256_file,
    }
    exec(compile(synthetic, str(trainer_path), "exec"), namespace, namespace)
    target = namespace["_capture_run"]()
    target.__module__ = ENTRYPOINT_MODULE
    target.__qualname__ = "main.<locals>.run"
    if (target.__name__ != "run" or target.__module__ != ENTRYPOINT_MODULE
            or Path(target.__code__.co_filename).resolve(strict=True) != trainer_path.resolve(strict=True)):
        raise RuntimeError("AST-captured run stub does not preserve Task86's exact matcher identity")
    metadata = {
        "module": target.__module__,
        "name": target.__name__,
        "qualname": target.__qualname__,
        "code_filename": target.__code__.co_filename,
        "source_sha256": sha256_file(trainer_path),
        "source_line": original_line,
        "source_decorator": decorator,
        "body_execution": "replaced with import/identity-only child attestation; original train body never executed",
    }
    return target, metadata


def _negative_import_test(runner_path: Path, shim_path: Path) -> dict[str, Any]:
    code = "\n".join((
        "import importlib.util, sys",
        f"spec = importlib.util.spec_from_file_location('task88_bv2_negative_runner', {str(runner_path)!r})",
        "module = importlib.util.module_from_spec(spec)",
        "spec.loader.exec_module(module)",
        f"sys.path = [item for item in sys.path if item != {str(shim_path.parent)!r}]",
        "try:",
        "    module.load_task83_entrypoint()",
        "except module.Task88Error:",
        "    print('FAIL_CLOSED')",
        "    raise SystemExit(0)",
        "raise SystemExit('entrypoint unexpectedly importable without shim path')",
        "",
    ))
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd="/tmp", env={
            "TASK88_ENTRYPOINT_MODULE": ENTRYPOINT_MODULE,
            "TASK88_ENTRYPOINT_SHIM_PATH": str(shim_path),
            "TASK88_ENTRYPOINT_SHIM_SHA256": sha256_file(shim_path),
        }, capture_output=True, text=True, timeout=20)
    passed = result.returncode == 0 and "FAIL_CLOSED" in result.stdout
    if not passed:
        raise RuntimeError(f"negative absent-path import test failed: rc={result.returncode} out={result.stdout} err={result.stderr}")
    return {"status": "PASS_FAIL_CLOSED", "returncode": result.returncode,
            "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


def _write_exclusive(path: Path, value: dict[str, Any]) -> str:
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def run_gate() -> dict[str, Any]:
    if RECEIPT_PATH.exists() or FAILURE_PATH.exists():
        raise RuntimeError("Task88 Ray import gate receipt already exists; never overwrite")
    runtime_dir = Path(__file__).resolve().parent
    runner_path = runtime_dir / "task88_runner_bv2.py"
    shim_path = runtime_dir / f"{ENTRYPOINT_MODULE}.py"
    hook_path = runtime_dir / "task86_ray_child_template_hook.py"
    gpu_before = _gpu_snapshot()
    runner = importlib.import_module("task88_runner_bv2")
    if Path(runner.__file__).resolve(strict=True) != runner_path.resolve(strict=True):
        raise RuntimeError("CPU gate imported Task88 runner from an unexpected location")
    entrypoint = runner.load_task83_entrypoint()
    if ("vllm" in sys.modules or any(name.startswith("vllm.") for name in sys.modules)
            or importlib.import_module("torch").cuda.is_initialized()):
        raise RuntimeError("trainer import initialized CUDA or imported vLLM before Ray test")
    task86_runner = importlib.import_module("task86_grpo_runner")
    if sha256_file(TASK86_RUNNER) != TASK86_RUNNER_SHA256:
        raise RuntimeError("Task86 Ray wrapper source SHA mismatch")
    task86_runner.RAY_CHILD_TEMPLATE_HOOK_PATH = hook_path
    target, callable_metadata = _build_actual_run_stub(TASK83_TRAINER)
    if (callable_metadata["module"] != ENTRYPOINT_MODULE
            or callable_metadata["code_filename"] != str(TASK83_TRAINER)
            or callable_metadata["source_sha256"] != TRAINER_SHA256):
        raise RuntimeError("captured serialized callable identity differs from frozen trainer")
    task88_root = ROOT.resolve(strict=True)
    env = dict(os.environ)
    env["TASK88_ROOT"] = str(task88_root)
    task86_runner.install_ray_remote_task_wrapper(importlib.import_module("ray"), env)
    ray = importlib.import_module("ray")
    ray.init(num_cpus=2, num_gpus=0, include_dashboard=False,
             _temp_dir=os.environ["RAY_TMPDIR"], object_store_memory=96 * 1024 * 1024,
             logging_level="ERROR", ignore_reinit_error=False)
    remote_target = ray.remote(num_cpus=1)(target)
    cfg = {"trainer": {"policy": {"model": {"path": str(M0_ROOT)}}}}
    try:
        child = ray.get(remote_target.remote(cfg), timeout=90)
    finally:
        ray.shutdown()
    gpu_after = _gpu_snapshot()
    if child.get("pid") == os.getpid() or child.get("hostname") != socket.gethostname():
        raise RuntimeError(f"Ray proof did not execute in a separate local child: {child}")
    expected_child = {
        "module_name": ENTRYPOINT_MODULE,
        "trainer_file": str(TASK83_TRAINER),
        "trainer_sha256": TRAINER_SHA256,
        "shim_path": str(shim_path),
        "shim_sha256": sha256_file(shim_path),
        "template_hook_path": str(hook_path),
        "template_hook_sha256": sha256_file(hook_path),
        "serialized_callable_module": ENTRYPOINT_MODULE,
        "serialized_callable_name": "run",
        "serialized_callable_code_filename": str(TASK83_TRAINER),
        "cuda_initialized": False,
        "vllm_imported": False,
    }
    mismatches = {key: (child.get(key), value) for key, value in expected_child.items()
                  if child.get(key) != value}
    if mismatches:
        raise RuntimeError(f"Ray child identity differs from the frozen closure: {mismatches}")
    count_fields = ("model_calls", "generation_requests", "rollouts", "optimizer_updates", "evaluations")
    if any(child.get(key) != 0 for key in count_fields):
        raise RuntimeError(f"CPU Ray test unexpectedly performed model work: {child}")
    negative = _negative_import_test(runner_path, shim_path)
    hook_receipts = sorted(CHILD_ATTESTATION_DIR.glob("task88_ray_child.*.json"))
    if not hook_receipts:
        raise RuntimeError("Task86 child hook did not persist its CPU Ray attestation")
    identity = {
        "trainer_module": ENTRYPOINT_MODULE,
        "trainer_source_path": str(TASK83_TRAINER),
        "trainer_source_sha256": TRAINER_SHA256,
        "serialized_callable_module": callable_metadata["module"],
        "serialized_callable_name": callable_metadata["name"],
        "serialized_callable_code_filename": callable_metadata["code_filename"],
        "entrypoint_shim_path": str(shim_path),
        "entrypoint_shim_sha256": sha256_file(shim_path),
        "template_hook_path": str(hook_path),
        "template_hook_sha256": sha256_file(hook_path),
        "task86_runner_sha256": sha256_file(TASK86_RUNNER),
        "task88_runner_path": str(runner_path.resolve()),
        "task88_runner_sha256": sha256_file(runner_path),
        "gate_script_path": str(Path(__file__).resolve()),
        "gate_script_sha256": sha256_file(Path(__file__).resolve()),
        "captured_callable": callable_metadata,
    }
    receipt = {
        "schema": "task88-ray-deserialization-gate-v7",
        "status": "TASK88_RAY_DESERIALIZATION_GATE_PASS",
        "hostname": socket.gethostname(),
        "captured_unix": time.time(),
        "python": sys.executable,
        "python_version": sys.version,
        "ray_version": importlib.metadata.version("ray"),
        "identity": identity,
        "ray_child": child,
        "gpu_snapshot_before": gpu_before,
        "gpu_snapshot_after": gpu_after,
        "task86_hook_receipt_paths": [str(path) for path in hook_receipts],
        "negative_absent_path_test": negative,
        "counts": {key: int(child[key]) for key in count_fields} | {
            "critic_calls": 0, "teacher_forwards": 0},
        "scope": "real local CPU Ray serialization and execution; actual Task83 run AST with model body replaced by identity-only stub",
        "gpu_started": False,
        "trainer_main_called": False,
        "model_loaded": False,
        "vllm_started": False,
    }
    digest = _write_exclusive(RECEIPT_PATH, receipt)
    return {"status": receipt["status"], "receipt_path": str(RECEIPT_PATH),
            "receipt_sha256": digest, "ray_child_pid": child["pid"],
            "callable_module": callable_metadata["module"],
            "callable_filename": callable_metadata["code_filename"],
            "counts": receipt["counts"]}


if __name__ == "__main__":
    _bootstrap_under_sealed_env()
    try:
        print(json.dumps(run_gate(), sort_keys=True, indent=2))
    except BaseException as error:
        failure = {
            "schema": "task88-ray-deserialization-gate-v7-failure",
            "status": "TASK88_RAY_DESERIALIZATION_GATE_FAIL",
            "hostname": socket.gethostname(),
            "exception_type": type(error).__name__,
            "exception": str(error),
            "traceback": __import__("traceback").format_exc()[-12000:],
            "gpu_started": False,
            "trainer_main_called": False,
            "model_loaded": False,
            "counts": {"model_calls": 0, "generation_requests": 0,
                       "rollouts": 0, "optimizer_updates": 0,
                       "critic_calls": 0, "teacher_forwards": 0,
                       "evaluations": 0},
        }
        if not FAILURE_PATH.exists():
            _write_exclusive(FAILURE_PATH, failure)
        raise
