"""Task43's real-config TP4 vLLM seam, stopped before any model load."""
from __future__ import annotations

import json
import os
from pathlib import Path

import ray
import torch
from vllm.executor.ray_distributed_executor import RayDistributedExecutor
from vllm.executor.ray_utils import RayWorkerWrapper


class StopBeforeModelLoad(RuntimeError):
    pass


def append_event(event: dict) -> None:
    target = Path(os.environ["TASK43_STAGEB_EVENT_PATH"])
    target.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(event, sort_keys=True, allow_nan=False) + "\n").encode()
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)


def worker_snapshot(wrapper, phase: str) -> dict:
    worker = getattr(wrapper, "worker", None)
    row = {
        "phase": phase,
        "pid": os.getpid(),
        "rpc_rank": getattr(wrapper, "rpc_rank", None),
        "rank": getattr(worker, "rank", None),
        "local_rank": getattr(worker, "local_rank", None),
        "ray_gpu_ids": [float(x) for x in ray.get_gpu_ids()],
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "local_rank_env": os.environ.get("LOCAL_RANK"),
        "cuda_initialized": bool(torch.cuda.is_initialized()),
    }
    if phase != "after_init_device":
        return row
    if not torch.cuda.is_initialized():
        row["device_attestation_error"] = "CUDA_NOT_INITIALIZED_AFTER_WORKER_INIT_DEVICE"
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
            "physical_uuid": str(uuid) if uuid is not None else None,
            "physical_uuid_from_torch": str(uuid) if uuid is not None else None,
            "device_name": props.name,
            "bounded_tensor_bytes": int(tensor.numel() * tensor.element_size()),
            "cuda_initialized_after": bool(torch.cuda.is_initialized()),
        }
    )
    del tensor
    torch.cuda.empty_cache()
    torch.cuda.synchronize()
    return row


class Task43ObservedRayWorkerWrapper(RayWorkerWrapper):
    """Use the pinned vLLM wrapper and attest around its real init_device RPC."""

    def execute_method(self, method, *args, **kwargs):
        method_name = method.decode() if isinstance(method, bytes) else method
        if method_name != "init_device":
            return super().execute_method(method, *args, **kwargs)
        before = worker_snapshot(self, "before_init_device")
        append_event({"component": "vllm_worker", **before})
        result = super().execute_method(method, *args, **kwargs)
        after = worker_snapshot(self, "after_init_device")
        append_event({"component": "vllm_worker", **after})
        return after


class Task43NoModelRayExecutor(RayDistributedExecutor):
    """Run the pinned executor constructor but stop exactly at load_model."""

    def __init__(self, *args, **kwargs):
        self.task43_init_device_rows = []
        self.task43_stopped_before_model_load = False
        self.task43_owned_actor_cleanup_errors = []
        try:
            super().__init__(*args, **kwargs)
        except StopBeforeModelLoad:
            self.task43_stopped_before_model_load = True
            handles = list(getattr(self, "workers", []))
            driver = getattr(self, "driver_worker", None)
            actor_handle_type = getattr(ray.actor, "ActorHandle", ())
            if driver is not None and isinstance(driver, actor_handle_type):
                handles.append(driver)
            dummy = getattr(self, "driver_dummy_worker", None)
            if dummy is not None and isinstance(dummy, actor_handle_type):
                handles.append(dummy)
            seen = set()
            for handle in handles:
                actor_id = str(getattr(handle, "_actor_id", id(handle)))
                if actor_id in seen:
                    continue
                seen.add(actor_id)
                try:
                    ray.kill(handle, no_restart=True)
                except Exception as exc:
                    self.task43_owned_actor_cleanup_errors.append(
                        {"actor_id": actor_id, "type": type(exc).__name__, "message": str(exc)[:500]}
                    )
            append_event(
                {
                    "component": "vllm_executor",
                    "phase": "stopped_before_model_load_and_owned_actors_killed",
                    "owned_actor_count": len(seen),
                    "cleanup_errors": self.task43_owned_actor_cleanup_errors,
                }
            )

    def _run_workers(self, method, *args, **kwargs):
        if method == "load_model":
            self.task43_stopped_before_model_load = True
            append_event(
                {
                    "component": "vllm_executor",
                    "phase": "LOAD_MODEL_INTERCEPTED_BEFORE_DISPATCH",
                    "model_load_dispatch": False,
                    "generation": 0,
                }
            )
            raise StopBeforeModelLoad("TASK43_STOP_BEFORE_VLLM_LOAD_MODEL")
        result = super()._run_workers(method, *args, **kwargs)
        if method == "init_device":
            self.task43_init_device_rows = result
        return result


class NoModelEngineResult:
    def __init__(self, state: dict):
        self.task43_state = state


class Task43NoModelEngineProbe:
    """Factory-compatible actor that invokes SkyRL's real async engine class."""

    def __init__(self, **kwargs):
        import vllm
        import vllm.executor.ray_distributed_executor as executor_module
        from skyrl_train.inference_engines.vllm.vllm_engine import AsyncVLLMInferenceEngine

        executor_module.RayWorkerWrapper = Task43ObservedRayWorkerWrapper
        original = vllm.AsyncLLMEngine.from_engine_args

        def from_engine_args_no_model(cls, engine_args, *args, **call_kwargs):
            config = engine_args.create_engine_config()
            if config.parallel_config.distributed_executor_backend != "ray":
                raise RuntimeError("TASK43_EXPECTED_RAY_EXECUTOR_BACKEND")
            config.parallel_config.distributed_executor_backend = Task43NoModelRayExecutor
            executor = Task43NoModelRayExecutor(config)
            if not executor.task43_stopped_before_model_load:
                raise RuntimeError("TASK43_MODEL_LOAD_BARRIER_NOT_REACHED")
            if executor.task43_owned_actor_cleanup_errors:
                raise RuntimeError("TASK43_OWNED_VLLM_ACTOR_CLEANUP_FAILED")
            state = {
                "executor_class": f"{type(executor).__module__}.{type(executor).__qualname__}",
                "real_vllm_config": True,
                "tensor_parallel_size": int(config.parallel_config.tensor_parallel_size),
                "max_model_len": int(config.model_config.max_model_len),
                "worker_init_device_rows": executor.task43_init_device_rows,
                "stopped_before_model_load": True,
                "model_load_dispatch": False,
                "generation": 0,
                "optimizer_updates": 0,
                "critic_calls": 0,
                "teacher_forwards": 0,
            }
            return NoModelEngineResult(state)

        vllm.AsyncLLMEngine.from_engine_args = classmethod(from_engine_args_no_model)
        try:
            self.engine = AsyncVLLMInferenceEngine(**kwargs)
        finally:
            vllm.AsyncLLMEngine.from_engine_args = original
        self.parent = {
            "pid": os.getpid(),
            "ray_gpu_ids": [float(x) for x in ray.get_gpu_ids()],
            "cuda_visible_devices_after_skyrl_setup": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "vllm_ray_per_worker_gpus": os.environ.get("VLLM_RAY_PER_WORKER_GPUS"),
            "vllm_ray_bundle_indices": os.environ.get("VLLM_RAY_BUNDLE_INDICES"),
            "real_skyrl_async_engine_class": type(self.engine).__qualname__,
            "model_load_skipped": bool(self.engine.llm.task43_state["stopped_before_model_load"]),
        }

    def task42_collect(self):
        return {"parent": self.parent, "workers": self.engine.llm.task43_state["worker_init_device_rows"]}
