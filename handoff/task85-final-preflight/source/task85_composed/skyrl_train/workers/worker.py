import asyncio
import hashlib
import json
import logging
import math
import os
import socket
import time
from pathlib import Path
from typing import Dict, Optional, Type, List, Literal, Any, Tuple
from ctypes import CDLL, POINTER, Structure, c_char_p, c_int, c_ulong, c_void_p
from tqdm import tqdm
from collections import defaultdict


def _task83_attest_imported_source(module_name: str, relative_path: str, expected_env_key: str) -> None:
    gate_keys = (
        "TASK83_PLAN_SHA256",
        "TASK83_SKYRL_SOURCE_ROOT",
        "TASK83_SKYRL_WORKER_SHA256",
        "TASK83_SKYRL_PPO_UTILS_SHA256",
        "TASK83_SOURCE_ATTESTATION_DIR",
    )
    present = [bool(os.environ.get(key)) for key in gate_keys]
    if not any(present):
        return
    if not all(present):
        raise RuntimeError("incomplete Task83 SkyRL source-import binding environment")
    plan_sha256 = os.environ["TASK83_PLAN_SHA256"]
    if len(plan_sha256) != 64 or any(ch not in "0123456789abcdef" for ch in plan_sha256):
        raise RuntimeError("Task83 SkyRL import attestation is not bound to a valid sealed plan SHA256")
    source_root = Path(os.environ["TASK83_SKYRL_SOURCE_ROOT"]).resolve(strict=True)
    actual_path = Path(__file__).resolve(strict=True)
    expected_path = (source_root / relative_path).resolve(strict=True)
    if actual_path != expected_path:
        raise RuntimeError(f"Task83 imported {module_name} from unexpected path: {actual_path} != {expected_path}")
    actual_sha256 = hashlib.sha256(actual_path.read_bytes()).hexdigest()
    expected_sha256 = os.environ[expected_env_key]
    if actual_sha256 != expected_sha256:
        raise RuntimeError(f"Task83 imported {module_name} bytes differ from the sealed expected SHA256")
    attestation_dir = Path(os.environ["TASK83_SOURCE_ATTESTATION_DIR"])
    if not attestation_dir.exists():
        if attestation_dir.parent.parent.exists():
            raise RuntimeError("Task83 production run exists but source-import attestation directory is absent")
        return
    if not attestation_dir.is_dir():
        raise RuntimeError("Task83 source-import attestation path is not a directory")
    record = {
        "status": "TASK83_SKYRL_SOURCE_IMPORT_ATTESTED",
        "module": module_name,
        "pid": os.getpid(),
        "plan_sha256": plan_sha256,
        "actual_imported_file_path": str(actual_path),
        "expected_imported_file_path": str(expected_path),
        "actual_file_sha256": actual_sha256,
        "expected_file_sha256": expected_sha256,
        "attested_unix": time.time(),
    }
    target = attestation_dir / f"{module_name.replace('.', '_')}.{os.getpid()}.json"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write((json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode())
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(attestation_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


_task83_attest_imported_source(
    "skyrl_train.workers.worker", "skyrl_train/workers/worker.py", "TASK83_SKYRL_WORKER_SHA256"
)

import ray
import torch
import torch.nn as nn
from torch.optim.lr_scheduler import LRScheduler
from torch.optim import Optimizer
import torch.distributed
from ray import ObjectRef
from ray.util.placement_group import PlacementGroup, PlacementGroupSchedulingStrategy, placement_group

from skyrl_train.utils import masked_mean, ray_noset_visible_devices, get_ray_pg_ready_with_timeout
from skyrl_train.distributed.dispatch import MeshRank, ActorInfo, DispatchRegistry, Dispatch
from skyrl_train.distributed.strategy import DistributedStrategy
from transformers import PreTrainedModel
from loguru import logger
from skyrl_train.distributed.ulysses import set_ulysses_sequence_parallel_group, apply_monkey_patch
from skyrl_train.distributed.utils import init_custom_process_group
from skyrl_train.utils.torch_utils import chunked_entropy_from_logits
from skyrl_train.workers.worker_utils import BatchIterator, reduce_metrics
from skyrl_train.dataset.replay_buffer import Experience
from skyrl_train.training_batch import TrainingInputBatch, TrainingOutputBatch
from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
from omegaconf import DictConfig
from skyrl_train.task84_diagnostics import (
    OneOptimizerUpdateGuard,
    append_jsonl_fsync,
    b0_u1_b1_guard_enabled,
    diagnostics_root,
    local_parameter_snapshot,
    parameter_delta_summary,
    rollout_token_records,
)

_SET_AFFINITY = False


# Adapted from OpenRLHF: https://github.com/OpenRLHF/OpenRLHF/blob/main/openrlhf/trainer/ray/launcher.py#L17
class DistributedTorchRayActor:
    def __init__(
        self, world_size, rank, local_rank, master_addr, master_port, sequence_parallel_size, record_memory=False
    ):
        logging.basicConfig(
            format="%(asctime)s %(levelname)-8s %(message)s",
            level=logging.INFO,
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        self._world_size = world_size
        self._rank = rank
        self._local_rank = local_rank
        self._master_addr = master_addr if master_addr else self._get_current_node_ip()
        self._master_port = master_port if master_port else self._get_free_port()
        os.environ["MASTER_ADDR"] = self._master_addr
        os.environ["MASTER_PORT"] = str(self._master_port)
        os.environ["WORLD_SIZE"] = str(self._world_size)
        os.environ["RANK"] = str(self._rank)
        # NOTE: Ray will automatically set the CUDA_VISIBLE_DEVICES
        # environment variable for each actor, so always set device to 0
        # os.environ["LOCAL_RANK"] = str(self._local_rank)
        os.environ["LOCAL_RANK"] = str(ray.get_gpu_ids()[0]) if ray_noset_visible_devices() else "0"
        self.sequence_parallel_size: int = sequence_parallel_size

        self.record_memory = record_memory
        if record_memory:
            torch.cuda.memory._record_memory_history()

    def get_node_local_rank(self):
        return self._local_rank

    def init_worker_process_group(self):
        if not torch.distributed.is_initialized():
            torch.distributed.init_process_group(backend="nccl")

        # setup device mesh
        # TODO: Support TP / PP for DeepSpeed
        # NOTE (sumanthrh): Device mesh and mesh rank are rank specific attributes. For the current way the strategy is defined, it is only meant to interact with worker state; not hold worker state. Thus, this should live outside the strategy object.
        # This device mesh can be common across all the strategies we use
        dp_size = self._world_size // self.sequence_parallel_size
        device_mesh = torch.distributed.device_mesh.init_device_mesh(
            "cuda", mesh_shape=(dp_size, self.sequence_parallel_size), mesh_dim_names=("dp", "sp")
        )
        self.device_mesh = device_mesh
        self.mesh_rank = MeshRank(
            dp=self.device_mesh.get_local_rank(mesh_dim="dp"),
            sp=self.device_mesh.get_local_rank(mesh_dim="sp"),
            tp=0,
            pp=0,
            world_size=self._world_size,
            dp_size=self.device_mesh.size(0),
        )

    def _seq_parallel_monkey_patch(self, model: PreTrainedModel, use_parent_class: bool = False):
        # NOTE (sumanthrh): This sets a global variable that is used during the forward pass for sequence parallelism
        # This works because each worker is it's own process and thus different worker types are isolated
        # TODO (sumanthrh): We should re-visit this and see if we should adopt a context-manager pattern for sequence parallelism
        if self.sequence_parallel_size > 1:
            set_ulysses_sequence_parallel_group(self.device_mesh["sp"].get_group())
            apply_monkey_patch(
                model=model, ulysses_sp_size=self.sequence_parallel_size, use_parent_class=use_parent_class
            )

    def get_mesh_rank(self):
        return self.mesh_rank

    @staticmethod
    def _get_current_node_ip():
        address = ray._private.services.get_node_ip_address()
        # strip ipv6 address
        return address.strip("[]")

    def get_ray_node_id(self):
        return ray.get_runtime_context().get_node_id()

    @staticmethod
    def _get_free_port():
        with socket.socket() as sock:
            sock.bind(("", 0))
            return sock.getsockname()[1]

    def get_master_addr_port(self):
        return self._master_addr, self._master_port

    # TODO(tgriggs): For numa affinity, pass in the Worker._local_rank for the second arg here. Distinguish 'rank' and 'local_rank' differ here.
    def _set_numa_affinity(self, rank):
        def local_rank_to_real_gpu_id(local_rank):
            cuda_visible_devices = [
                int(x) for x in os.environ.get("CUDA_VISIBLE_DEVICES", "0,1,2,3,4,5,6,7").split(",")
            ]
            return cuda_visible_devices[local_rank]

        rank = local_rank_to_real_gpu_id(rank)

        global _SET_AFFINITY
        if _SET_AFFINITY:
            return

        from ctypes.util import find_library

        class bitmask_t(Structure):
            _fields_ = [
                ("size", c_ulong),
                ("maskp", POINTER(c_ulong)),
            ]

        LIBNUMA = CDLL(find_library("numa"))
        LIBNUMA.numa_parse_nodestring.argtypes = [c_char_p]
        LIBNUMA.numa_parse_nodestring.restype = POINTER(bitmask_t)
        LIBNUMA.numa_run_on_node_mask.argtypes = [POINTER(bitmask_t)]
        LIBNUMA.numa_run_on_node_mask.restype = c_int
        LIBNUMA.numa_set_membind.argtypes = [POINTER(bitmask_t)]
        LIBNUMA.numa_set_membind.restype = c_void_p
        LIBNUMA.numa_num_configured_nodes.argtypes = []
        LIBNUMA.numa_num_configured_nodes.restype = c_int

        def numa_bind(nid: int):
            bitmask = LIBNUMA.numa_parse_nodestring(bytes(str(nid), "ascii"))
            LIBNUMA.numa_run_on_node_mask(bitmask)
            LIBNUMA.numa_set_membind(bitmask)

        numa_nodes = LIBNUMA.numa_num_configured_nodes()
        num_gpu_pre_numa_node = 8 // numa_nodes
        numa_bind(self._local_rank // num_gpu_pre_numa_node)
        _SET_AFFINITY = True


class Worker(DistributedTorchRayActor):
    def __init__(self, cfg: DictConfig, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cfg = cfg

    def init_model(self, *args, **kwargs):
        """Initialize worker state (model, and optimizer if applicable) on worker."""
        raise NotImplementedError()

    def empty_cache(self) -> None:
        """Empty GPU memory cache on Worker's CUDA device"""
        torch.cuda.empty_cache()

    def offload_to_cpu(self, pin_memory=True, non_blocking=True):
        """Offload all worker state to CPU.

        After this function runs, only temporary reserved memory and torch's pre-loaded cuda kernels (~ GB) will remain

        Args:
            pin_memory: Whether to use pinned/ paged-locked memory on CPU
            non_blocking: Whether the operation is non-blocking
        """
        raise NotImplementedError()

    def backload_to_gpu(self, non_blocking=True):
        """Backload worker state to GPU

        Args:
            non_blocking: Whether the operation is non-blocking
        """
        raise NotImplementedError()

    def get_cuda_memory(self) -> Dict[str, Any]:
        """Get CUDA memory usage on worker's CUDA device."""
        torch.cuda.synchronize()
        free, total = torch.cuda.mem_get_info()
        return {
            "allocated": torch.cuda.memory_allocated(),
            "reserved": torch.cuda.memory_reserved(),
            "free": free,
            "total": total,
        }

    def save_memory_snapshot(self, global_step=None, local_step=None):
        """Save a snapshot of memory usage on the Worker's CUDA device.

        .. note::
            This function should be called on all the ranks in the worker group simultaneously.
        """
        rank = torch.distributed.get_rank()
        save_path = os.path.join(self.cfg.trainer.ckpt_path, "memory_snapshots")
        if self._local_rank == 0 and not os.path.exists(save_path):
            os.makedirs(save_path, exist_ok=True)
        torch.distributed.barrier()
        if global_step is None or local_step is None:
            file_name = f"policy_rank_{rank}.pickle"
        else:
            file_name = f"policy_rank_{rank}_training_step_{global_step}_{local_step}.pickle"
        record_memory_path = os.path.join(save_path, file_name)
        if os.path.exists(record_memory_path):
            # seeing issues if we don't remove the file first
            os.remove(record_memory_path)
        torch.cuda.memory._dump_snapshot(record_memory_path)

    async def init_weight_sync_state(self, inference_engine_client: InferenceEngineClient):
        """Initialize state for weight syncing with Inference Engine Client

        Initializes a custom process group with the rank 0 Worker and all the inference engine ranks
        for weight syncing.

        .. note::
            This function should be called on all the ranks in the worker group simultaneously.
        """
        assert inference_engine_client is not None

        if torch.distributed.get_rank() == 0:
            master_addr = ray._private.services.get_node_ip_address()
            with socket.socket() as sock:
                sock.bind(("", 0))
                master_port = sock.getsockname()[1]

            num_inference_engines, tensor_parallel_size = (
                self.cfg.generator.num_inference_engines,
                self.cfg.generator.inference_engine_tensor_parallel_size,
            )
            world_size = num_inference_engines * tensor_parallel_size + 1

            backend = self.cfg.generator.weight_sync_backend

            override_existing = False if self.cfg.generator.override_existing_update_group == "disable" else True
            group_name = "skyrl"
            self._model_update_group_name = group_name

            tasks = []
            tasks.append(
                inference_engine_client.init_weight_update_communicator(
                    master_addr=master_addr,
                    master_port=master_port,
                    rank_offset=1,
                    world_size=world_size,
                    group_name=group_name,
                    backend=backend,
                    override_existing=override_existing,
                )
            )

            tasks.append(
                asyncio.to_thread(
                    init_custom_process_group,
                    backend=backend,
                    init_method=f"tcp://{master_addr}:{master_port}",
                    world_size=world_size,
                    rank=0,
                    group_name=group_name,
                )
            )
            results = await asyncio.gather(*tasks)
            self._model_update_group = results[-1]

            # # Register signal handlers for termination only on rank 0
            # NOTE (sumanthrh): This doesn't work yet, and is thus commented out.
            # The better way is to just have this specified in __del__, but there is
            # no guarattee that __del__ will be called in general. Ray also doesn't
            # explictly call __del__ when the actor shuts down.
            # It's commented out so that we can fix this in the future.
            # atexit.register(self._handle_termination)

        torch.distributed.barrier()

    def forward(
        self,
        data: TrainingInputBatch,
    ) -> TrainingOutputBatch:
        """Run forward pass on the input batch in inference mode.

        This is a wrapper around `_forward_micro_batch` that runs in micro batches of `cfg.trainer.micro_forward_batch_size_per_gpu`.
        """
        # run in micro batches of cfg.trainer.micro_forward_batch_size_per_gpu
        # TODO (sumanthrh): this can be in the policy/critic impl if the micro batch size can be specific to policy, critic, etc.
        micro_batches = data.chunk(self.cfg.trainer.micro_forward_batch_size_per_gpu)

        outputs = []
        for micro_batch in micro_batches:
            outputs.append(self._forward_micro_batch(micro_batch))
        output = TrainingOutputBatch.cat(outputs)
        if output.device is not None and output.device != torch.device("cpu"):
            output = output.to("cpu")
        return output

    def _forward_micro_batch(self, micro_batch: TrainingInputBatch) -> TrainingOutputBatch:
        raise NotImplementedError()


class ValueLoss(nn.Module):
    """
    Value Loss for PPO
    """

    def __init__(self, clip_eps: float = None) -> None:
        super().__init__()
        self.clip_eps = clip_eps

    def forward(
        self,
        values: torch.Tensor,
        old_values: torch.Tensor,
        returns: torch.Tensor,
        loss_mask: Optional[torch.Tensor] = None,
    ) -> torch.Tensor:

        if self.clip_eps is not None:
            values_clipped = old_values + (values - old_values).clamp(-self.clip_eps, self.clip_eps)
            surr1 = (values_clipped - returns) ** 2
            surr2 = (values - returns) ** 2
            loss = torch.max(surr1, surr2)
            clipfrac = masked_mean((surr1 > surr2).float(), loss_mask).mean().detach().item()
        else:
            clipfrac = None
            loss = (values - returns) ** 2

        loss = masked_mean(loss, loss_mask, dim=-1).mean()
        return 0.5 * loss, clipfrac


class PolicyLoss(nn.Module):
    """
    Policy Loss for PPO
    """

    def __init__(
        self,
        clip_eps_low: float = 0.2,
        clip_eps_high: float = 0.2,
        clip_ratio_c: float = 3.0,
        loss_type: Literal["regular", "dual_clip"] = "regular",
        loss_reduction: Literal["token_mean", "sequence_mean"] = "token_mean",
    ) -> None:
        super().__init__()
        self.clip_eps_low = clip_eps_low
        self.clip_eps_high = clip_eps_high
        self.clip_ratio_c = clip_ratio_c
        self.loss_type = loss_type
        assert loss_type in ["regular", "dual_clip"], "loss_type must be either 'regular' or 'dual_clip'"
        self.loss_reduction = loss_reduction
        assert loss_reduction in [
            "token_mean",
            "sequence_mean",
        ], "loss_reduction must be either 'token_mean' or 'sequence_mean'"

    def forward(
        self,
        log_probs: torch.Tensor,
        old_log_probs: torch.Tensor,
        advantages: torch.Tensor,
        loss_mask: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, float]:

        log_ratio = log_probs - old_log_probs
        if loss_mask is not None:
            log_ratio = torch.where(loss_mask.bool(), log_ratio, torch.zeros_like(log_ratio))
        ratio = log_ratio.exp()
        surr1 = ratio * advantages
        surr2 = ratio.clamp(1 - self.clip_eps_low, 1 + self.clip_eps_high) * advantages
        loss = -torch.min(surr1, surr2)
        clip_ratio = masked_mean((-surr2 > -surr1).float(), loss_mask).mean().detach().item()
        clip_pg_losses1 = loss
        if self.loss_type == "dual_clip":
            pg_losses3 = -advantages * self.clip_ratio_c
            clip_pg_losses2 = torch.min(pg_losses3, clip_pg_losses1)
            loss = torch.where(advantages < 0, clip_pg_losses2, clip_pg_losses1)
        if self.loss_reduction == "token_mean":
            # sum over *all* valid tokens, divide by total valid-token count
            loss = masked_mean(loss, loss_mask)
        elif self.loss_reduction == "sequence_mean":
            # per-sequence token-mean (dim=-1), then batch-mean
            loss = masked_mean(loss, loss_mask, dim=-1).mean()
        else:
            raise ValueError(f"Invalid loss reduction type: {self.loss_reduction}")
        return loss, clip_ratio


# adapted from OpenReasonerZero: https://github.com/Open-Reasoner-Zero/Open-Reasoner-Zero/blob/main/orz/ppo/actors.py
class PPORayActorGroup:
    """
    A group of ray actors
    Functions start with 'async' should return list of object refs

    Args:
        cfg: config object for workers
        num_nodes (int): Number of nodes for this actor group.
        num_gpus_per_node (int): Number of gpus for this actor group.
        ray_actor_type (Type[Worker]): PPO model type that this actor group serve on.
        pg (PlacementGroup, optional): Placement group to schedule actor on.
            If none, create new placement group automatically. Defaults to None.
        num_gpus_per_actor (float, optional): Number of gpus allocated for each actor.
            If < 1.0, multiple models can share same gpu. Defaults to 1.
    """

    def __init__(
        self,
        cfg,
        num_nodes,
        num_gpus_per_node,
        ray_actor_type: Type[Worker],
        pg: Optional[PlacementGroup] = None,
        num_gpus_per_actor: float = 1.0,
        resources: Optional[Dict[str, float]] = None,
        num_resources_per_node: Optional[int] = None,
        colocate_all: bool = False,
        sequence_parallel_size: int = 1,
        record_memory: bool = False,
    ) -> None:
        self.cfg = cfg
        self._num_nodes = num_nodes
        self._num_gpus_per_node = num_gpus_per_node
        self.ray_actor_type = ray_actor_type

        # custom resources, see https://docs.ray.io/en/latest/ray-core/scheduling/resources.html
        self._resources = resources
        self._num_resources_per_node = num_resources_per_node

        self.colocate_all = colocate_all
        self.sequence_parallel_size = sequence_parallel_size
        self.record_memory = record_memory
        self._initiate_actors(pg, num_gpus_per_actor)

    def _initiate_actors(self, pg: Optional[PlacementGroup], num_gpus_per_actor: float):
        """Initialize Ray actors in the worker group.

        Args:
            pg: The placement group for the worker group
            num_gpus_per_actor: The number of gpus to allocate per actor.
        """
        world_size = self._num_nodes * self._num_gpus_per_node
        # Use placement group to lock resources for models of same type
        if self._num_gpus_per_node > 1 and pg is None:
            bundles = [{"GPU": self._num_gpus_per_node, "CPU": self._num_gpus_per_node} for _ in range(self._num_nodes)]
            if self._resources:
                resources_name = list(self._resources.keys())[0]
                for i in range(len(bundles)):
                    bundles[i][resources_name] = self._num_resources_per_node

            pg = placement_group(bundles, strategy="PACK")
            get_ray_pg_ready_with_timeout(pg, timeout=30)
        if pg:
            master_actor = self.ray_actor_type.options(
                num_cpus=num_gpus_per_actor,
                num_gpus=num_gpus_per_actor,
                resources=self._resources,
                scheduling_strategy=PlacementGroupSchedulingStrategy(
                    placement_group=pg, placement_group_bundle_index=0
                ),
            ).remote(
                cfg=self.cfg,
                world_size=world_size,
                rank=0,
                local_rank=0,
                master_addr=None,
                master_port=None,
                sequence_parallel_size=self.sequence_parallel_size,
                record_memory=self.record_memory,
            )
        else:
            master_actor = self.ray_actor_type.options(
                num_cpus=num_gpus_per_actor,
                num_gpus=num_gpus_per_actor,
                resources=self._resources,
            ).remote(
                cfg=self.cfg,
                world_size=world_size,
                rank=0,
                local_rank=0,
                master_addr=None,
                master_port=None,
                sequence_parallel_size=self.sequence_parallel_size,
                record_memory=self.record_memory,
            )
        self._actor_handlers = [master_actor]
        # Create worker actors
        if world_size > 1:
            master_addr, master_port = ray.get(master_actor.get_master_addr_port.remote())
            for rank in range(1, world_size):
                local_rank = rank % self._num_gpus_per_node

                if pg:
                    worker_actor = self.ray_actor_type.options(
                        num_cpus=num_gpus_per_actor,
                        num_gpus=num_gpus_per_actor,
                        resources=self._resources,
                        scheduling_strategy=PlacementGroupSchedulingStrategy(
                            placement_group=pg,
                            placement_group_bundle_index=rank if self.colocate_all else rank // self._num_gpus_per_node,
                        ),
                    ).remote(
                        cfg=self.cfg,
                        world_size=world_size,
                        rank=rank,
                        local_rank=local_rank,
                        master_addr=master_addr,
                        master_port=master_port,
                        sequence_parallel_size=self.sequence_parallel_size,
                        record_memory=self.record_memory,
                    )
                else:
                    worker_actor = self.ray_actor_type.options(
                        num_cpus=num_gpus_per_actor,
                        num_gpus=num_gpus_per_actor,
                        resources=self._resources,
                    ).remote(
                        cfg=self.cfg,
                        world_size=world_size,
                        rank=rank,
                        local_rank=local_rank,
                        master_addr=master_addr,
                        master_port=master_port,
                        sequence_parallel_size=self.sequence_parallel_size,
                        record_memory=self.record_memory,
                    )
                self._actor_handlers.append(worker_actor)

        # Initialize process group
        logger.info("Initializing process group for RayActorGroup")
        ray.get([actor.init_worker_process_group.remote() for actor in self._actor_handlers])
        logger.info("Initialized process group for RayActorGroup")
        self.actor_infos = [ActorInfo(actor, ray.get(actor.get_mesh_rank.remote())) for actor in self._actor_handlers]
        logger.info(f"Mesh Ranks: {[actor_info.rank for actor_info in self.actor_infos]}")

    def async_init_model(
        self,
        *args,
        **kwargs,
    ) -> List[ObjectRef]:
        """Asynchronously initialize worker state (model, and optimizer if applicable) from model path on all the workers.

        Returns:
            A list of ray object refs.
        """
        return [actor.init_model.remote(*args, **kwargs) for actor in self._actor_handlers]

    def offload_to_cpu(self, nonblocking=False):
        """Offload all worker state to CPU.

        Args:
            nonblocking: Whether this operation is synchronous or asynchronous.
            If `nonblocking=True`, then the function returns a list of object refs.
        """
        refs = [actor.offload_to_cpu.remote() for actor in self._actor_handlers]
        if nonblocking:
            return refs
        return ray.get(refs)

    def backload_to_gpu(self, nonblocking=False):
        """Backload worker state to GPU

        Args:
            nonblocking: Whether this operation is synchronous or asynchronous.
            If `nonblocking=True`, then the function returns a list of ObjectRefs.
        """
        refs = [actor.backload_to_gpu.remote() for actor in self._actor_handlers]
        if nonblocking:
            return refs
        return ray.get(refs)

    def run_method(self, dispatch_type: str, method_name: str, *args, **kwargs) -> Optional[TrainingOutputBatch]:
        """Run a method on all actors using specified dispatch type synchronously.

        The method should either return `None` or a `TrainingOutputBatch` object.

        Args:
            dispatch_type: Type of dispatch to use ("mesh" or "pass_through")
            method_name: Name of the method to call on actors
            *args: Positional arguments to pass to the method
            **kwargs: Keyword arguments to pass to the method

        Returns:
            Collect results from all the actors.
        """
        dispatch_class: Dispatch = DispatchRegistry.get(dispatch_type)
        # validate the dispatch args to be sent to `.dispatch`
        args, kwargs = dispatch_class.validate_dispatch_args(*args, **kwargs)

        # Dispatch the method call
        object_refs = dispatch_class.dispatch(self.actor_infos, method_name, *args, **kwargs)
        # Collect results from all the actors
        ret = dispatch_class.sync_collect(self.actor_infos, object_refs)
        return ret

    def async_run_ray_method(self, dispatch_type: str, method_name: str, *args, **kwargs) -> List[ObjectRef]:
        """Run a method on all actors using specified dispatch type asynchronously.

        Args:
            dispatch_type: Type of dispatch to use ("mesh" or "pass_through")
            method_name: Name of the method to call on actors
            *args: Positional arguments to pass to the method
            **kwargs: Keyword arguments to pass to the method

        Returns:
            List of object references
        """
        dispatch_class: Dispatch = DispatchRegistry.get(dispatch_type)
        # validate the dispatch args to be sent to `.dispatch`
        args, kwargs = dispatch_class.validate_dispatch_args(*args, **kwargs)

        # Dispatch the method call
        object_refs = dispatch_class.dispatch(self.actor_infos, method_name, *args, **kwargs)
        return object_refs

    async def async_run_method(
        self, dispatch_type: str, method_name: str, *args, **kwargs
    ) -> Optional[TrainingOutputBatch]:
        """Run a method on all actors using specified dispatch type in an asyncio-compatible way.

        Args:
            dispatch_type: Type of dispatch to use ("mesh" or "pass_through")
            method_name: Name of the method to call on actors
            *args: Positional arguments to pass to the method
            **kwargs: Keyword arguments to pass to the method

        Returns:
            TrainingOutputBatch: concatenated results from all actors
        """
        dispatch_class: Dispatch = DispatchRegistry.get(dispatch_type)
        # validate the dispatch args to be sent to `.dispatch`
        args, kwargs = dispatch_class.validate_dispatch_args(*args, **kwargs)

        # Dispatch the method call
        object_refs = dispatch_class.dispatch(self.actor_infos, method_name, *args, **kwargs)
        return await dispatch_class.async_collect(self.actor_infos, object_refs)


class PolicyWorkerBase(Worker):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model: nn.Module = None
        self.scheduler: LRScheduler = None
        self.optimizer: Optimizer = None
        self.strategy: DistributedStrategy = None
        self.record_memory: bool = False
        self.mesh_rank: MeshRank = None
        self.actor_loss_fn: nn.Module = None
        self._task84_optimizer_guard = (
            OneOptimizerUpdateGuard() if b0_u1_b1_guard_enabled() else None
        )

    def task84_guard_status(self) -> Dict[str, Any]:
        guard = self._task84_optimizer_guard
        return {
            "worker_id": f"{socket.gethostname()}:{os.getpid()}",
            "guard_enabled": guard is not None,
            "optimizer_attempts": guard.optimizer_attempts if guard is not None else None,
            "optimizer_applied": guard.optimizer_applied if guard is not None else None,
            "parameter_manifest_changed": (
                guard.parameter_manifest_changed if guard is not None else None
            ),
        }

    def _normalize_mini_batch_size(self):
        """
        Normalize mini batch sizes to per-gpu mini batch sizes..
        """
        if not hasattr(self, "mesh_rank") or self.mesh_rank is None:
            raise RuntimeError("mesh_rank must be initialized before calling _normalize_mini_batch_size()")

        dp_size = self.mesh_rank.dp_size
        self.policy_mini_batch_size_per_gpu = (
            self.cfg.trainer.policy_mini_batch_size * self.cfg.generator.n_samples_per_prompt // dp_size
        )

    def ppo_train(self, train_data: TrainingInputBatch) -> TrainingOutputBatch:
        global_step = train_data.metadata["global_step"]
        dataloader = BatchIterator(
            train_data, sample_batch_size=self.cfg.trainer.micro_train_batch_size_per_gpu, drop_last=False
        )

        micro_batches_per_mini_batch = (
            self.policy_mini_batch_size_per_gpu // self.cfg.trainer.micro_train_batch_size_per_gpu
        )
        # The number of steps (over micro batches) to accumulate gradients before taking an optimizer step.
        accumulation_steps = micro_batches_per_mini_batch

        status_list = []
        all_metrics = defaultdict(list)
        policy_update_steps = 0

        for epoch in range(self.cfg.trainer.update_epochs_per_batch):
            pbar = tqdm(
                dataloader,
                desc=f"Actor Train epoch [{epoch + 1}/{self.cfg.trainer.update_epochs_per_batch}]",
                disable=not self.strategy.is_rank_0(),
            )
            for local_step, experience in enumerate(pbar):
                status = self.training_step(
                    experience,
                    global_step,
                    local_step,
                    accumulation_steps,
                    ppo_pass=epoch,
                )
                policy_update_steps += 1

                # for DP
                # TODO (sumanthrh): this assumes all workers are data parallel.
                # We assume that outputs are replicated within tp or sp group, otherwise this is not correct.
                status = self.strategy.all_reduce(status)

                # weighted mean for kl
                # TODO (sumanthrh): this weighted mean is no longer correct since we use the max response length in the batch.
                # we can log this in the driver
                # if "kl" in status:
                #     status["kl"] *= status["response_length"]
                #     status["kl"] /= status["response_length"]

                short_status = {}

                if "policy_loss" in status:
                    short_status = {
                        "pg": status["policy_loss"],
                        "glen": status["response_length"],
                        "policy_lr": status["policy_lr"],
                        "ent": status["policy_entropy"],
                    }
                    if "reward" in status:
                        short_status["rm"] = status["reward"]

                if "critic_loss" in status:
                    short_status["cri"] = status["critic_loss"]
                    short_status["vals"] = status["values"]
                    short_status["cri_lr"] = status["critic_lr"]

                if "ptx_loss" in status:
                    short_status["ptx"] = status["ptx_loss"]

                status_list.append(status)
                for k, v in status.items():
                    all_metrics[k].append(v)
                pbar.set_postfix(short_status)

        torch.distributed.barrier()
        # not needed beyond status logging
        all_metrics.pop("response_length", None)

        status_mean = reduce_metrics(all_metrics)
        status_mean["policy_update_steps"] = policy_update_steps / accumulation_steps
        if self._task84_optimizer_guard is not None:
            status_mean["task84_optimizer_attempts"] = float(
                self._task84_optimizer_guard.optimizer_attempts
            )
            status_mean["task84_optimizer_applied"] = float(
                self._task84_optimizer_guard.optimizer_applied
            )

        # should return an `TrainingOutputBatch`
        output = TrainingOutputBatch()
        output.metadata = {"train_status": status_mean}
        return output

    def _task84_record_policy_tokens(
        self,
        experience,
        *,
        global_step,
        local_step,
        ppo_pass,
        current_logprobs,
    ) -> None:
        root = diagnostics_root()
        if root is None:
            return
        metadata = experience.metadata or {}
        row_records = metadata.get("task84_row_records") or []
        batch_size = int(experience.sequences.shape[0])
        if len(row_records) != batch_size:
            rank = torch.distributed.get_rank() if torch.distributed.is_initialized() else 0
            dp_rank = self.mesh_rank.dp if self.mesh_rank is not None else 0
            append_jsonl_fsync(
                root / f"token_alignment.rank{rank}.dp{dp_rank}.jsonl",
                {
                    "schema": "task84-policy-token-alignment-v1",
                    "event": "policy_microbatch_identity_failure",
                    "global_step": int(global_step),
                    "ppo_pass": int(ppo_pass),
                    "local_step": int(local_step),
                    "summary": {
                        "pass": False,
                        "reason": "row_metadata_count_mismatch",
                        "row_metadata_count": len(row_records),
                        "policy_microbatch_rows": batch_size,
                    },
                },
            )
            raise RuntimeError(
                "Task84 row metadata count mismatch; durable failure evidence was written "
                f"before refusing backward/optimizer: {len(row_records)} != {batch_size}"
            )
        response_width = int(experience.num_actions)
        response_ids = experience.sequences[:, -response_width:].detach().cpu().tolist()
        response_masks = experience.action_mask.detach().cpu().tolist()
        loss_masks = experience.loss_mask.detach().cpu().tolist()
        old_rows = experience.action_log_probs.detach().cpu().tolist()
        reference = experience.base_action_log_probs
        reference_rows = reference.detach().cpu().tolist() if reference is not None else None
        current_rows = current_logprobs.detach().cpu().tolist()
        rank = torch.distributed.get_rank() if torch.distributed.is_initialized() else 0
        dp_rank = self.mesh_rank.dp if self.mesh_rank is not None else 0
        for row, record in enumerate(row_records):
            token_regions = list(record.get("token_regions") or [])
            if len(token_regions) <= response_width:
                token_regions.extend(
                    {"region": "padding", "message_index": None, "turn_index": None}
                    for _ in range(response_width - len(token_regions))
                )
            turns = record.get("sampling_turns") or []
            behavior_by_turn = [turn.get("sampled_token_logprobs_if_returned") for turn in turns]
            summary, tokens = rollout_token_records(
                rollout_uid=str(record.get("rollout_uid")),
                task_id=str(record.get("task_id")),
                update=int(global_step),
                training_response_ids=response_ids[row],
                training_prompt_ids=record.get("training_prompt_token_ids"),
                response_mask=response_masks[row],
                loss_mask=loss_masks[row],
                token_regions=token_regions,
                turns=turns,
                old_logprobs=old_rows[row],
                current_logprobs=current_rows[row],
                reference_logprobs=reference_rows[row] if reference_rows is not None else None,
                advantages=experience.advantages[row].detach().cpu().tolist(),
                behavior_logprobs_by_turn=behavior_by_turn,
                expected_training_response_ids=record.get("training_response_token_ids"),
                clip_eps_low=float(self.actor_loss_fn.clip_eps_low),
                clip_eps_high=float(self.actor_loss_fn.clip_eps_high),
                loss_type=str(self.actor_loss_fn.loss_type),
                clip_ratio_c=float(self.actor_loss_fn.clip_ratio_c),
                policy_version=record.get("policy_version"),
                ppo_pass=int(ppo_pass),
                require_reference_logprobs=bool(self.cfg.trainer.algorithm.use_kl_loss),
                turn_span_mapping_valid=record.get("turn_span_mapping_valid"),
                template_mirror_exact=record.get("template_mirror_exact"),
                rendered_token_ids_equal_training_response=record.get(
                    "rendered_token_ids_equal_training_response"
                ),
                template_mapping_error=record.get("template_mapping_error"),
                independent_region_mapping_status=record.get("independent_region_mapping_status"),
            )
            append_jsonl_fsync(
                root / f"token_alignment.rank{rank}.dp{dp_rank}.jsonl",
                {
                    "schema": "task84-policy-token-alignment-v1",
                    "event": "policy_microbatch_token_alignment",
                    "rollout_uid": record.get("rollout_uid"),
                    "task_id": record.get("task_id"),
                    "global_step": int(global_step),
                    "ppo_pass": int(ppo_pass),
                    "local_step": int(local_step),
                    "policy_version": record.get("policy_version"),
                    "summary": summary,
                    "tokens": tokens,
                },
            )
            if summary.get("pass") is not True:
                raise RuntimeError(
                    "Task84 token identity or probability validation failed; durable evidence was written "
                    f"before refusing backward/optimizer: rollout_uid={record.get('rollout_uid')}"
                )

    def training_step(
        self, experience: Experience, global_step, local_step, accumulation_steps, ppo_pass: int = 0
    ) -> Dict[str, float]:
        """
        Perform one micro-batch of training, accumulate gradients, and step the optimizer only after `accumulation_steps` micro-batches.
        """
        if self._task84_optimizer_guard is not None:
            # Fail before model.train(), device transfer, or the policy forward.
            self._task84_optimizer_guard.before_policy_forward()
        self.model.train()
        experience.to_device(torch.cuda.current_device())

        sequences = experience.sequences
        old_action_log_probs = experience.action_log_probs
        base_action_log_probs = (
            experience.base_action_log_probs if experience.base_action_log_probs is not None else None
        )
        advantages = experience.advantages
        num_actions = experience.num_actions
        attention_mask = experience.attention_mask
        loss_mask = experience.loss_mask
        terminal_rlsd_cfg = self.cfg.trainer.get("terminal_rlsd", {})
        terminal_rlsd_enabled = bool(terminal_rlsd_cfg.get("enabled", False))
        advantages_for_pg = advantages
        terminal_rlsd_metrics = {}
        teacher_forward_time = 0.0

        # TODO (sumanthrh): don't think this does anything for deepspeed or fsdp rn because autocast happens internally
        with torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
            # actor loss
            action_log_probs, output = self.model(
                sequences,
                num_actions,
                attention_mask=attention_mask,
                temperature=self.cfg.generator.sampling_params.temperature,
                return_output=True,
                compute_entropy=True,
            )
            self._task84_record_policy_tokens(
                experience,
                global_step=global_step,
                local_step=local_step,
                ppo_pass=ppo_pass,
                current_logprobs=action_log_probs,
            )
            if terminal_rlsd_enabled:
                if experience.teacher_sequences is None or experience.teacher_attention_mask is None:
                    raise ValueError("Terminal-RLSD enabled but teacher input tensors are missing")
                if loss_mask is None:
                    raise ValueError("Terminal-RLSD requires SkyRL loss_mask")
                teacher_start = time.perf_counter()
                with torch.no_grad():
                    teacher_log_probs = self.model(
                        experience.teacher_sequences,
                        num_actions,
                        attention_mask=experience.teacher_attention_mask,
                        temperature=self.cfg.generator.sampling_params.temperature,
                        return_output=False,
                    )
                teacher_forward_time = time.perf_counter() - teacher_start
                from terminal_rlsd.advantages import build_terminal_rlsd_advantages

                advantages_for_pg, terminal_rlsd_metrics = build_terminal_rlsd_advantages(
                    teacher_log_probs=teacher_log_probs,
                    student_log_probs=action_log_probs,
                    advantages=advantages,
                    loss_mask=loss_mask,
                    lam=float(terminal_rlsd_cfg.get("lambda", 0.5)),
                    clip_range=float(terminal_rlsd_cfg.get("reweight_clip_range", 0.2)),
                )
                evidence_dir = terminal_rlsd_cfg.get("evidence_dir")
                if evidence_dir and torch.distributed.is_initialized():
                    rank = torch.distributed.get_rank()
                    action_indices = loss_mask.to(dtype=torch.bool).nonzero(as_tuple=False)
                    nonzero_indices = action_indices[
                        advantages.detach()[action_indices[:, 0], action_indices[:, 1]].abs() > 1e-9
                    ]
                    if len(nonzero_indices):
                        action_indices = torch.cat((nonzero_indices[:64], action_indices), dim=0)
                    action_indices = action_indices[:64]
                    delta = teacher_log_probs.detach() - action_log_probs.detach()
                    lam = float(terminal_rlsd_cfg.get("lambda", 0.5))
                    clip_range = float(terminal_rlsd_cfg.get("reweight_clip_range", 0.2))
                    weights = torch.exp(torch.sign(advantages.detach()) * delta)
                    clipped_weights = torch.clamp(weights, 1.0 - clip_range, 1.0 + clip_range)
                    evidence = {
                        "rows": action_indices[:, 0].detach().cpu().tolist(),
                        "cols": action_indices[:, 1].detach().cpu().tolist(),
                        "raw_A": advantages.detach()[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                        "student_logp": action_log_probs.detach()[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                        "teacher_logp": teacher_log_probs.detach()[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                        "delta": delta[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                        "weight": weights[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                        "clipped_weight": clipped_weights[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                        "A_hat": advantages_for_pg.detach()[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                        "loss_mask": loss_mask.detach()[action_indices[:, 0], action_indices[:, 1]].cpu().tolist(),
                    }
                    evidence_path = Path(evidence_dir) / f"terminal_rlsd_evidence_step_{global_step}_rank_{rank}_local_{local_step}.json"
                    evidence_path.parent.mkdir(parents=True, exist_ok=True)
                    with evidence_path.open("w", encoding="utf-8") as handle:
                        json.dump(evidence, handle, indent=2)
            # loss function
            # TODO: recompute advantages
            actor_loss, clip_ratio = self.actor_loss_fn(
                action_log_probs,
                old_action_log_probs,
                advantages_for_pg,
                loss_mask=loss_mask,
            )
        # entropy
        with torch.no_grad():
            if self.cfg.trainer.use_sample_packing:
                # batch_size, seqlen
                entropy_BS = output["entropy"]
                entropy_BS = entropy_BS[:, -num_actions - 1 : -1]
            else:
                action_logits = output["logits"][:, -num_actions - 1 : -1, :]
                entropy_BS = chunked_entropy_from_logits(action_logits, requires_grad=False)

            entropy = entropy_BS.sum().item() / entropy_BS.numel()

        # kl loss
        if self.cfg.trainer.algorithm.use_kl_loss:
            kl_loss = action_log_probs - base_action_log_probs
            kl_loss = torch.where(loss_mask.bool(), kl_loss, torch.zeros_like(kl_loss))
            if self.cfg.trainer.algorithm.use_kl_estimator_k3:
                kl_loss = -kl_loss
                r = kl_loss.exp()
                kl_loss = r - 1.0 - kl_loss
            kl_loss = masked_mean(kl_loss, loss_mask, dim=-1).mean()
        else:
            kl_loss = torch.tensor(0.0)

        loss = actor_loss + kl_loss * self.cfg.trainer.algorithm.kl_loss_coef
        loss = loss / accumulation_steps
        self.strategy.backward(loss, self.model, self.optimizer)

        grad_norm = None
        if (local_step + 1) % accumulation_steps == 0:
            task84_before = None
            task84_rank = torch.distributed.get_rank() if torch.distributed.is_initialized() else 0
            if diagnostics_root() is not None:
                task84_before = local_parameter_snapshot(self.model.named_parameters(), torch.uint8)
            if self._task84_optimizer_guard is not None:
                self._task84_optimizer_guard.before_optimizer_step()
            grad_norm = self.strategy.optimizer_step(self.optimizer, self.model, self.scheduler, name="actor")
            if grad_norm is not None:
                grad_norm = grad_norm.detach().cpu().item()
            if task84_before is not None:
                task84_after = local_parameter_snapshot(self.model.named_parameters(), torch.uint8)
                task84_delta = parameter_delta_summary(task84_before, task84_after)
                gradient_finite = grad_norm is None or math.isfinite(grad_norm)
                task84_applied = bool(gradient_finite)
                append_jsonl_fsync(
                    diagnostics_root() / f"optimizer_updates.rank{task84_rank}.jsonl",
                    {
                        "schema": "task84-optimizer-update-v1",
                        "event": "optimizer_step_parameter_delta",
                        "global_step": int(global_step),
                        "ppo_pass": int(ppo_pass),
                        "local_step": int(local_step),
                        "rank": int(task84_rank),
                        "mesh_rank": (
                            {
                                "dp": self.mesh_rank.dp,
                                "sp": self.mesh_rank.sp,
                                "tp": self.mesh_rank.tp,
                                "pp": self.mesh_rank.pp,
                                "dp_size": self.mesh_rank.dp_size,
                            }
                            if self.mesh_rank is not None
                            else None
                        ),
                        "optimizer_step_called": True,
                        "raw_grad_norm_pre_clip": grad_norm,
                        "max_grad_norm": float(self.strategy.max_norm),
                        "gradient_finite": bool(gradient_finite),
                        "optimizer_step_applied": task84_applied,
                        "parameter_manifest_changed": task84_delta.get("parameter_manifest_changed"),
                        "before": task84_before,
                        "after": task84_after,
                        "delta": task84_delta,
                    },
                )
                if self._task84_optimizer_guard is not None:
                    self._task84_optimizer_guard.record_optimizer_result(
                        task84_applied,
                        parameter_manifest_changed=task84_delta.get("parameter_manifest_changed"),
                    )

        if self.record_memory:
            self.save_memory_snapshot(global_step, local_step)

        # status
        status = {
            "policy_loss": actor_loss.item(),
            "policy_lr": self.scheduler.get_last_lr()[0],
            "ppo_clip_ratio": clip_ratio,
            "policy_entropy": entropy,
        }
        if terminal_rlsd_enabled:
            for key, value in terminal_rlsd_metrics.items():
                status[f"terminal_rlsd/{key}"] = value
            status["terminal_rlsd/missing_oracle_ratio"] = float(
                (experience.metadata or {}).get("terminal_rlsd_missing_oracle_ratio", 0.0)
            )
            status["terminal_rlsd/teacher_forward_time"] = teacher_forward_time
        if self.cfg.trainer.algorithm.use_kl_loss:
            status["policy_kl"] = kl_loss.item()

        if grad_norm is not None:
            status["raw_grad_norm"] = grad_norm

        for k, v in experience.info.items():
            if k == "kl":
                # just use the same value as loss if available
                status[k] = kl_loss.item() if isinstance(kl_loss, torch.Tensor) else status["policy_kl"]
            else:
                status[k] = v.mean().item() if isinstance(v, torch.Tensor) else v

        status["response_length"] = num_actions
        return status

    def save_ckpt(self, global_step: int, ckpt_dir: Path):
        self.strategy.save_ckpt(
            model=self.model,
            optimizer=self.optimizer,
            scheduler=self.scheduler,
            ckpt_dir=ckpt_dir,
            global_step=global_step,
            node_local_rank=self.get_node_local_rank(),
        )

    def load_ckpt(self, ckpt_dir: Path, load_optimizer_states: bool = True, load_lr_scheduler_states: bool = True):
        _, states = self.strategy.load_ckpt(
            model=self.model,
            optimizer=self.optimizer if load_optimizer_states else None,
            scheduler=self.scheduler if load_lr_scheduler_states else None,
            ckpt_dir=ckpt_dir,
            load_optimizer_states=load_optimizer_states,
            load_lr_scheduler_states=load_lr_scheduler_states,
        )
        return states

    def save_hf_model(self, export_dir: str, tokenizer):
        # Save model to HuggingFace format
        self.strategy.save_hf_model(
            self.model,
            export_dir,
            tokenizer=tokenizer,
        )

    def _forward_micro_batch(self, micro_batch: TrainingInputBatch) -> TrainingOutputBatch:
        device = torch.cuda.current_device()
        micro_batch.to(device)
        self.model.eval()
        sequences = micro_batch["sequences"]
        response_length = micro_batch.metadata["response_length"]
        attention_mask = micro_batch["attention_mask"]
        with torch.no_grad(), torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
            policy_logprob = self.model(
                sequences,
                response_length,
                attention_mask,
                return_output=False,
                temperature=self.cfg.generator.sampling_params.temperature,
            )
        policy_logprob = policy_logprob.to("cpu")
        output = TrainingOutputBatch(
            {"output": policy_logprob},
        )
        output.metadata = micro_batch.metadata
        return output

    def process_sequences(self, sequences, input_len, eos_token_id, pad_token_id):
        return self.model.process_sequences(sequences, input_len, eos_token_id, pad_token_id)


class CriticWorkerBase(Worker):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model: nn.Module = None
        self.scheduler: LRScheduler = None
        self.optimizer: Optimizer = None
        self.strategy: DistributedStrategy = None
        self.record_memory: bool = False
        self.mesh_rank: MeshRank = None
        self.critic_loss_fn: nn.Module = None

    def _normalize_mini_batch_size(self):
        """
        Normalize batch sizes based on device mesh and generation parameters.
        """
        if not hasattr(self, "mesh_rank") or self.mesh_rank is None:
            raise RuntimeError("mesh_rank must be initialized before calling _normalize_mini_batch_size()")

        dp_size = self.mesh_rank.dp_size
        self.critic_mini_batch_size_per_gpu = (
            self.cfg.trainer.critic_mini_batch_size * self.cfg.generator.n_samples_per_prompt // dp_size
        )

    def _forward_micro_batch(
        self,
        micro_batch: TrainingInputBatch,
    ) -> TrainingOutputBatch:
        """Generates critic values."""
        device = torch.cuda.current_device()
        micro_batch.to(device)
        sequences = micro_batch["sequences"]
        response_length = micro_batch.metadata["response_length"]
        attention_mask = micro_batch["attention_mask"]
        self.model.eval()
        with torch.no_grad(), torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
            value = self.model(
                sequences,
                response_length,
                attention_mask,
            )
        self.model.train()  # reset model state
        value = value.to("cpu")
        output = TrainingOutputBatch(
            {"output": value},
        )
        output.metadata = micro_batch.metadata
        return output

    def save_hf_model(self, export_dir: str, tokenizer):
        # Save model to HuggingFace format
        self.strategy.save_hf_model(
            self.model,
            export_dir,
            tokenizer=tokenizer,
        )

    def ppo_train(self, train_data: TrainingInputBatch) -> TrainingOutputBatch:
        global_step = train_data.metadata["global_step"]
        dataloader = BatchIterator(
            train_data, sample_batch_size=self.cfg.trainer.micro_train_batch_size_per_gpu, drop_last=False
        )

        torch.cuda.empty_cache()
        self.model.train()

        micro_batches_per_mini_batch = (
            self.critic_mini_batch_size_per_gpu // self.cfg.trainer.micro_train_batch_size_per_gpu
        )
        # The number of steps (over micro batches) to accumulate gradients before taking an optimizer step.
        accumulation_steps = micro_batches_per_mini_batch

        all_metrics = defaultdict(list)
        critic_update_steps = 0
        for epoch in range(self.cfg.trainer.update_epochs_per_batch):
            pbar = tqdm(
                dataloader,
                desc=f"Critic Train epoch [{epoch + 1}/{self.cfg.trainer.update_epochs_per_batch}]",
                disable=not self.strategy.is_rank_0(),
            )
            for local_step, experience in enumerate(pbar):
                status = self.training_step(experience, global_step, local_step, accumulation_steps)
                critic_update_steps += 1

                # for DP
                # TODO (sumanthrh): this assumes all workers are data parallel.
                # We should get more accurate metrics with seq parallel or TP.
                # There are metrics like entropy where we get average over local data size
                status = self.strategy.all_reduce(status)

                for k, v in status.items():
                    all_metrics[k].append(v)
                pbar.set_postfix(status)

        torch.distributed.barrier()

        status_mean = reduce_metrics(all_metrics)
        status_mean["critic_update_steps"] = critic_update_steps / accumulation_steps

        output = TrainingOutputBatch()
        output.metadata = {"train_status": status_mean}
        return output

    def training_step(self, experience: Experience, global_step, local_step, accumulation_steps) -> Dict[str, float]:
        """
        Perform one micro-batch of training, accumulate gradients, and step the optimizer only after `accumulation_steps` micro-batches.
        """
        experience.to_device(torch.cuda.current_device())

        sequences = experience.sequences
        old_values = experience.values
        returns = experience.returns
        num_actions = experience.num_actions
        attention_mask = experience.attention_mask
        loss_mask = experience.loss_mask

        with torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
            # critic loss
            values, output = self.model(
                sequences,
                num_actions=num_actions,
                attention_mask=attention_mask,
                return_output=True,
            )
            # loss function
            loss, clipfrac = self.critic_loss_fn(
                values,
                old_values,
                returns,
                loss_mask=loss_mask,
            )
        loss = loss / accumulation_steps
        self.strategy.backward(loss, self.model, self.optimizer)
        grad_norm = None
        if (local_step + 1) % accumulation_steps == 0:
            grad_norm = self.strategy.optimizer_step(self.optimizer, self.model, self.scheduler, name="critic")
            if grad_norm is not None:
                grad_norm = grad_norm.detach().cpu().item()

        # status
        status = {
            "critic_loss": loss.item(),
            "values_mean": masked_mean(values, loss_mask).item(),
            "critic_lr": self.scheduler.get_last_lr()[0],
            "values_clipfrac": clipfrac,
        }
        if grad_norm is not None:
            status["raw_grad_norm"] = grad_norm
        return status

    def save_ckpt(self, global_step: int, ckpt_dir: str):
        self.strategy.save_ckpt(
            model=self.model,
            optimizer=self.optimizer,
            scheduler=self.scheduler,
            ckpt_dir=ckpt_dir,
            global_step=global_step,
            node_local_rank=self.get_node_local_rank(),
        )

    def load_ckpt(self, ckpt_dir=None, load_optimizer_states=True, load_lr_scheduler_states=True):
        _, states = self.strategy.load_ckpt(
            model=self.model,
            optimizer=self.optimizer if load_optimizer_states else None,
            scheduler=self.scheduler if load_lr_scheduler_states else None,
            ckpt_dir=ckpt_dir,
            load_optimizer_states=load_optimizer_states,
            load_lr_scheduler_states=load_lr_scheduler_states,
        )
        return states


class RewardWorkerBase(Worker):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model: nn.Module = None

    def _forward_micro_batch(
        self,
        micro_batch: TrainingInputBatch,
    ) -> TrainingOutputBatch:
        device = torch.cuda.current_device()
        micro_batch.to(device)
        sequences = micro_batch["sequences"]
        attention_mask = micro_batch["attention_mask"]
        self.model.eval()
        with torch.no_grad(), torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
            reward = self.model(sequences, attention_mask)
        reward = reward.to("cpu")
        output = TrainingOutputBatch(
            {"output": reward},
        )
        output.metadata = micro_batch.metadata
        return output


class RefWorkerBase(Worker):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model: nn.Module = None

    def _forward_micro_batch(self, micro_batch: TrainingInputBatch) -> TrainingOutputBatch:
        device = torch.cuda.current_device()
        micro_batch.to(device)
        sequences = micro_batch["sequences"]
        response_length = micro_batch.metadata["response_length"]
        attention_mask = micro_batch["attention_mask"]
        with torch.no_grad(), torch.autocast(dtype=torch.bfloat16, device_type="cuda"):
            log_probs = self.model(
                sequences,
                response_length,
                attention_mask,
                return_output=False,
                temperature=self.cfg.generator.sampling_params.temperature,
            )
        log_probs = log_probs.to("cpu")
        output = TrainingOutputBatch(
            {"output": log_probs},
        )
        output.metadata = micro_batch.metadata
        return output
