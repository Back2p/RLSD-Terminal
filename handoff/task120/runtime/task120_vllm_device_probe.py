#!/usr/bin/env python3
"""One real vLLM 0.9.2 device probe; no model load or generation request."""
from __future__ import annotations

import ctypes
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

from task120_gpu_device_map import (
    EXPECTED_GPU_UUIDS,
    DeviceMapError,
    build_verified_index_map,
    compare_device_identity,
    query_nvidia_smi_inventory,
)


FIXED_PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
SCHEMA = "TASK120_REAL_VLLM_DEVICE_PROBE_V1"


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
    """Read every visible ordinal, keeping a row even when an API call fails."""
    rows: list[dict[str, Any]] = []
    try:
        driver = ctypes.CDLL("libcuda.so.1")
    except OSError as exc:
        return [
            {"cuda_logical_ordinal": ordinal, "cuda_error": f"driver_load:{type(exc).__name__}: {exc}"}
            for ordinal in range(8)
        ]

    driver.cuInit.argtypes = [ctypes.c_uint]
    driver.cuInit.restype = ctypes.c_int
    init_rc = int(driver.cuInit(0))
    uuid_fn = getattr(driver, "cuDeviceGetUuid_v2", None) or getattr(driver, "cuDeviceGetUuid", None)
    if uuid_fn is not None:
        uuid_fn.argtypes = [ctypes.POINTER(_CUuuid), ctypes.c_int]
        uuid_fn.restype = ctypes.c_int
    driver.cuDeviceGet.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_int]
    driver.cuDeviceGet.restype = ctypes.c_int
    driver.cuDeviceGetPCIBusId.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    driver.cuDeviceGetPCIBusId.restype = ctypes.c_int
    driver.cuDeviceGetName.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    driver.cuDeviceGetName.restype = ctypes.c_int

    for ordinal in range(8):
        row: dict[str, Any] = {"cuda_logical_ordinal": ordinal}
        if init_rc != 0:
            row["cuda_error"] = f"cuInit:{init_rc}"
            rows.append(row)
            continue
        device = ctypes.c_int()
        rc = int(driver.cuDeviceGet(ctypes.byref(device), ordinal))
        if rc != 0:
            row["cuda_error"] = f"cuDeviceGet:{rc}"
            rows.append(row)
            continue
        row["cuda_device_ordinal"] = int(device.value)
        if uuid_fn is None:
            row["cuda_uuid_error"] = "CUDA Driver API UUID query unavailable"
        else:
            raw_uuid = _CUuuid()
            rc = int(uuid_fn(ctypes.byref(raw_uuid), device.value))
            if rc == 0:
                row["uuid"] = f"GPU-{uuid.UUID(bytes=bytes(raw_uuid.bytes))}"
            else:
                row["cuda_uuid_error"] = f"cuDeviceGetUuid:{rc}"
        bus = ctypes.create_string_buffer(32)
        rc = int(driver.cuDeviceGetPCIBusId(bus, len(bus), device.value))
        if rc == 0:
            row["pci_bus_id"] = bus.value.decode("ascii", errors="replace")
        else:
            row["cuda_pci_error"] = f"cuDeviceGetPCIBusId:{rc}"
        name = ctypes.create_string_buffer(256)
        rc = int(driver.cuDeviceGetName(name, len(name), device.value))
        if rc == 0:
            row["name"] = name.value.decode("utf-8", errors="replace")
        else:
            row["cuda_name_error"] = f"cuDeviceGetName:{rc}"
        rows.append(row)
    return rows


def _base_record() -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "status": "FAILED_PRECLAIM",
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "cuda_device_order": os.environ.get("CUDA_DEVICE_ORDER"),
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "authorized_gpu_uuid_order": list(EXPECTED_GPU_UUIDS),
        "cuda_driver_devices": [],
        "nvml_devices": [],
        "device_identity_checks": [],
        "model_loads": 0,
        "generation_requests": 0,
        "claim_created": False,
    }


def run_probe() -> dict[str, Any]:
    result = _base_record()
    try:
        if sys.executable != FIXED_PYTHON:
            raise RuntimeError(f"wrong Python executable: {sys.executable}")
        if os.environ.get("CUDA_DEVICE_ORDER") != "PCI_BUS_ID":
            raise RuntimeError("CUDA_DEVICE_ORDER must be PCI_BUS_ID before process start")
        if not os.environ.get("CUDA_VISIBLE_DEVICES"):
            raise RuntimeError("CUDA_VISIBLE_DEVICES must contain the verified numeric map")

        # Collect both inventories before any comparison can fail, and retain
        # the raw rows in the result for a complete mismatch receipt.
        cuda_rows = _cuda_driver_inventory()
        result["cuda_driver_devices"] = cuda_rows
        nvml_rows = query_nvidia_smi_inventory()
        result["nvml_devices"] = nvml_rows
        nvml_by_uuid = {str(row.get("uuid", "")).casefold(): row for row in nvml_rows}
        checks = []
        for ordinal in range(8):
            cuda_row = cuda_rows[ordinal] if ordinal < len(cuda_rows) else {
                "cuda_logical_ordinal": ordinal, "cuda_error": "missing CUDA Driver API row",
            }
            expected_uuid = EXPECTED_GPU_UUIDS[ordinal]
            nvml_row = nvml_by_uuid.get(expected_uuid.casefold(), {
                "index": None,
                "uuid": expected_uuid,
                "pci_bus_id": None,
                "nvml_error": "authorized UUID absent from NVML inventory",
            })
            check = compare_device_identity(cuda_row, nvml_row)
            check["expected_authorized_uuid"] = expected_uuid
            check["cuda_row_errors"] = {
                key: value for key, value in cuda_row.items() if key.endswith("_error")
            }
            if nvml_row.get("nvml_error"):
                check["nvml_error"] = nvml_row["nvml_error"]
            checks.append(check)
        result["device_identity_checks"] = checks
        result["identity_check_count"] = len(checks)
        result["identity_match_count"] = sum(row["identity_match"] for row in checks)
        result["all_eight_uuid_and_pci_identities_match"] = (
            len(checks) == 8 and all(row["identity_match"] for row in checks)
        )

        # Resolve the numeric map only after preserving the full raw inventory.
        mapping = build_verified_index_map(nvml_rows)
        result["gpu_mapping_plan"] = mapping
        if os.environ.get("CUDA_VISIBLE_DEVICES") != mapping["cuda_visible_devices"]:
            raise RuntimeError("CUDA_VISIBLE_DEVICES differs from the freshly resolved numeric mapping")
        if not result["all_eight_uuid_and_pci_identities_match"]:
            result["error_type"] = "DeviceIdentityMismatch"
            result["error"] = "CUDA Driver UUID/PCI tuple disagrees with the corresponding authorized NVML device"
            return result

        # Only now import CUDA-bearing packages and invoke real vLLM 0.9.2.
        import torch
        if torch.cuda.is_initialized():
            raise RuntimeError("CUDA was initialized before the probe began")
        import vllm
        from vllm.platforms import current_platform

        result["vllm_version"] = vllm.__version__
        result["vllm_module_path"] = str(Path(vllm.__file__).resolve())
        if vllm.__version__ != "0.9.2":
            raise RuntimeError(f"expected vLLM 0.9.2, found {vllm.__version__}")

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
            raise RuntimeError("negative control failed: vLLM unexpectedly accepted a UUID as an integer ID")
        finally:
            os.environ["CUDA_VISIBLE_DEVICES"] = numeric_cvd
        result["negative_uuid_parser_control"] = negative_control

        if not torch.cuda.is_available() or torch.cuda.device_count() != 8:
            raise RuntimeError("PyTorch does not expose the eight mapped GPUs")
        devices: list[dict[str, Any]] = []
        for logical_id in range(8):
            vllm_physical_id = current_platform.device_id_to_physical_device_id(logical_id)
            expected_physical_id = int(numeric_cvd.split(",")[logical_id])
            if vllm_physical_id != expected_physical_id:
                raise RuntimeError(
                    f"vLLM device {logical_id} maps to {vllm_physical_id}, expected {expected_physical_id}"
                )
            torch_cap = tuple(torch.cuda.get_device_capability(logical_id))
            vllm_cap_obj = current_platform.get_device_capability(logical_id)
            if vllm_cap_obj is None:
                raise RuntimeError(f"vLLM returned no CUDA capability for logical device {logical_id}")
            vllm_cap = (int(vllm_cap_obj.major), int(vllm_cap_obj.minor))
            if vllm_cap != torch_cap:
                raise RuntimeError(f"vLLM/PyTorch capability mismatch on logical device {logical_id}")
            props = torch.cuda.get_device_properties(logical_id)
            devices.append({
                **checks[logical_id],
                "cuda_logical_ordinal": logical_id,
                "cuda_name": cuda_rows[logical_id].get("name"),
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
            raise RuntimeError("vLLM platform methods did not resolve from the fixed vLLM installation")

        result.update({
            "status": "PASS_NO_MODEL_LOAD_NO_GENERATION",
            "vllm_platform_class": f"{current_platform.__class__.__module__}.{current_platform.__class__.__qualname__}",
            "vllm_mapping_source": str(mapping_source),
            "vllm_mapping_source_sha256": sha256_file(mapping_source),
            "vllm_capability_source": str(platform_source),
            "vllm_capability_source_sha256": sha256_file(platform_source),
            "negative_uuid_parser_control": negative_control,
            "cuda_logical_device_count": torch.cuda.device_count(),
            "devices": devices,
            "tp4_device_checks": [
                {
                    "cuda_logical_ordinal": row["cuda_logical_ordinal"],
                    "cuda_uuid_raw": row["cuda_uuid_raw"],
                    "nvml_uuid_raw": row["nvml_uuid_raw"],
                    "cuda_pci_bus_id_raw": row["cuda_pci_bus_id_raw"],
                    "nvml_pci_bus_id_raw": row["nvml_pci_bus_id_raw"],
                    "cuda_pci_numeric": row["cuda_pci_numeric"],
                    "nvml_pci_numeric": row["nvml_pci_numeric"],
                    "identity_match": row["identity_match"],
                    "vllm_physical_device_id": row["vllm_physical_device_id"],
                    "vllm_cuda_capability": row["vllm_cuda_capability"],
                    "torch_cuda_capability": row["torch_cuda_capability"],
                }
                for row in devices[:4]
            ],
            "tp4_first_four_devices_resolved": (
                len(devices[:4]) == 4
                and all(row["identity_match"] for row in devices[:4])
                and all(row["vllm_cuda_capability"] == row["torch_cuda_capability"] for row in devices[:4])
            ),
        })
    except Exception as exc:
        result["error_type"] = type(exc).__name__
        result["error"] = str(exc)
    return result


def main() -> None:
    result = run_probe()
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)
    if result["status"] != "PASS_NO_MODEL_LOAD_NO_GENERATION":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
