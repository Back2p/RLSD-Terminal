"""Bounded Task43 CUDA-only smoke using the pinned Task36 actor/engine path."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from task43_harness import (
    LiveOps,
    PreflightPlan,
    run_model_free_preflight,
    wait_for_owned_process_exit,
)

ROOT = Path("/mnt/data/ywj/formal_v23_task43_grpo_contract_20261009T145329Z")
TASK36_ROOT = Path("/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z")
TASK41_ROOT = Path("/mnt/data/ywj/formal_v23_task41_grpo_contract_20261009T125721Z")
MODEL = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
CONFIG = TASK36_ROOT / "config.json"
FROZEN_INPUT = TASK41_ROOT / "stageB_first_mixed_batch.json"
FROZEN_INPUT_SHA256 = "fde193e8322eae13ac10c6c668a3c4584bee5c297f40fc680a017fe956559115"
CONFIG_SHA256 = "4d4e2abffc76f124450dbd742ee2df584d9a4699c7db056d2f17c7062edb7e3a"
DEADLINE = 1791602960
ATTEMPT = ROOT / "stageB" / "smoke_002"
RAW_RESULT = ATTEMPT / "TASK42_GPU_MAPPING_SMOKE.json"
EVENTS = ATTEMPT / "phase_events.jsonl"
STAGEB_PREFLIGHT = ROOT / "stageA" / "TASK43_STAGEB_PREFLIGHT_002.json"
FINAL_RESULT = ROOT / "stageB" / "TASK43_STAGEB_SMOKE_002.json"


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def fsync_exclusive(path: Path, payload: dict) -> str:
    data = (json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)
    parent_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)
    return hashlib.sha256(data).hexdigest()


def append_event(event: dict) -> None:
    data = (json.dumps({"utc": utc(), **event}, sort_keys=True, allow_nan=False) + "\n").encode()
    fd = os.open(EVENTS, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)


def docker_snapshot() -> dict:
    def invoke(argv):
        try:
            completed = subprocess.run(argv, capture_output=True, text=True, timeout=8, check=False)
            return {
                "argv": argv,
                "returncode": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        except Exception as exc:
            return {"argv": argv, "exception": f"{type(exc).__name__}: {str(exc)[:500]}"}

    listed = invoke(["docker", "ps", "--format", "{{.ID}}|{{.Names}}|{{.Status}}"])
    stats = invoke(["docker", "stats", "--no-stream", "--format", "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}"])
    inspections = []
    if listed.get("returncode") == 0:
        for line in listed.get("stdout", "").splitlines():
            container_id = line.split("|", 1)[0].strip()
            if container_id:
                inspections.append(
                    invoke(["docker", "inspect", "--format", "{{.Name}}|{{json .HostConfig.DeviceRequests}}", container_id])
                )
    return {"ps": listed, "stats": stats, "device_requests": inspections}


def make_plan(output_root: Path) -> PreflightPlan:
    return PreflightPlan(
        expected_host="lh4090-node031",
        task_root=ROOT,
        output_root=output_root,
        claim_paths=(ROOT / "DIAGNOSTIC_CLAIM.json", ROOT / "TRAIN_CLAIM.json"),
        model_path=MODEL,
        config_path=CONFIG,
        expected_config_sha256=CONFIG_SHA256,
        absolute_deadline_epoch=DEADLINE,
        expected_file_sha256=((FROZEN_INPUT, FROZEN_INPUT_SHA256),),
        disk_guard_bytes=1_000_000_000_000,
        reservation_bytes=2_000_000_000,
    )


def safe_gpu_row(role: str, rank: int, local_rank: int, phase: str) -> dict:
    import ray
    import torch

    row = {
        "role": role,
        "rank": int(rank),
        "local_rank": int(local_rank),
        "pid": os.getpid(),
        "ray_gpu_ids": [float(x) for x in ray.get_gpu_ids()],
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "local_rank_env": os.environ.get("LOCAL_RANK"),
        "cuda_initialized": bool(torch.cuda.is_initialized()),
        "phase": phase,
    }
    if phase == "pre_strategy" or phase == "pre_process_group":
        return row
    if not torch.cuda.is_initialized():
        row["device_attestation_error"] = "CUDA_NOT_INITIALIZED_AFTER_PRODUCTION_INIT"
        return row
    device = int(torch.cuda.current_device())
    props = torch.cuda.get_device_properties(device)
    uuid = getattr(props, "uuid", None)
    if isinstance(uuid, bytes):
        uuid = uuid.decode("ascii", errors="replace")
    tensor = torch.empty((4 * 1024 * 1024,), dtype=torch.float32, device=device)
    torch.cuda.synchronize()
    row.update(
        {
            "logical_device": device,
            "physical_uuid_from_torch": str(uuid) if uuid is not None else None,
            "device_name": props.name,
            "bounded_tensor_bytes": int(tensor.numel() * tensor.element_size()),
        }
    )
    del tensor
    torch.cuda.empty_cache()
    torch.cuda.synchronize()
    return row


def install_worker_hook() -> None:
    already_imported = "torch" in sys.modules
    cuda_before = False
    if already_imported:
        import torch
        cuda_before = bool(torch.cuda.is_initialized())
    import task40_hooks
    task40_hooks.install()
    import torch
    cuda_after = bool(torch.cuda.is_initialized())
    append_event(
        {
            "component": "ray_worker_setup_hook",
            "pid": os.getpid(),
            "torch_preimported": already_imported,
            "cuda_initialized_before_hook": cuda_before,
            "cuda_initialized_after_task40_hook": cuda_after,
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        }
    )


def install_task36_actor_attestations(policy_cls, ref_cls) -> None:
    from skyrl_train.distributed.fsdp_strategy import FSDPStrategy

    def wrap_process_group_init(cls, role):
        original = cls.init_worker_process_group

        def observed(self, *args, **kwargs):
            before = safe_gpu_row(role, self._rank, self._local_rank, "pre_process_group")
            append_event({"component": role, "event": "before_init_worker_process_group", **before})
            result = original(self, *args, **kwargs)
            after = safe_gpu_row(role, self._rank, self._local_rank, "after_process_group")
            append_event({"component": role, "event": "after_init_worker_process_group", **after})
            self.task43_process_group_init = after
            return result

        cls.init_worker_process_group = observed

    wrap_process_group_init(policy_cls, "policy")
    wrap_process_group_init(ref_cls, "reference")

    def policy_probe(self):
        before = safe_gpu_row("policy", self._rank, self._local_rank, "pre_strategy")
        append_event({"component": "policy", "event": "before_FSDPStrategy.setup_distributed", **before})
        strategy = FSDPStrategy(
            fsdp_config=self.cfg.trainer.policy.fsdp_config,
            optimizer_config=self.cfg.trainer.policy.optimizer_config,
            fsdp_strategy=self.cfg.trainer.strategy,
            seed=self.cfg.trainer.seed,
            micro_train_batch_size_per_gpu=self.cfg.trainer.micro_train_batch_size_per_gpu,
            train_batch_size=self.cfg.trainer.train_batch_size,
        )
        strategy.setup_distributed()
        after = safe_gpu_row("policy", self._rank, self._local_rank, "after_strategy")
        append_event({"component": "policy", "event": "after_FSDPStrategy.setup_distributed", **after})
        return {
            "process_group_init": self.task43_process_group_init,
            "initial": before,
            "after": after,
            "mesh_rank_dim0": strategy.device_mesh.get_local_rank(mesh_dim=0),
            "mesh_shape": list(strategy.device_mesh.mesh.shape),
        }

    def ref_probe(self):
        before = safe_gpu_row("reference", self._rank, self._local_rank, "pre_strategy")
        append_event({"component": "reference", "event": "before_FSDPStrategy.setup_distributed", **before})
        strategy = FSDPStrategy(
            fsdp_config=self.cfg.trainer.ref.fsdp_config,
            fsdp_strategy=self.cfg.trainer.strategy,
            seed=self.cfg.trainer.seed,
            micro_train_batch_size_per_gpu=self.cfg.trainer.micro_train_batch_size_per_gpu,
            train_batch_size=self.cfg.trainer.train_batch_size,
        )
        strategy.setup_distributed()
        after = safe_gpu_row("reference", self._rank, self._local_rank, "after_strategy")
        append_event({"component": "reference", "event": "after_FSDPStrategy.setup_distributed", **after})
        return {
            "process_group_init": self.task43_process_group_init,
            "initial": before,
            "after": after,
            "mesh_rank_dim0": strategy.device_mesh.get_local_rank(mesh_dim=0),
            "mesh_shape": list(strategy.device_mesh.mesh.shape),
        }

    policy_cls.task42_probe = policy_probe
    ref_cls.task42_probe = ref_probe


def shared_preflight_again() -> list[dict]:
    # Task42's main creates its attempt directory before this call. Bind the
    # actual raw output file as the collision target, using the same helper.
    result = run_model_free_preflight(make_plan(RAW_RESULT), LiveOps())
    return result["gpus"]


def main() -> int:
    ROOT.joinpath("stageB").mkdir(mode=0o700, exist_ok=True)
    preflight = None
    try:
        preflight = run_model_free_preflight(make_plan(ATTEMPT), LiveOps())
    except Exception as exc:
        payload = {
            "created_utc": utc(),
            "status": "BLOCKED_BEFORE_SMOKE",
            "preflight_helper_sha256": hashlib.sha256((HERE / "task43_harness.py").read_bytes()).hexdigest(),
            "error_type": type(exc).__name__,
            "error": str(exc)[:2000],
            "model_calls": 0,
            "generation": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "evaluation_trajectories": 0,
        }
        payload["sha256"] = fsync_exclusive(STAGEB_PREFLIGHT, payload)
        print(json.dumps(payload, sort_keys=True, indent=2))
        return 2

    preflight_payload = {
        "created_utc": utc(),
        "status": "PASS_PRE_MODEL_STAGEB_PREFLIGHT",
        "preflight_helper_sha256": hashlib.sha256((HERE / "task43_harness.py").read_bytes()).hexdigest(),
        "smoke_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "preflight": preflight,
        "docker_resource_snapshot": docker_snapshot(),
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation_trajectories": 0,
    }
    preflight_payload["sha256"] = fsync_exclusive(STAGEB_PREFLIGHT, preflight_payload)

    # Import the preserved Task42 driver only after the shared, read-only gate.
    import task42_gpu_mapping_smoke_attempt003 as base
    import task42_vllm_probe as prior_probe
    import task43_vllm_probe

    base.TASK42_ROOT = ROOT
    base.TASK36_ROOT = TASK36_ROOT
    base.TASK41_ROOT = TASK41_ROOT
    base._assert_live_preflight = shared_preflight_again
    base._install_attestation_methods = install_task36_actor_attestations
    prior_probe.Task42NoModelEngineProbe = task43_vllm_probe.Task43NoModelEngineProbe
    base.RUNTIME08_PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"

    for path in (
        TASK41_ROOT / "source",
        TASK41_ROOT / "source" / "task40_base",
        TASK36_ROOT / "runtime",
        TASK36_ROOT / "runtime" / "terminal_overlay",
        TASK36_ROOT / "skyrl",
    ):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    bootstrap = importlib.import_module("task41_ray_bootstrap")
    original_install_local = bootstrap.install_local_ray_init
    original_alarm = signal.alarm

    def install_local_with_task43_hook(ray_module, *args, runtime_env_updates=None, env_vars=None, **kwargs):
        updates = dict(runtime_env_updates or {})
        updates["worker_process_setup_hook"] = "task43_gpu_smoke.install_worker_hook"
        env = dict(env_vars or {})
        env["TASK43_STAGEB_EVENT_PATH"] = str(EVENTS)
        os.environ["TASK43_STAGEB_EVENT_PATH"] = str(EVENTS)
        return original_install_local(
            ray_module,
            *args,
            runtime_env_updates=updates,
            env_vars=env,
            **kwargs,
        )

    bootstrap.install_local_ray_init = install_local_with_task43_hook
    before = time.monotonic()
    def capped_alarm(seconds: int) -> int:
        # Reserve bounded time for natural worker shutdown, postflight, and seal.
        return original_alarm(min(seconds, 150) if seconds else 0)

    signal.alarm = capped_alarm
    old_argv = sys.argv
    sys.argv = [str(HERE / "task42_gpu_mapping_smoke_attempt003.py"), "--attempt", "smoke_002"]
    return_code = 2
    driver_exception = None
    try:
        return_code = base.main()
    except BaseException as exc:
        driver_exception = {"type": type(exc).__name__, "message": str(exc)[:2000]}
    finally:
        sys.argv = old_argv
        signal.alarm = original_alarm
        bootstrap.install_local_ray_init = original_install_local

    raw = json.loads(RAW_RESULT.read_text()) if RAW_RESULT.is_file() else None
    event_rows = [json.loads(line) for line in EVENTS.read_text().splitlines()] if EVENTS.is_file() else []
    vllm_rows = raw.get("vllm_tp4", {}).get("workers", []) if raw else []
    policy_rows = raw.get("policy", []) if raw else []
    ref_rows = raw.get("reference", []) if raw else []
    vllm_ids = [row.get("physical_uuid_from_torch") for row in vllm_rows]
    policy_ids = [row.get("after", {}).get("physical_uuid_from_torch") for row in policy_rows]
    ref_ids = [row.get("after", {}).get("physical_uuid_from_torch") for row in ref_rows]
    load_barriers = [row for row in event_rows if row.get("phase") == "LOAD_MODEL_INTERCEPTED_BEFORE_DISPATCH"]
    all_pids = (raw or {}).get("own_compute_pids", [])
    shutdown_wait = None
    shutdown_wait_error = None
    if raw and isinstance(all_pids, list):
        try:
            shutdown_wait = wait_for_owned_process_exit(
                all_pids,
                LiveOps(),
                timeout_seconds=90,
                poll_interval_seconds=1,
            )
        except Exception as exc:
            shutdown_wait_error = {"type": type(exc).__name__, "message": str(exc)[:1000]}
    status = "PASS_ALL_ROLES_NO_MODEL_LOAD"
    reasons = []
    if driver_exception is not None:
        reasons.append("TASK42_DRIVER_RAISED:" + driver_exception["type"])
    if return_code != 0 or not raw or raw.get("status") != "PASS_ALL_ROLES":
        reasons.append("TASK42_DRIVER_PATH_NOT_PASS_ALL_ROLES")
    if (len(policy_rows), len(ref_rows), len(vllm_rows)) != (4, 4, 4):
        reasons.append("ROLE_ROW_COUNTS_NOT_4_4_4")
    if len(set(policy_ids)) != 4 or set(policy_ids) != set(ref_ids):
        reasons.append("POLICY_REFERENCE_UUID_RELATION_INVALID")
    if len(set(vllm_ids)) != 4 or not set(vllm_ids).isdisjoint(set(policy_ids) | set(ref_ids)):
        reasons.append("VLLM_TP4_UUID_RELATION_INVALID")
    if len(set(policy_ids) | set(vllm_ids)) != 8:
        reasons.append("EXPECTED_EIGHT_PHYSICAL_GPU_UUIDS_NOT_OBSERVED")
    if len(load_barriers) != 1:
        reasons.append("LOAD_MODEL_BARRIER_NOT_SINGLETON")
    if any(
        row.get("component") == "ray_worker_setup_hook"
        and row.get("cuda_initialized_after_task40_hook")
        for row in event_rows
    ):
        reasons.append("CUDA_CONTEXT_CREATED_BY_PRE_DEVICE_SETUP_HOOK")
    if any(row.get("phase") == "after_init_device" and row.get("bounded_tensor_bytes") != 16 * 1024 * 1024 for row in event_rows):
        reasons.append("BOUNDED_TENSOR_SIZE_INVALID")
    if raw and raw.get("model_activity") != {
        "qwen_init": 0, "forward_rows": 0, "generation": 0, "optimizer_updates": 0,
        "critic": 0, "teacher": 0, "endpoint": 0,
    }:
        reasons.append("MODEL_ACTIVITY_COUNTER_NONZERO")
    if not isinstance(all_pids, list) or any(not isinstance(pid, int) or pid <= 0 for pid in all_pids):
        reasons.append("TASK43_OWNED_PID_EVIDENCE_MISSING_OR_MALFORMED")
    elif raw and not set(raw.get("post_shutdown_compute_pids", [])).issubset(set(all_pids)):
        reasons.append("TASK43_POST_SHUTDOWN_PID_NOT_IN_OWNED_SET")
    if shutdown_wait_error is not None:
        reasons.append("TASK43_OWNED_PROCESS_SHUTDOWN_SCAN_ERROR")
    elif shutdown_wait is None or shutdown_wait.get("status") != "PASS_OWNED_PROCESSES_EXITED_NATURALLY":
        reasons.append("TASK43_OWNED_PROCESSES_DID_NOT_EXIT_NATURALLY")
    if reasons:
        status = "FAIL_OR_INCOMPLETE"

    postflight = None
    postflight_error = None
    if time.monotonic() - before >= 260:
        postflight_error = {"type": "TimeoutError", "message": "TASK43_SMOKE_TOTAL_BUDGET_EXHAUSTED"}
        status = "FAIL_OR_INCOMPLETE"
    try:
        if postflight_error is None:
            postflight = run_model_free_preflight(
                make_plan(ATTEMPT / "TASK43_POST_SMOKE_ABSENT_SENTINEL"), LiveOps()
            )
    except Exception as exc:
        postflight_error = {"type": type(exc).__name__, "message": str(exc)[:1000]}
        status = "FAIL_OR_INCOMPLETE"

    payload = {
        "created_utc": utc(),
        "status": status,
        "driver_exception": driver_exception,
        "elapsed_seconds_including_driver": round(time.monotonic() - before, 3),
        "preflight_sha256": preflight_payload["sha256"],
        "postflight": postflight,
        "postflight_error": postflight_error,
        "owned_process_shutdown_wait": shutdown_wait,
        "owned_process_shutdown_wait_error": shutdown_wait_error,
        "task42_driver_raw_result": raw,
        "task42_driver_raw_result_sha256": hashlib.sha256(RAW_RESULT.read_bytes()).hexdigest() if RAW_RESULT.is_file() else None,
        "phase_events": event_rows,
        "load_model_barriers": load_barriers,
        "role_rows": {"policy": len(policy_rows), "reference": len(ref_rows), "vllm_tp4": len(vllm_rows)},
        "role_uuids": {"policy": policy_ids, "reference": ref_ids, "vllm_tp4": vllm_ids},
        "own_compute_pids": all_pids,
        "failure_reasons": reasons,
        "task42_source_sha256": {
            "driver": hashlib.sha256((HERE / "task42_gpu_mapping_smoke_attempt003.py").read_bytes()).hexdigest(),
            "probe": hashlib.sha256((HERE / "task42_vllm_probe.py").read_bytes()).hexdigest(),
        },
        "task43_source_sha256": {
            "smoke": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "vllm_probe": hashlib.sha256((HERE / "task43_vllm_probe.py").read_bytes()).hexdigest(),
            "helper": hashlib.sha256((HERE / "task43_harness.py").read_bytes()).hexdigest(),
        },
        "model_calls": 0,
        "model_weight_loads": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation_trajectories": 0,
    }
    payload["sha256"] = fsync_exclusive(FINAL_RESULT, payload)
    print(json.dumps(payload, sort_keys=True, indent=2))
    return 0 if status == "PASS_ALL_ROLES_NO_MODEL_LOAD" else 2


if __name__ == "__main__":
    raise SystemExit(main())
