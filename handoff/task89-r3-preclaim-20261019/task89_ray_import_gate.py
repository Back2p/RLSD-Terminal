#!/usr/bin/env python3
"""Task89 real CPU-Ray deserialization test for the frozen Task83 run entry.

The nested Task83 ``main.<locals>.run(cfg)`` callable is captured with its
production module/code identity, but its body is replaced by a child-side
identity receipt. The actual Task83 shim and Task89 M3/template hook must be
importable in a real local Ray worker. No model, vLLM, CUDA, rollout, optimizer,
or evaluation is started.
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


ROOT = Path("/mnt/data/ywj/task89_m3_lr3e7_20261019")
REVISION = ROOT / "preclaim_r2"
RUNTIME = REVISION / "runtime"
STATUS = REVISION / "status"
RECEIPT = STATUS / "TASK89_RAY_IMPORT_GATE.json"
FAILURE = STATUS / "TASK89_RAY_IMPORT_GATE_FAILURE.json"
ATTESTATIONS = STATUS / "ray_child_attestations"
RAY_TMP = Path("/tmp/t89r2ray")
TASK86_RECOVERY = Path("/mnt/data/ywj/task86_sft_grpo_20261018/recovery04_raychildfix")
TASK86_RUNNER = TASK86_RECOVERY / "task86_grpo_runner.py"
TASK83_TRAINER = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/"
    "post_incident_n20_20260927/training/seed17_n20_controlled_20260927/"
    "runtime/n20_exec/turn_credit_pilot_train.py"
)
TASK83_SHA = "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915"
TASK86_RUNNER_SHA = "2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd"
M3_VIEW = Path("/mnt/data/ywj/task88_grpo_20261018/models/m3_native_qwen3_architecture_view")
M3_TREE_SHA = "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
M3_CONFIG_SHA = "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393"
SKYRL_ROOT = Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train")
SKYRL_UTILS_SHA = "5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3"
SKYRL_GENERATOR_SHA = "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b"
ENTRYPOINT_MODULE = "task83_frozen_n20_grpo_entrypoint"
COUNTERS = ("model_loads", "forward_calls", "generation_requests", "rollouts", "optimizer_updates", "evaluations")


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def gpu_snapshot() -> dict[str, Any]:
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader"],
        check=True, capture_output=True, text=True, timeout=10,
    ).stdout.splitlines()
    apps = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        check=True, capture_output=True, text=True, timeout=10,
    ).stdout.splitlines()
    return {"gpus": [line.strip() for line in gpu], "compute_processes": [line.strip() for line in apps if line.strip()]}


def write_exclusive(path: Path, value: dict[str, Any]) -> str:
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def controlled_env() -> dict[str, str]:
    if sha(TASK86_RUNNER) != TASK86_RUNNER_SHA or sha(TASK83_TRAINER) != TASK83_SHA:
        raise RuntimeError("frozen Task86 runner or Task83 source hash mismatch")
    shim = RUNTIME / f"{ENTRYPOINT_MODULE}.py"
    hook = RUNTIME / "task86_ray_child_template_hook.py"
    env = dict(os.environ)
    old_path = env.get("PYTHONPATH", "")
    env.update({
        "PYTHONPATH": os.pathsep.join(str(p) for p in (RUNTIME, TASK83_TRAINER.parent, TASK86_RECOVERY, SKYRL_ROOT) if str(p))
            + (os.pathsep + old_path if old_path else ""),
        "CUDA_VISIBLE_DEVICES": "",
        "PYTHONDONTWRITEBYTECODE": "1",
        "RAY_TMPDIR": str(RAY_TMP),
        "TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH": str(hook),
        "TASK86_RAY_CHILD_TEMPLATE_HOOK_SHA256": sha(hook),
        "TASK86_RAY_CHILD_TRAINER_PATH": str(TASK83_TRAINER),
        "TASK86_RAY_CHILD_TRAINER_SHA256": TASK83_SHA,
        "TASK89_TRAINER_PATH": str(TASK83_TRAINER),
        "TASK89_TRAINER_SHA256": TASK83_SHA,
        "TASK89_ENTRYPOINT_SHIM_PATH": str(shim),
        "TASK89_ENTRYPOINT_SHIM_SHA256": sha(shim),
        "TASK89_M3_MODEL_ROOT": str(M3_VIEW),
        "TASK89_M3_TREE_SHA256": M3_TREE_SHA,
        "TASK89_M3_CONFIG_SHA256": M3_CONFIG_SHA,
        "TASK89_SKYRL_ROOT": str(SKYRL_ROOT),
        "TASK89_SKYRL_UTILS_SHA256": SKYRL_UTILS_SHA,
        "TASK89_SKYRL_GENERATOR_SHA256": SKYRL_GENERATOR_SHA,
        "TASK89_RAY_ATTESTATION_DIR": str(ATTESTATIONS),
        "TASK83_SOURCE_ATTESTATION_DIR": str(ATTESTATIONS),
        "TASK83_PLAN_SHA256": "TASK89_PRECLAIM_CPU_RAY_GATE_NO_TRAINING_AUTH",
    })
    for key in ("RAY_ADDRESS", "RAY_REDIS_ADDRESS", "RAY_JOB_ID"):
        env.pop(key, None)
    return env


def build_actual_run_stub() -> tuple[Any, dict[str, Any]]:
    source = TASK83_TRAINER.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(TASK83_TRAINER))
    main_node = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main"), None)
    run_node = next((n for n in main_node.body if isinstance(n, ast.FunctionDef) and n.name == "run"), None) if main_node else None
    if run_node is None or not run_node.decorator_list or ast.unparse(run_node.decorator_list[0]) != "ray.remote(num_cpus=1)":
        raise RuntimeError("frozen Task83 main.<locals>.run decorator or structure changed")
    captured = copy.deepcopy(run_node)
    captured.decorator_list = []
    captured.args = ast.arguments(posonlyargs=[], args=[ast.arg(arg="cfg")], vararg=None,
                                  kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[])
    captured.returns = None
    captured.body = ast.parse("""
entry = importlib.import_module(ENTRYPOINT_MODULE)
import torch
frame = __import__('inspect').currentframe()
shim = Path(entry.__spec__.origin).resolve(strict=True)
trainer = Path(entry.__file__).resolve(strict=True)
return {
    'pid': os.getpid(), 'hostname': socket.gethostname(),
    'module_name': entry.__name__, 'trainer_file': str(trainer),
    'trainer_sha256': hashlib.sha256(trainer.read_bytes()).hexdigest(),
    'shim_path': str(shim), 'shim_sha256': hashlib.sha256(shim.read_bytes()).hexdigest(),
    'shim_bound_trainer_sha256': getattr(entry, '__task89_trainer_sha256__', None),
    'serialized_callable_module': frame.f_globals.get('__name__'),
    'serialized_callable_name': frame.f_code.co_name,
    'serialized_callable_code_filename': frame.f_code.co_filename,
    'cuda_initialized': torch.cuda.is_initialized(),
    'vllm_imported': any(name == 'vllm' or name.startswith('vllm.') for name in sys.modules),
    'model_loads': 0, 'forward_calls': 0, 'generation_requests': 0,
    'rollouts': 0, 'optimizer_updates': 0, 'evaluations': 0,
}
""").body
    outer = ast.FunctionDef(
        name="_capture", args=ast.arguments(posonlyargs=[], args=[], vararg=None,
        kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
        body=[captured, ast.Return(value=ast.Name(id="run", ctx=ast.Load()))], decorator_list=[])
    synthetic = ast.Module(body=[outer], type_ignores=[])
    ast.fix_missing_locations(synthetic)
    namespace = {"__name__": ENTRYPOINT_MODULE, "__file__": str(TASK83_TRAINER),
                 "ENTRYPOINT_MODULE": ENTRYPOINT_MODULE, "importlib": importlib,
                 "Path": Path, "os": os, "socket": socket, "sys": sys, "hashlib": hashlib}
    exec(compile(synthetic, str(TASK83_TRAINER), "exec"), namespace, namespace)
    target = namespace["_capture"]()
    target.__module__ = ENTRYPOINT_MODULE
    target.__qualname__ = "main.<locals>.run"
    meta = {"module": target.__module__, "name": target.__name__, "qualname": target.__qualname__,
            "code_filename": target.__code__.co_filename, "trainer_sha256": sha(TASK83_TRAINER),
            "body": "identity-only CPU child stub; frozen trainer main/body not invoked"}
    if target.__name__ != "run" or Path(target.__code__.co_filename).resolve() != TASK83_TRAINER.resolve():
        raise RuntimeError("captured Task83 callable identity mismatch")
    return target, meta


def run_gate() -> dict[str, Any]:
    if RECEIPT.exists() or FAILURE.exists():
        raise FileExistsError("Task89 Ray gate receipt already exists; do not overwrite")
    for path in (STATUS, ATTESTATIONS):
        if path.is_symlink():
            raise RuntimeError(f"Task89 status path is a symlink: {path}")
        path.mkdir(mode=0o700, parents=False, exist_ok=True)
        st = path.stat(follow_symlinks=False)
        if st.st_uid != os.getuid() or (st.st_mode & 0o777) != 0o700:
            raise RuntimeError(f"Task89 status path owner/mode mismatch: {path}")
    schedule_path = REVISION / "data/TASK89_TRAIN_SCHEDULE.json"
    schedule = json.loads(schedule_path.read_text(encoding="utf-8"))
    schedule_claimed = schedule.pop("canonical_sha256", None)
    schedule_observed = hashlib.sha256(json.dumps(
        schedule, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")).hexdigest()
    schedule["canonical_sha256"] = schedule_claimed
    if (schedule_claimed != schedule_observed
            or schedule.get("model", {}).get("source_tree_sha256") != M3_TREE_SHA
            or schedule.get("scientific_budget", {}).get("updates") != 5
            or schedule.get("scientific_budget", {}).get("learning_rate") != 3e-7
            or len(schedule.get("rollout_slot_manifest", [])) != 80):
        raise RuntimeError("Task89 frozen schedule manifest does not bind the authorized M3/5-update/80-rollout plan")
    if RAY_TMP.exists() or RAY_TMP.is_symlink():
        raise FileExistsError(f"Task89 Ray tmp path already exists: {RAY_TMP}")
    RAY_TMP.mkdir(mode=0o700)
    if (ROOT / "runs/grpo_m3_lr3e7_seed17_u5").exists() or (ROOT / "runs/grpo_m3_lr3e7_seed17_u5").is_symlink():
        raise RuntimeError("Task89 training run root exists before claim")
    env = controlled_env()
    if env.get("CUDA_VISIBLE_DEVICES") != "":
        raise RuntimeError("CPU Ray gate must hide CUDA")
    # Apply the controlled environment before importing torch/Ray or the
    # Task83 module, so the driver and the real child both see CUDA hidden.
    os.environ.update(env)
    gpu_before = gpu_snapshot()

    sys.path.insert(0, str(RUNTIME))
    sys.path.insert(0, str(TASK86_RECOVERY))
    sys.path.insert(0, str(TASK83_TRAINER.parent))
    sys.path.insert(0, str(SKYRL_ROOT))
    shim = importlib.import_module(ENTRYPOINT_MODULE)
    if Path(shim.__spec__.origin).resolve(strict=True) != (RUNTIME / f"{ENTRYPOINT_MODULE}.py").resolve(strict=True):
        raise RuntimeError("driver resolved Task83 stable entrypoint outside Task89 runtime")
    if sha(TASK83_TRAINER) != TASK83_SHA:
        raise RuntimeError("Task83 trainer changed during Task89 Ray gate")
    import torch
    if torch.cuda.is_initialized() or torch.cuda.device_count() != 0 or "vllm" in sys.modules:
        raise RuntimeError("CPU gate initialized CUDA or imported vLLM before Ray")

    runner_spec = importlib.util.spec_from_file_location("task89_task86_runner", TASK86_RUNNER)
    runner = importlib.util.module_from_spec(runner_spec)
    sys.modules[runner_spec.name] = runner
    runner_spec.loader.exec_module(runner)
    runner.RAY_CHILD_TEMPLATE_HOOK_PATH = RUNTIME / "task86_ray_child_template_hook.py"
    ray = importlib.import_module("ray")
    runner.install_ray_remote_task_wrapper(ray, env)
    target, callable_meta = build_actual_run_stub()
    if callable_meta["module"] != ENTRYPOINT_MODULE or callable_meta["trainer_sha256"] != TASK83_SHA:
        raise RuntimeError("captured Task83 callable is not the frozen stable module identity")

    worker_env = {k: v for k, v in env.items() if k not in {"RAY_ADDRESS", "RAY_REDIS_ADDRESS", "RAY_JOB_ID"}}
    ray.init(num_cpus=2, num_gpus=0, include_dashboard=False, _temp_dir=str(RAY_TMP),
             object_store_memory=96 * 1024 * 1024, logging_level="ERROR", ignore_reinit_error=False)
    try:
        remote = ray.remote(num_cpus=1, runtime_env={"env_vars": worker_env})(target)
        child = ray.get(remote.remote({"trainer": {"policy": {"model": {"path": str(M3_VIEW)}}}}), timeout=120)
    finally:
        ray.shutdown()
    gpu_after = gpu_snapshot()
    if child.get("pid") == os.getpid() or child.get("hostname") != socket.gethostname():
        raise RuntimeError(f"Ray target did not execute in a separate local child: {child}")
    expected = {
        "module_name": ENTRYPOINT_MODULE,
        "trainer_file": str(TASK83_TRAINER),
        "trainer_sha256": TASK83_SHA,
        "shim_path": str((RUNTIME / f"{ENTRYPOINT_MODULE}.py").resolve()),
        "shim_sha256": sha(RUNTIME / f"{ENTRYPOINT_MODULE}.py"),
        "shim_bound_trainer_sha256": TASK83_SHA,
        "serialized_callable_module": ENTRYPOINT_MODULE,
        "serialized_callable_name": "run",
        "serialized_callable_code_filename": str(TASK83_TRAINER),
        "cuda_initialized": False,
        "vllm_imported": False,
    }
    mismatch = {k: (child.get(k), v) for k, v in expected.items() if child.get(k) != v}
    if mismatch or any(child.get(k) != 0 for k in COUNTERS):
        raise RuntimeError(f"Ray child identity/counter mismatch: {mismatch}; child={child}")
    child_receipts = sorted(ATTESTATIONS.glob("task89_ray_child.*.json"))
    if len(child_receipts) != 1:
        raise RuntimeError(f"expected exactly one durable Task89 Ray child attestation, got {len(child_receipts)}")
    gpu_json = json.dumps(gpu_before, sort_keys=True), json.dumps(gpu_after, sort_keys=True)
    if len(gpu_before["gpus"]) != 8 or len(gpu_after["gpus"]) != 8 or gpu_before["compute_processes"] or gpu_after["compute_processes"]:
        raise RuntimeError("GPU compute appeared during the CPU-only Ray gate")
    receipt = {
        "schema": "task89-real-cpu-ray-entrypoint-gate-v1",
        "status": "TASK89_REAL_CPU_RAY_ENTRYPOINT_GATE_PASS_NO_MODEL",
        "hostname": socket.gethostname(), "created_unix": time.time(),
        "python": sys.executable, "python_version": sys.version,
        "ray_version": importlib.metadata.version("ray"),
        "task86_runner_path": str(TASK86_RUNNER), "task86_runner_sha256": sha(TASK86_RUNNER),
        "task83_trainer_path": str(TASK83_TRAINER), "task83_trainer_sha256": TASK83_SHA,
        "entrypoint_shim_path": str(RUNTIME / f"{ENTRYPOINT_MODULE}.py"),
        "entrypoint_shim_sha256": sha(RUNTIME / f"{ENTRYPOINT_MODULE}.py"),
        "ray_hook_path": str(RUNTIME / "task86_ray_child_template_hook.py"),
        "ray_hook_sha256": sha(RUNTIME / "task86_ray_child_template_hook.py"),
        "callable_identity": callable_meta, "ray_child": child,
        "child_attestation_paths": [str(p) for p in child_receipts],
        "gpu_snapshot_before": gpu_before, "gpu_snapshot_after": gpu_after,
        "cuda_initialized": False, "vllm_imported": False,
        "trainer_main_called": False, "model_loaded": False,
        "model_calls": 0, "generation_requests": 0, "rollouts": 0,
        "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
        "endpoint_trajectories": 0, "training_run_root_created": False,
        "training_claim_created": False,
    }
    receipt_sha = write_exclusive(RECEIPT, receipt)
    return {"status": receipt["status"], "receipt_path": str(RECEIPT),
            "receipt_sha256": receipt_sha, "ray_child_pid": child["pid"],
            "callable_module": callable_meta["module"], "counts": {k: child[k] for k in COUNTERS}}


if __name__ == "__main__":
    try:
        print(json.dumps(run_gate(), sort_keys=True, indent=2))
    except BaseException as exc:
        failure = {"schema": "task89-real-cpu-ray-entrypoint-gate-v1-failure",
                   "status": "TASK89_REAL_CPU_RAY_ENTRYPOINT_GATE_FAIL",
                   "hostname": socket.gethostname(), "exception_type": type(exc).__name__,
                   "exception": str(exc), "traceback": __import__("traceback").format_exc()[-10000:],
                   "model_calls": 0, "generation_requests": 0, "rollouts": 0,
                   "optimizer_updates": 0, "evaluations": 0}
        if STATUS.is_dir() and not FAILURE.exists():
            write_exclusive(FAILURE, failure)
        raise
