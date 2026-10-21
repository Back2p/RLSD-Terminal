#!/usr/bin/env python3
"""Real vLLM 0.9.2 GPU-device probe; never loads a model or sends requests."""
from __future__ import annotations

import ctypes
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

from task119_gpu_device_map import EXPECTED_GPU_UUIDS, resolve_gpu_index_map


FIXED_PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"


class ProbeError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class _CUuuid(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]


def _cuda_driver_inventory() -> list[dict[str, Any]]:
    try:
        driver = ctypes.CDLL("libcuda.so.1")
    except OSError as exc:
        raise ProbeError("CUDA driver library libcuda.so.1 cannot be loaded") from exc

    def check(result: int, operation: str) -> None:
        if result != 0:
            raise ProbeError(f"CUDA Driver API {operation} failed with code {result}")

    driver.cuInit.argtypes = [ctypes.c_uint]
    driver.cuInit.restype = ctypes.c_int
    check(driver.cuInit(0), "cuInit")

    driver.cuDeviceGet.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_int]
    driver.cuDeviceGet.restype = ctypes.c_int
    uuid_fn = getattr(driver, "cuDeviceGetUuid_v2", None) or getattr(driver, "cuDeviceGetUuid", None)
    if uuid_fn is None:
        raise ProbeError("CUDA Driver API UUID query is unavailable")
    uuid_fn.argtypes = [ctypes.POINTER(_CUuuid), ctypes.c_int]
    uuid_fn.restype = ctypes.c_int
    driver.cuDeviceGetPCIBusId.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    driver.cuDeviceGetPCIBusId.restype = ctypes.c_int
    driver.cuDeviceGetName.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    driver.cuDeviceGetName.restype = ctypes.c_int

    result: list[dict[str, Any]] = []
    for ordinal in range(8):
        device = ctypes.c_int()
        check(driver.cuDeviceGet(ctypes.byref(device), ordinal), "cuDeviceGet")
        raw_uuid = _CUuuid()
        check(uuid_fn(ctypes.byref(raw_uuid), device.value), "cuDeviceGetUuid")
        bus = ctypes.create_string_buffer(32)
        check(driver.cuDeviceGetPCIBusId(bus, len(bus), device.value), "cuDeviceGetPCIBusId")
        name = ctypes.create_string_buffer(256)
        check(driver.cuDeviceGetName(name, len(name), device.value), "cuDeviceGetName")
        canonical_uuid = f"GPU-{uuid.UUID(bytes=bytes(raw_uuid.bytes))}"
        result.append({
            "cuda_logical_ordinal": ordinal,
            "uuid": canonical_uuid,
            "pci_bus_id": bus.value.decode("ascii"),
            "name": name.value.decode("utf-8", errors="replace"),
        })
    return result


def run_probe() -> dict[str, Any]:
    if sys.executable != FIXED_PYTHON:
        raise ProbeError(f"wrong Python executable: {sys.executable}")
    expected_map = resolve_gpu_index_map()
    expected_cvd = expected_map["cuda_visible_devices"]
    if os.environ.get("CUDA_DEVICE_ORDER") != "PCI_BUS_ID":
        raise ProbeError("CUDA_DEVICE_ORDER must be PCI_BUS_ID before process start")
    if os.environ.get("CUDA_VISIBLE_DEVICES") != expected_cvd:
        raise ProbeError("CUDA_VISIBLE_DEVICES differs from the freshly resolved numeric mapping")

    import torch
    if torch.cuda.is_initialized():
        raise ProbeError("CUDA was initialized before the probe began")
    import vllm
    from vllm.platforms import current_platform

    if vllm.__version__ != "0.9.2":
        raise ProbeError(f"expected vLLM 0.9.2, found {vllm.__version__}")

    # Reproduce the exact failing vLLM parser against an actual UUID string.
    # Restore the numeric value before any CUDA API is called.
    numeric_cvd = os.environ["CUDA_VISIBLE_DEVICES"]
    os.environ["CUDA_VISIBLE_DEVICES"] = EXPECTED_GPU_UUIDS[0]
    try:
        current_platform.device_id_to_physical_device_id(0)
    except ValueError as exc:
        negative_control = {
            "status": "EXPECTED_REJECTION",
            "input": EXPECTED_GPU_UUIDS[0],
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
    else:
        raise ProbeError("negative control failed: vLLM unexpectedly accepted a UUID as an integer ID")
    finally:
        os.environ["CUDA_VISIBLE_DEVICES"] = numeric_cvd

    physical_rows = _cuda_driver_inventory()
    visible_uuids = [row["uuid"] for row in physical_rows]
    if visible_uuids != list(EXPECTED_GPU_UUIDS):
        raise ProbeError("CUDA logical ordinals do not map to the exact authorized UUID order")
    expected_rows = expected_map["inventory_by_authorized_uuid"]
    for cuda_row, inventory_row in zip(physical_rows, expected_rows, strict=True):
        if cuda_row["pci_bus_id"].casefold() != inventory_row["pci_bus_id"].casefold():
            raise ProbeError("CUDA Driver API PCI identity disagrees with nvidia-smi/NVML")

    if not torch.cuda.is_available() or torch.cuda.device_count() != 8:
        raise ProbeError("PyTorch does not expose the eight mapped GPUs")
    devices: list[dict[str, Any]] = []
    for logical_id in range(8):
        vllm_physical_id = current_platform.device_id_to_physical_device_id(logical_id)
        expected_physical_id = int(expected_cvd.split(",")[logical_id])
        if vllm_physical_id != expected_physical_id:
            raise ProbeError(f"vLLM device {logical_id} maps to {vllm_physical_id}, expected {expected_physical_id}")
        torch_cap = tuple(torch.cuda.get_device_capability(logical_id))
        vllm_cap_obj = current_platform.get_device_capability(logical_id)
        if vllm_cap_obj is None:
            raise ProbeError(f"vLLM returned no CUDA capability for logical device {logical_id}")
        vllm_cap = (int(vllm_cap_obj.major), int(vllm_cap_obj.minor))
        if vllm_cap != torch_cap:
            raise ProbeError(f"vLLM/NVML capability mismatch on logical device {logical_id}")
        props = torch.cuda.get_device_properties(logical_id)
        devices.append({
            **physical_rows[logical_id],
            "vllm_physical_device_id": vllm_physical_id,
            "vllm_cuda_capability": list(vllm_cap),
            "torch_cuda_capability": list(torch_cap),
            "torch_name": props.name,
            "torch_total_memory_bytes": int(props.total_memory),
        })

    import inspect
    mapping_source = Path(inspect.getsourcefile(inspect.unwrap(current_platform.device_id_to_physical_device_id))).resolve()
    platform_source = Path(inspect.getsourcefile(inspect.unwrap(current_platform.get_device_capability))).resolve()
    if "site-packages/vllm/" not in str(mapping_source) or "site-packages/vllm/" not in str(platform_source):
        raise ProbeError("vLLM platform methods did not resolve from the fixed vLLM installation")

    return {
        "schema": "TASK119_REAL_VLLM_DEVICE_PROBE_V1",
        "status": "PASS_NO_MODEL_LOAD_NO_GENERATION",
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "vllm_version": vllm.__version__,
        "vllm_module_path": str(Path(vllm.__file__).resolve()),
        "vllm_platform_class": f"{current_platform.__class__.__module__}.{current_platform.__class__.__qualname__}",
        "vllm_mapping_source": str(mapping_source),
        "vllm_mapping_source_sha256": sha256_file(mapping_source),
        "vllm_capability_source": str(platform_source),
        "vllm_capability_source_sha256": sha256_file(platform_source),
        "cuda_device_order": os.environ["CUDA_DEVICE_ORDER"],
        "cuda_visible_devices": os.environ["CUDA_VISIBLE_DEVICES"],
        "authorized_gpu_uuid_order": list(EXPECTED_GPU_UUIDS),
        "negative_uuid_parser_control": negative_control,
        "cuda_logical_device_count": torch.cuda.device_count(),
        "devices": devices,
        "tp4_first_four_devices_resolved": len(devices[:4]) == 4,
        "model_loads": 0,
        "generation_requests": 0,
        "claim_created": False,
    }


def main() -> None:
    try:
        result = run_probe()
    except Exception as exc:
        print(json.dumps({
            "schema": "TASK119_REAL_VLLM_DEVICE_PROBE_V1",
            "status": "FAILED_PRECLAIM",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "model_loads": 0,
            "generation_requests": 0,
            "claim_created": False,
        }, sort_keys=True), file=sys.stderr, flush=True)
        raise
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
