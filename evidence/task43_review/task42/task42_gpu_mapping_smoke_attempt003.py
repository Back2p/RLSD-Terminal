"""Task42 bounded, no-model CUDA mapping probe for the frozen Task36 path.

This first probe exercises the actual Task36 SkyRL Ray actor-group placement,
NCCL/device-mesh setup, and FSDPStrategy.setup_distributed sequence. It never
calls init_model, loads Qwen weights, runs forward/generation, or steps an
optimizer. A later vLLM executor probe is intentionally separate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

TASK42_ROOT = Path("/mnt/data/ywj/formal_v23_task42_grpo_contract_20261009T132920Z")
TASK36_ROOT = Path("/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z")
TASK41_ROOT = Path("/mnt/data/ywj/formal_v23_task41_grpo_contract_20261009T125721Z")
RUNTIME08_PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
MAX_TENSOR_BYTES = 16 * 1024 * 1024


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _append_fsync(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        data = (json.dumps(record, sort_keys=True, allow_nan=False) + "\n").encode()
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)


def _compute_pids() -> set[int]:
    text = subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
        text=True,
        timeout=8,
    )
    return {int(line.strip()) for line in text.splitlines() if line.strip().isdigit()}


def _host_gpus() -> list[dict]:
    text = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        text=True,
        timeout=8,
    )
    out = []
    for line in text.splitlines():
        idx, uuid, mem, util = [x.strip() for x in line.split(",")]
        out.append({"index": int(idx), "uuid": uuid, "memory_mib": int(mem), "util_pct": int(util)})
    return out


def _assert_live_preflight() -> list[dict]:
    if os.uname().nodename != "lh4090-node031":
        raise RuntimeError("WRONG_HOST")
    if not TASK42_ROOT.is_dir():
        raise RuntimeError("TASK42_ROOT_MISSING")
    for name in ("DIAGNOSTIC_CLAIM.json", "TRAIN_CLAIM.json"):
        if (TASK42_ROOT / name).exists():
            raise RuntimeError("EXISTING_TASK42_CLAIM:" + name)
    gpus = _host_gpus()
    if len(gpus) != 8 or any(g["memory_mib"] != 0 for g in gpus):
        raise RuntimeError("GPU_PREFLIGHT_NOT_IDLE")
    if _compute_pids():
        raise RuntimeError("EXTERNAL_COMPUTE_PID_PRESENT")
    ray_services = subprocess.check_output(
        ["ps", "-C", "raylet,gcs_server", "-o", "pid="],
        text=True,
        timeout=8,
    ).strip()
    if ray_services:
        raise RuntimeError("EXISTING_RAY_SERVICE_PRESENT:" + ray_services)
    free = int(subprocess.check_output(["df", "-B1", "--output=avail", "/mnt/data"], text=True).splitlines()[-1])
    if free < 1_002_000_000_000:
        raise RuntimeError("NO_MODEL_SMOKE_DISK_GUARD_FAIL")
    return gpus


def install_worker_hook() -> None:
    """Task41 hook with a before/after CUDA-init attestation, no model work."""
    import sys

    already_imported = "torch" in sys.modules
    if already_imported:
        import torch
        cuda_before = bool(torch.cuda.is_initialized())
    else:
        cuda_before = False
    import task40_hooks
    task40_hooks.install()
    import torch
    cuda_after = bool(torch.cuda.is_initialized())
    _append_fsync(
        TASK42_ROOT / "stageB" / "worker_hook_events.jsonl",
        {
            "utc": _utc(),
            "pid": os.getpid(),
            "torch_preimported_before_hook": already_imported,
            "cuda_initialized_before_hook": cuda_before,
            "cuda_initialized_after_task40_hook": cuda_after,
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "task40_hook_sha256": hashlib.sha256(Path(task40_hooks.__file__).read_bytes()).hexdigest(),
        },
    )


def _gpu_attestation(role: str, rank: int, local_rank: int, sequence_parallel_size: int) -> dict:
    import ray
    import torch

    pre = {
        "utc": _utc(),
        "role": role,
        "rank": rank,
        "local_rank_arg": local_rank,
        "pid": os.getpid(),
        "ray_gpu_ids": [float(x) for x in ray.get_gpu_ids()],
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "local_rank_env": os.environ.get("LOCAL_RANK"),
        "cuda_initialized": bool(torch.cuda.is_initialized()),
        "current_device_before_setup": int(torch.cuda.current_device()) if torch.cuda.is_initialized() else None,
    }
    props = torch.cuda.get_device_properties(torch.cuda.current_device())
    uuid = getattr(props, "uuid", None)
    if isinstance(uuid, bytes):
        uuid = uuid.decode("ascii", errors="replace")
    # The allocation is deliberately bounded and immediately released.
    n = MAX_TENSOR_BYTES // 4
    tensor = torch.empty((n,), dtype=torch.float32, device=torch.cuda.current_device())
    torch.cuda.synchronize()
    pre.update(
        {
            "physical_uuid_from_torch": str(uuid) if uuid is not None else None,
            "device_name": props.name,
            "current_device_after_setup": int(torch.cuda.current_device()),
            "cuda_initialized_after_setup": bool(torch.cuda.is_initialized()),
            "test_tensor_bytes": int(tensor.numel() * tensor.element_size()),
            "sequence_parallel_size": sequence_parallel_size,
        }
    )
    del tensor
    torch.cuda.empty_cache()
    torch.cuda.synchronize()
    return pre


def _install_attestation_methods(policy_cls, ref_cls) -> None:
    from skyrl_train.distributed.fsdp_strategy import FSDPStrategy

    def policy_probe(self):
        initial = _gpu_attestation("policy_pre_strategy", self._rank, self._local_rank, self.sequence_parallel_size)
        strategy = FSDPStrategy(
            fsdp_config=self.cfg.trainer.policy.fsdp_config,
            optimizer_config=self.cfg.trainer.policy.optimizer_config,
            fsdp_strategy=self.cfg.trainer.strategy,
            seed=self.cfg.trainer.seed,
            micro_train_batch_size_per_gpu=self.cfg.trainer.micro_train_batch_size_per_gpu,
            train_batch_size=self.cfg.trainer.train_batch_size,
        )
        strategy.setup_distributed()
        after = _gpu_attestation("policy_post_strategy", self._rank, self._local_rank, self.sequence_parallel_size)
        return {"process_group_init": self.task42_process_group_init, "initial": initial, "after": after, "mesh_rank_dim0": strategy.device_mesh.get_local_rank(mesh_dim=0), "mesh_shape": list(strategy.device_mesh.mesh.shape)}

    def ref_probe(self):
        initial = _gpu_attestation("ref_pre_strategy", self._rank, self._local_rank, self.sequence_parallel_size)
        strategy = FSDPStrategy(
            fsdp_config=self.cfg.trainer.ref.fsdp_config,
            fsdp_strategy=self.cfg.trainer.strategy,
            seed=self.cfg.trainer.seed,
            micro_train_batch_size_per_gpu=self.cfg.trainer.micro_train_batch_size_per_gpu,
            train_batch_size=self.cfg.trainer.train_batch_size,
        )
        strategy.setup_distributed()
        after = _gpu_attestation("ref_post_strategy", self._rank, self._local_rank, self.sequence_parallel_size)
        return {"process_group_init": self.task42_process_group_init, "initial": initial, "after": after, "mesh_rank_dim0": strategy.device_mesh.get_local_rank(mesh_dim=0), "mesh_shape": list(strategy.device_mesh.mesh.shape)}

    policy_cls.task42_probe = policy_probe
    ref_cls.task42_probe = ref_probe
    def make_observed_init(original_method):
        def observed_init(self):
            import ray
            import torch
            before = {
                "pid": os.getpid(),
                "rank": self._rank,
                "ray_gpu_ids": [float(x) for x in ray.get_gpu_ids()],
                "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
                "local_rank_env": os.environ.get("LOCAL_RANK"),
                "cuda_initialized_before_init_worker_process_group": bool(torch.cuda.is_initialized()),
            }
            result = original_method(self)
            before["cuda_initialized_after_init_worker_process_group"] = bool(torch.cuda.is_initialized())
            before["current_device_after_init_worker_process_group"] = int(torch.cuda.current_device()) if torch.cuda.is_initialized() else None
            if torch.cuda.is_initialized():
                props = torch.cuda.get_device_properties(torch.cuda.current_device())
                before["physical_uuid_after_init_worker_process_group"] = str(getattr(props, "uuid", None))
                before["device_name"] = props.name
            self.task42_process_group_init = before
            return result
        return observed_init

    policy_cls.init_worker_process_group = make_observed_init(policy_cls.init_worker_process_group)
    ref_cls.init_worker_process_group = make_observed_init(ref_cls.init_worker_process_group)


def _write_exclusive(path: Path, payload: dict) -> str:
    data = (json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--attempt", required=True, choices=("smoke_001", "smoke_002", "smoke_003"))
    args = ap.parse_args()
    out = TASK42_ROOT / "stageB" / args.attempt
    out.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    alarm_seconds = 300

    def timeout_handler(signum, frame):
        raise TimeoutError("TASK42_STAGE_B_SMOKE_300S_TIMEOUT")

    signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(alarm_seconds)
    payload = {
        "status": "IN_PROGRESS",
        "attempt": args.attempt,
        "host": os.uname().nodename,
        "utc_start": _utc(),
        "timeout_seconds": alarm_seconds,
        "model_activity": {"qwen_init": 0, "forward_rows": 0, "generation": 0, "optimizer_updates": 0, "critic": 0, "teacher": 0, "endpoint": 0},
        "scopes": ["Task36 actual PPORayActorGroup", "Task36 actual init_worker_process_group and device mesh", "Task36 actual FSDPStrategy.setup_distributed", "Task41 task40_hooks.install with Task42 evidence root"],
    }
    ray = None
    pg = None
    pgs = []
    original_init = None
    try:
        payload["host_gpus_before"] = _assert_live_preflight()
        import ray as ray_module
        ray = ray_module
        if ray.is_initialized():
            raise RuntimeError("REFUSING_EXISTING_RAY_SESSION")
        temp_root = Path("/tmp") / f"t42-{os.getpid()}"
        temp_root.mkdir(mode=0o700)
        if len(os.fsencode(str(temp_root))) > 48:
            raise RuntimeError("RAY_TEMP_ROOT_TOO_LONG")

        # Production PYTHONPATH precedence plus the isolated Task42 hook module.
        paths = [
            str(out),
            str(Path(__file__).resolve().parent),
            str(TASK41_ROOT / "source"),
            str(TASK41_ROOT / "source" / "task40_base"),
            str(TASK36_ROOT / "runtime"),
            str(TASK36_ROOT / "runtime" / "terminal_overlay"),
            str(TASK36_ROOT / "skyrl"),
        ]
        os.environ["PYTHONPATH"] = os.pathsep.join(paths + [os.environ.get("PYTHONPATH", "")])
        for path in reversed(paths):
            if path not in sys.path:
                sys.path.insert(0, path)
        os.environ["TASK40_ROOT"] = str(TASK42_ROOT)
        os.environ["TASK41_ROOT"] = str(TASK42_ROOT)
        from task41_ray_bootstrap import install_local_ray_init
        original_init = install_local_ray_init(
            ray,
            temp_root,
            runtime_env_updates={"worker_process_setup_hook": "task42_gpu_mapping_smoke_attempt003.install_worker_hook"},
            env_vars={"TASK40_ROOT": str(TASK42_ROOT), "TASK41_ROOT": str(TASK42_ROOT), "PYTHONPATH": os.environ["PYTHONPATH"]},
        )
        ray.init(address="local", num_cpus=32, num_gpus=8, include_dashboard=False, logging_level="ERROR")

        import torch
        from omegaconf import OmegaConf
        from ray.util.placement_group import placement_group, remove_placement_group
        from skyrl_train.workers.worker import PPORayActorGroup
        import skyrl_train.workers.fsdp.fsdp_worker as fsdp_worker

        cfg = OmegaConf.create(json.loads((TASK36_ROOT / "config.json").read_text()))
        policy_cls = fsdp_worker.FSDPPolicyRayActorBase
        ref_cls = fsdp_worker.FSDPRefRayActorBase
        payload["import_bindings"] = {
            "worker_module": str(Path(sys.modules[policy_cls.__module__].__file__).resolve()),
            "fsdp_worker_module": str(Path(fsdp_worker.__file__).resolve()),
            "config_sha256": hashlib.sha256((TASK36_ROOT / "config.json").read_bytes()).hexdigest(),
            "skyrl_actor_group_sha256": hashlib.sha256(Path(sys.modules[PPORayActorGroup.__module__].__file__).read_bytes()).hexdigest(),
        }
        _install_attestation_methods(policy_cls, ref_cls)
        PolicyRemote = ray.remote(num_gpus=1)(policy_cls)
        RefRemote = ray.remote(num_gpus=1)(ref_cls)
        pg = placement_group([{"GPU": 4, "CPU": 4}], strategy="PACK")
        pgs.append(pg)
        from skyrl_train.utils import get_ray_pg_ready_with_timeout
        get_ray_pg_ready_with_timeout(pg, timeout=30)

        policy_group = PPORayActorGroup(
            cfg, 1, 4, PolicyRemote, pg=pg, num_gpus_per_actor=0.75,
            colocate_all=False, sequence_parallel_size=int(cfg.trainer.policy.sequence_parallel_size),
        )
        policy_rows = ray.get([h.task42_probe.remote() for h in policy_group._actor_handlers], timeout=90)
        _append_fsync(out / "phase_events.jsonl", {"event": "policy_probe_completed", "utc": _utc(), "rows": policy_rows})
        policy_pids = {int(row["after"]["pid"]) for row in policy_rows}
        unknown = _compute_pids() - policy_pids
        if unknown:
            raise RuntimeError("UNOWNED_COMPUTE_PID_AFTER_POLICY:" + repr(sorted(unknown)))
        ref_group = PPORayActorGroup(
            cfg, 1, 4, RefRemote, pg=pg, num_gpus_per_actor=0.25,
            colocate_all=False, sequence_parallel_size=int(cfg.trainer.ref.sequence_parallel_size),
        )
        ref_rows = ray.get([h.task42_probe.remote() for h in ref_group._actor_handlers], timeout=90)
        _append_fsync(out / "phase_events.jsonl", {"event": "reference_probe_completed", "utc": _utc(), "rows": ref_rows})
        all_owned = policy_pids | {int(row["after"]["pid"]) for row in ref_rows}
        unknown = _compute_pids() - all_owned
        if unknown:
            raise RuntimeError("UNOWNED_COMPUTE_PID_AFTER_REF:" + repr(sorted(unknown)))

        # Use the frozen Task36 SkyRL inference-engine factory and pinned
        # vLLM RayDistributedExecutor placement code, stopping immediately
        # after Worker.init_device and before any load_model call.
        from ray.util.placement_group import placement_group
        from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
        import skyrl_train.inference_engines.vllm.vllm_engine as skyrl_vllm_engine
        import task42_vllm_probe

        payload["import_bindings"].update(
            {
                "skyrl_vllm_engine_module": str(Path(skyrl_vllm_engine.__file__).resolve()),
                "vllm_probe_sha256": hashlib.sha256(Path(task42_vllm_probe.__file__).read_bytes()).hexdigest(),
            }
        )
        if bool(cfg.trainer.placement.colocate_all):
            raise RuntimeError("UNEXPECTED_COLOCATE_ALL_FOR_FROZEN_TP4_PATH")
        vllm_pg = placement_group([{"GPU": 1, "CPU": 1} for _ in range(4)], strategy="PACK")
        pgs.append(vllm_pg)
        get_ray_pg_ready_with_timeout(vllm_pg, timeout=30)
        ProbeRemote = ray.remote(task42_vllm_probe.Task42NoModelEngineProbe)
        skyrl_vllm_engine.VLLMRayActor = ProbeRemote
        skyrl_vllm_engine.AsyncVLLMRayActor = ProbeRemote
        vllm_engines = create_ray_wrapped_inference_engines_from_config(cfg, vllm_pg, tokenizer=None)
        vllm_rows = ray.get(vllm_engines[0].inference_engine_actor.task42_collect.remote(), timeout=150)
        _append_fsync(out / "phase_events.jsonl", {"event": "vllm_tp4_probe_completed", "utc": _utc(), "result": vllm_rows})
        vllm_uuids = [row.get("physical_uuid_from_torch") for row in vllm_rows["workers"]]
        if len(vllm_rows["workers"]) != 4 or any(x is None for x in vllm_uuids) or len(set(vllm_uuids)) != 4:
            raise RuntimeError("VLLM_TP4_DEVICE_UUID_MAPPING_NOT_DISTINCT")
        all_owned |= {int(row["pid"]) for row in vllm_rows["workers"]}
        unknown = _compute_pids() - all_owned
        if unknown:
            raise RuntimeError("UNOWNED_COMPUTE_PID_AFTER_VLLM:" + repr(sorted(unknown)))

        policy_uuids = [row["after"]["physical_uuid_from_torch"] for row in policy_rows]
        ref_uuids = [row["after"]["physical_uuid_from_torch"] for row in ref_rows]
        if any(x is None for x in policy_uuids + ref_uuids):
            raise RuntimeError("PHYSICAL_UUID_UNAVAILABLE")
        policy_set = set(policy_uuids)
        ref_set = set(ref_uuids)
        vllm_set = set(vllm_uuids)
        role_relation = {
            "policy_unique_uuid_count": len(policy_set),
            "reference_unique_uuid_count": len(ref_set),
            "vllm_unique_uuid_count": len(vllm_set),
            "policy_reference_same_uuid_set": policy_set == ref_set,
            "vllm_disjoint_from_policy_reference": vllm_set.isdisjoint(policy_set | ref_set),
            "union_unique_uuid_count": len(policy_set | ref_set | vllm_set),
            "expected": "policy/ref share four physical GPUs; separate TP4 vLLM group uses the other four GPUs",
        }
        payload["expected_role_uuid_relation"] = role_relation
        if (
            len(policy_rows) != 4
            or len(ref_rows) != 4
            or len(vllm_rows["workers"]) != 4
            or len(policy_set) != 4
            or len(ref_set) != 4
            or len(vllm_set) != 4
            or policy_set != ref_set
            or not vllm_set.isdisjoint(policy_set | ref_set)
            or len(policy_set | ref_set | vllm_set) != 8
        ):
            payload["mapping_verdict"] = "FAIL_DISTINCT_POLICY_REF_UUID_SET"
        else:
            payload["mapping_verdict"] = "PASS_EXPECTED_POLICY_REF_VLLM_UUID_RELATION"
        payload.update({"policy": policy_rows, "reference": ref_rows, "vllm_tp4": vllm_rows, "own_compute_pids": sorted(all_owned), "host_gpus_after": _host_gpus(), "free_bytes_after": int(subprocess.check_output(["df", "-B1", "--output=avail", "/mnt/data"], text=True).splitlines()[-1]), "cuda_initialized_in_driver": bool(torch.cuda.is_initialized())})
        payload["status"] = "PASS_ALL_ROLES" if payload["mapping_verdict"].startswith("PASS") else "FAIL_POLICY_REF_MAPPING"
        return_code = 0 if payload["status"] == "PASS_ALL_ROLES" else 2
    except Exception as exc:
        payload.update({"status": "FAIL_OR_INCOMPLETE", "error_type": type(exc).__name__, "error": str(exc)[:2000]})
        return_code = 2
    finally:
        signal.alarm(0)
        payload["utc_end"] = _utc()
        payload["elapsed_seconds"] = round(time.monotonic() - start, 3)
        try:
            if pgs and ray is not None and ray.is_initialized():
                from ray.util.placement_group import remove_placement_group
                for owned_pg in reversed(pgs):
                    remove_placement_group(owned_pg)
        except Exception as exc:
            payload["pg_cleanup_error"] = str(exc)[:500]
        try:
            if ray is not None and ray.is_initialized():
                ray.shutdown()
        except Exception as exc:
            payload["ray_shutdown_error"] = str(exc)[:500]
        payload["post_shutdown_compute_pids"] = sorted(_compute_pids()) if ray is None or not ray.is_initialized() else "ray_still_initialized"
        payload["output_sha256"] = _write_exclusive(out / "TASK42_GPU_MAPPING_SMOKE.json", payload)
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
