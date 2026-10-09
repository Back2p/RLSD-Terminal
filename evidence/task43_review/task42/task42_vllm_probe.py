"""Model-free wrapper for the pinned vLLM Ray placement/device path."""
from __future__ import annotations

import os
from types import SimpleNamespace

import ray
import torch
from vllm.config import ParallelConfig, set_current_vllm_config
from vllm.executor.ray_distributed_executor import RayDistributedExecutor
from vllm.executor.ray_utils import RayWorkerWrapper


class Task42ObservedRayWorkerWrapper(RayWorkerWrapper):
    def task42_attest_device(self, worker_kwargs: dict) -> dict:
        from vllm.worker.worker import Worker

        before = {
            "pid": os.getpid(),
            "rpc_rank": self.rpc_rank,
            "rank": worker_kwargs["rank"],
            "local_rank": worker_kwargs["local_rank"],
            "ray_gpu_ids": [float(x) for x in ray.get_gpu_ids()],
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "local_rank_env_before_init": os.environ.get("LOCAL_RANK"),
            "cuda_initialized_before_worker_init_device": bool(torch.cuda.is_initialized()),
            "worker_init_device_source": "vllm.worker.worker.Worker.init_device",
        }
        cfg = worker_kwargs["vllm_config"]
        probe = object.__new__(Worker)
        probe.vllm_config = cfg
        probe.parallel_config = cfg.parallel_config
        probe.model_config = SimpleNamespace(dtype=torch.bfloat16, seed=17)
        probe.cache_config = SimpleNamespace(cache_dtype="auto")
        probe.device_config = SimpleNamespace(device=torch.device("cuda"))
        probe.local_rank = int(worker_kwargs["local_rank"])
        probe.rank = int(worker_kwargs["rank"])
        probe.distributed_init_method = worker_kwargs["distributed_init_method"]
        probe.is_driver_worker = bool(worker_kwargs["is_driver_worker"])
        probe.speculative_config = None
        probe.kv_transfer_config = None
        with set_current_vllm_config(cfg):
            Worker.init_device(probe)
        props = torch.cuda.get_device_properties(torch.cuda.current_device())
        uuid = getattr(props, "uuid", None)
        if isinstance(uuid, bytes):
            uuid = uuid.decode("ascii", errors="replace")
        tensor = torch.empty((4 * 1024 * 1024,), dtype=torch.float32, device=torch.cuda.current_device())
        torch.cuda.synchronize()
        before.update(
            {
                "torch_current_device_after_init_device": int(torch.cuda.current_device()),
                "physical_uuid_from_torch": str(uuid) if uuid is not None else None,
                "device_name": props.name,
                "test_tensor_bytes": int(tensor.numel() * tensor.element_size()),
                "cuda_initialized_after_worker_init_device": bool(torch.cuda.is_initialized()),
            }
        )
        del tensor
        torch.cuda.empty_cache()
        torch.cuda.synchronize()
        if torch.distributed.is_initialized():
            try:
                from vllm.distributed.parallel_state import destroy_model_parallel
                destroy_model_parallel()
            except Exception:
                pass
            torch.distributed.destroy_process_group()
        return before


class Task42NoModelRayExecutor(RayDistributedExecutor):
    def _run_workers(self, method, *args, **kwargs):
        if method == "init_worker":
            all_kwargs = args[0]
            futures = [
                worker.task42_attest_device.remote(all_kwargs[worker.rpc_rank])
                for worker in self.workers
            ]
            driver_kwargs = all_kwargs[self.driver_worker.rpc_rank]
            driver = self.driver_worker.task42_attest_device(driver_kwargs)
            self.task42_device_rows = [driver] + ray.get(futures, timeout=90)
            return self.task42_device_rows
        if method in ("init_device", "load_model"):
            # The actual Worker.init_device ran inside task42_attest_device;
            # only the subsequent vLLM model loader is intentionally skipped.
            return None
        return super()._run_workers(method, *args, **kwargs)


class Task42NoModelEngineProbe:
    def __init__(self, **kwargs):
        from ray.util.placement_group import get_current_placement_group
        from vllm.config import ParallelConfig
        import vllm.executor.ray_distributed_executor as ray_executor_module
        from skyrl_train.inference_engines.vllm.vllm_engine import setup_envvars_for_vllm

        bundle_indices = kwargs["bundle_indices"]
        setup_envvars_for_vllm(kwargs, bundle_indices)
        pg = get_current_placement_group()
        if pg is None:
            raise RuntimeError("VLLM_PROBE_HAS_NO_CURRENT_PLACEMENT_GROUP")
        parallel = ParallelConfig(
            tensor_parallel_size=4,
            pipeline_parallel_size=1,
            distributed_executor_backend="ray",
        )
        parallel.placement_group = pg
        cfg = SimpleNamespace(
            model_config=None,
            parallel_config=parallel,
            kv_transfer_config=None,
            compilation_config=SimpleNamespace(enabled_custom_ops=[], disabled_custom_ops=[]),
        )
        ray_executor_module.RayWorkerWrapper = Task42ObservedRayWorkerWrapper
        executor = Task42NoModelRayExecutor.__new__(Task42NoModelRayExecutor)
        executor.vllm_config = cfg
        executor.parallel_config = parallel
        executor.use_ray_spmd_worker = False
        executor.non_carry_over_env_vars = set()
        executor._env_vars_for_all_workers = []
        executor._init_workers_ray(pg)
        self.device_rows = executor.task42_device_rows
        self.parent = {
            "pid": os.getpid(),
            "ray_gpu_ids": [float(x) for x in ray.get_gpu_ids()],
            "cuda_visible_devices_after_setup_envvars": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "vllm_ray_per_worker_gpus": os.environ.get("VLLM_RAY_PER_WORKER_GPUS"),
            "vllm_ray_bundle_indices": os.environ.get("VLLM_RAY_BUNDLE_INDICES"),
            "model_config_is_none": cfg.model_config is None,
            "model_load_skipped": True,
        }

    def task42_collect(self):
        return {"parent": self.parent, "workers": self.device_rows}
