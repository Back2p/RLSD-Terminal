from typing import List
from skyrl_train.workers.worker import PPORayActorGroup
from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
from ray import ObjectRef
import asyncio
from skyrl_train.utils import Timer
import ray
from skyrl_train.task84_diagnostics import append_jsonl_fsync, diagnostics_root, flatten_records


class InferenceWeightsManager:
    """Manages weight syncing and offloading/backloading between the policy model and the InferenceEngines.

    This class is used to synchronize the weights of the policy model to the InferenceEngines.
    It also wakes up the inference engine if `colocate_all` is enabled.

    If `no_sync` is enabled, the weights will not be synchronized, but offloading/backloading will still happen.
    """

    def __init__(
        self,
        policy_model: PPORayActorGroup,
        inference_engine_client: InferenceEngineClient,
        colocate_all: bool,
        no_sync: bool = False,
    ):
        self.policy_model = policy_model
        self.inference_engine_client = inference_engine_client
        self.colocate_all = colocate_all
        self.no_sync = no_sync
        self._task84_next_policy_version = 0
        self.last_synced_policy_version = None

    def sync_policy_weights_to_inference_engines(self, task84_policy_version=None) -> List[ObjectRef]:
        if task84_policy_version is not None:
            return self.policy_model.async_run_ray_method(
                "pass_through",
                "broadcast_to_inference_engines",
                self.inference_engine_client,
                task84_policy_version=task84_policy_version,
            )
        return self.policy_model.async_run_ray_method(
            "pass_through", "broadcast_to_inference_engines", self.inference_engine_client
        )

    async def async_sync_policy_weights_to_inference_engines(self, task84_policy_version=None):
        if task84_policy_version is not None:
            # PassThroughDispatch.async_collect assumes TrainingOutputBatch values;
            # this diagnostic RPC returns a rank-0 dict plus None from other ranks.
            # Gather the same actor refs directly so the ACK contract is preserved.
            refs = self.policy_model.async_run_ray_method(
                "pass_through",
                "broadcast_to_inference_engines",
                self.inference_engine_client,
                task84_policy_version=task84_policy_version,
            )
            return await asyncio.to_thread(ray.get, refs)
        return await self.policy_model.async_run_method(
            "pass_through", "broadcast_to_inference_engines", self.inference_engine_client
        )

    def _task84_complete_sync(self, version, results):
        summaries = flatten_records(results)
        if len(summaries) != 1:
            raise RuntimeError(f"Task84 expected one rank-0 sync summary, got {len(summaries)}")
        summary = summaries[0]
        if int(summary.get("task84_policy_version", -1)) != int(version):
            raise RuntimeError("Task84 sync summary version mismatch")
        if not summary.get("source_manifest_sha256") or not summary.get("loaded_payload_manifests_sha256"):
            raise RuntimeError("Task84 sync summary lacks source/loaded tensor manifests")
        if any(
            digest != summary["source_manifest_sha256"]
            for digest in summary["loaded_payload_manifests_sha256"].values()
        ):
            raise RuntimeError("Task84 source/vLLM received tensor manifests differ")
        self.last_synced_policy_version = int(version)
        self._task84_next_policy_version = int(version) + 1
        append_jsonl_fsync(
            diagnostics_root() / "weights_sync.jsonl",
            {
                "schema": "task84-policy-vllm-sync-v1",
                "event": "manager_sync_rpc_completed",
                "policy_version": int(version),
                "ray_sync_ack": True,
                "source_manifest_sha256": summary["source_manifest_sha256"],
                "loaded_payload_manifests_sha256": summary["loaded_payload_manifests_sha256"],
                "tensor_count": summary["tensor_count"],
                "ack_is_not_readback_proof": True,
            },
        )

    def __enter__(self):
        """Synchronous inference weights manager __enter__ method

        Syncs weights to InferenceEngines and wakes up the inference engine if `colocate_all` is enabled.

        If `colocate_all` is enabled, the policy model needs to be backloaded to GPU before
        calling this function. It will be offloaded to CPU after this method returns.

        We wake up the inference engine in two phases to minimize the peak GPU memory usage if
        `colocate_all` is enabled.
        """
        if self.colocate_all:
            asyncio.run(self.inference_engine_client.wake_up(tags=["weights"]))

        if not self.no_sync:
            with Timer("sync_weights_to_inference_engines"):
                if diagnostics_root() is None:
                    ray.get(self.sync_policy_weights_to_inference_engines())
                else:
                    version = self._task84_next_policy_version
                    results = ray.get(self.sync_policy_weights_to_inference_engines(version))
                    self._task84_complete_sync(version, results)

        if self.colocate_all:
            with Timer("offload_policy_model_to_cpu"):
                self.policy_model.offload_to_cpu()
            asyncio.run(self.inference_engine_client.wake_up(tags=["kv_cache"]))
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Offloads the inference engine if `colocate_all` is enabled."""
        if self.colocate_all:
            asyncio.run(self.inference_engine_client.sleep())

    async def __aenter__(self):
        """Asyncio-compatible __enter__ method

        Syncs weights to InferenceEngines and wakes up the inference engine if `colocate_all` is enabled.

        If `colocate_all` is enabled, the policy model needs to be backloaded to GPU before
        calling this function. It will be offloaded to CPU after this method returns.

        We wake up the inference engine in two phases to minimize the peak GPU memory usage if
        `colocate_all` is enabled.
        """
        if self.colocate_all:
            await self.inference_engine_client.wake_up(tags=["weights"])

        if not self.no_sync:
            with Timer("sync_weights_to_inference_engines"):
                if diagnostics_root() is None:
                    await self.async_sync_policy_weights_to_inference_engines()
                else:
                    version = self._task84_next_policy_version
                    results = await self.async_sync_policy_weights_to_inference_engines(version)
                    self._task84_complete_sync(version, results)

        if self.colocate_all:
            with Timer("offload_policy_model_to_cpu"):
                self.policy_model.offload_to_cpu()
            await self.inference_engine_client.wake_up(tags=["kv_cache"])

    async def __aexit__(self, exc_type, exc_value, traceback):
        """Offloads the inference engine if `colocate_all` is enabled."""
        if self.colocate_all:
            await self.inference_engine_client.sleep()
