"""CPU contract tests against the installed, pinned vLLM/Ray Python APIs.

Run only with the Task36 runtime Python. This imports API modules but never
calls ray.init, torch.cuda device/properties/allocation APIs, model loading, or
any model/runtime workload.
"""
from __future__ import annotations

import contextlib
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cloudpickle
import torch


class PinnedVLLMWorkerRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cuda_initialized_at_import = bool(torch.cuda.is_initialized())
        import vllm.executor.ray_distributed_executor as ray_exec
        import vllm.worker.worker_base as worker_base
        cls.ray_exec = ray_exec
        cls.worker_base = worker_base
        if torch.cuda.is_initialized():
            raise AssertionError("CPU contract import unexpectedly initialized CUDA")

    def make_worker_config(self):
        class RecordingWorker:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        config = SimpleNamespace(model_config=None)
        config.parallel_config = SimpleNamespace(
            worker_cls=cloudpickle.dumps(RecordingWorker),
            worker_extension_cls=None,
        )
        return config

    def call_real_init_worker(self, wrapper, all_kwargs):
        wb = self.worker_base
        with (
            patch.object(wb, "enable_trace_function_call_for_thread", lambda _cfg: None),
            patch.object(wb, "set_current_vllm_config", lambda _cfg: contextlib.nullcontext()),
            patch("vllm.plugins.load_general_plugins", lambda: None),
        ):
            wb.WorkerWrapperBase.init_worker(wrapper, all_kwargs)

    def test_real_pinned_worker_init_indexes_full_kwargs_by_internal_rpc_rank(self):
        config = self.make_worker_config()
        rows = [
            {"vllm_config": config, "rank": rank, "marker": f"row-{rank}"}
            for rank in range(4)
        ]
        for rpc_rank in (0, 2, 1, 3):
            wrapper = self.worker_base.WorkerWrapperBase(config, rpc_rank=rpc_rank)
            self.call_real_init_worker(wrapper, rows)
            self.assertEqual(wrapper.worker.kwargs["rank"], rpc_rank)
            self.assertEqual(wrapper.worker.kwargs["marker"], f"row-{rpc_rank}")
        self.assertFalse(torch.cuda.is_initialized())

    def test_actual_ray_executor_dispatch_passes_whole_table_without_handle_rank_access(self):
        config = self.make_worker_config()
        rows = [
            {"vllm_config": config, "rank": rank, "marker": f"row-{rank}"}
            for rank in range(4)
        ]
        wb = self.worker_base

        class Immediate:
            def __init__(self, value):
                self.value = value

        class FakeRay:
            @staticmethod
            def get(refs):
                if isinstance(refs, list):
                    return [ref.value for ref in refs]
                return refs.value

        class RemoteMethod:
            def __init__(self, actor):
                self.actor = actor

            def remote(self, method, *args, **kwargs):
                return Immediate(self.actor._dispatch(method, *args, **kwargs))

        class ActorHandle:
            """Only exposes RPC method; instance data is unavailable to driver."""

            def __init__(self, rpc_rank):
                self._wrapper = wb.WorkerWrapperBase(config, rpc_rank=rpc_rank)

            @property
            def execute_method(self):
                return RemoteMethod(self)

            def _dispatch(self, method, *args, **kwargs):
                if method == "adjust_rank":
                    return wb.WorkerWrapperBase.adjust_rank(self._wrapper, *args, **kwargs)
                if method == "init_worker":
                    self.call_test.call_real_init_worker(self._wrapper, *args, **kwargs)
                    return {"rpc_rank": self._wrapper.rpc_rank, "worker": self._wrapper.worker}
                raise AssertionError(f"unexpected RPC method: {method}")

            def __getattr__(self, name):
                if name == "rpc_rank":
                    raise AttributeError("ActorHandle has no instance rpc_rank")
                raise AttributeError(name)

        class Driver:
            def __init__(self, rpc_rank, test_case):
                self.wrapper = wb.WorkerWrapperBase(config, rpc_rank=rpc_rank)
                self.test_case = test_case

            def execute_method(self, method, *args, **kwargs):
                if method == "adjust_rank":
                    return wb.WorkerWrapperBase.adjust_rank(self.wrapper, *args, **kwargs)
                if method == "init_worker":
                    self.test_case.call_real_init_worker(self.wrapper, *args, **kwargs)
                    return {"rpc_rank": self.wrapper.rpc_rank, "worker": self.wrapper.worker}
                raise AssertionError(f"unexpected driver method: {method}")

        actors = [ActorHandle(2), ActorHandle(1), ActorHandle(3)]
        for actor in actors:
            actor.call_test = self
        driver = Driver(0, self)
        executor = SimpleNamespace(
            workers=actors,
            driver_worker=driver,
            use_ray_spmd_worker=False,
        )
        rank_mapping = {2: 1, 1: 3, 3: 2}
        with patch.object(self.ray_exec, "ray", FakeRay):
            self.ray_exec.RayDistributedExecutor._run_workers(
                executor, "adjust_rank", rank_mapping
            )
            results = self.ray_exec.RayDistributedExecutor._run_workers(
                executor, "init_worker", rows
            )
        observed = [row["worker"].kwargs["rank"] for row in results]
        markers = [row["worker"].kwargs["marker"] for row in results]
        self.assertEqual(observed, [0, 1, 3, 2])
        self.assertEqual(markers, [f"row-{rank}" for rank in observed])
        self.assertFalse(torch.cuda.is_initialized())

    def test_real_task36_vllm_config_build_selects_executor_without_starting_it(self):
        import vllm
        from vllm.config import ParallelConfig
        from vllm.engine.llm_engine import LLMEngine
        from vllm.executor.executor_base import ExecutorBase

        model_path = "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B"
        previous = os.environ.get("VLLM_ENABLE_V1_MULTIPROCESSING")
        os.environ["VLLM_ENABLE_V1_MULTIPROCESSING"] = "0"
        try:
            args = vllm.AsyncEngineArgs(
                model=model_path,
                dtype="bfloat16",
                trust_remote_code=True,
                seed=17,
                max_model_len=40704,
                tensor_parallel_size=4,
                pipeline_parallel_size=1,
                distributed_executor_backend="ray",
                enforce_eager=True,
                enable_prefix_caching=False,
                gpu_memory_utilization=0.4,
                max_num_batched_tokens=4096,
                max_num_seqs=4,
                enable_chunked_prefill=True,
                worker_extension_cls="skyrl_train.inference_engines.vllm.vllm_engine.WorkerWrap",
            )
            config = args.create_engine_config()

            class NoModelExecutor(self.ray_exec.RayDistributedExecutor):
                pass

            self.assertIsInstance(config.parallel_config, ParallelConfig)
            self.assertEqual(config.parallel_config.tensor_parallel_size, 4)
            self.assertEqual(config.model_config.max_model_len, 40704)
            self.assertTrue(issubclass(NoModelExecutor, ExecutorBase))
            config.parallel_config.distributed_executor_backend = NoModelExecutor
            self.assertIs(LLMEngine._get_executor_cls(config), NoModelExecutor)
            self.assertFalse(torch.cuda.is_initialized())
        finally:
            if previous is None:
                os.environ.pop("VLLM_ENABLE_V1_MULTIPROCESSING", None)
            else:
                os.environ["VLLM_ENABLE_V1_MULTIPROCESSING"] = previous


if __name__ == "__main__":
    unittest.main(verbosity=2)
