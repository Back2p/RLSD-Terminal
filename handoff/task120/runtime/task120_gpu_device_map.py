"""Fail-closed mapping from the authorized GPU UUID set to CUDA ordinals.

This module deliberately uses only the standard library.  It can run before
PyTorch/vLLM import, so the process may set CUDA_DEVICE_ORDER and
CUDA_VISIBLE_DEVICES before any CUDA runtime initialization.
"""
from __future__ import annotations

import csv
import re
import subprocess
from typing import Any


EXPECTED_GPU_UUIDS = (
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
)

NVIDIA_SMI_QUERY = (
    "index,uuid,pci.bus_id,name,memory.total,memory.used,utilization.gpu"
)


class DeviceMapError(RuntimeError):
    pass


def parse_pci_bus_id(value: str) -> tuple[int, int, int, int]:
    match = re.fullmatch(r"([0-9a-fA-F]{4,8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])", value.strip())
    if match is None:
        raise DeviceMapError(f"invalid PCI bus id: {value!r}")
    return tuple(int(part, 16) for part in match.groups())  # type: ignore[return-value]


def compare_device_identity(
    cuda_row: dict[str, Any], nvml_row: dict[str, Any],
) -> dict[str, Any]:
    """Compare UUID plus all four numeric PCI fields, retaining raw evidence."""
    cuda_pci_raw = cuda_row.get("pci_bus_id")
    nvml_pci_raw = nvml_row.get("pci_bus_id")
    cuda_pci: tuple[int, int, int, int] | None = None
    nvml_pci: tuple[int, int, int, int] | None = None
    parse_errors: dict[str, str] = {}
    try:
        cuda_pci = parse_pci_bus_id(str(cuda_pci_raw))
    except (DeviceMapError, TypeError) as exc:
        parse_errors["cuda"] = str(exc)
    try:
        nvml_pci = parse_pci_bus_id(str(nvml_pci_raw))
    except (DeviceMapError, TypeError) as exc:
        parse_errors["nvml"] = str(exc)

    cuda_uuid = cuda_row.get("uuid")
    nvml_uuid = nvml_row.get("uuid")
    uuid_match = (
        isinstance(cuda_uuid, str) and isinstance(nvml_uuid, str)
        and cuda_uuid.casefold() == nvml_uuid.casefold()
    )
    pci_match = cuda_pci is not None and nvml_pci is not None and cuda_pci == nvml_pci
    return {
        "cuda_logical_ordinal": cuda_row.get("cuda_logical_ordinal"),
        "cuda_uuid_raw": cuda_uuid,
        "nvml_uuid_raw": nvml_uuid,
        "uuid_match": uuid_match,
        "cuda_pci_bus_id_raw": cuda_pci_raw,
        "nvml_pci_bus_id_raw": nvml_pci_raw,
        "cuda_pci_numeric": list(cuda_pci) if cuda_pci is not None else None,
        "nvml_pci_numeric": list(nvml_pci) if nvml_pci is not None else None,
        "pci_match_all_four_fields": pci_match,
        "pci_parse_errors": parse_errors,
        "identity_match": bool(uuid_match and pci_match),
    }


def parse_nvidia_smi_inventory(output: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(raw) != 7:
            raise DeviceMapError(f"expected 7 nvidia-smi fields, received {len(raw)}")
        index, uuid, pci, name, memory_total, memory_used, utilization = [x.strip() for x in raw]
        try:
            rows.append({
                "index": int(index),
                "uuid": uuid,
                "pci_bus_id": pci,
                "name": name,
                "memory_total_mib": int(memory_total),
                "memory_used_mib": int(memory_used),
                "utilization_gpu_pct": int(utilization.rstrip(" %")),
            })
        except ValueError as exc:
            raise DeviceMapError("nvidia-smi returned a nonnumeric inventory field") from exc
    if not rows:
        raise DeviceMapError("nvidia-smi returned an empty GPU inventory")
    return rows


def query_nvidia_smi_inventory() -> list[dict[str, Any]]:
    try:
        result = subprocess.run(
            ["nvidia-smi", f"--query-gpu={NVIDIA_SMI_QUERY}", "--format=csv,noheader,nounits"],
            check=True, capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise DeviceMapError(f"cannot query NVIDIA GPU inventory: {type(exc).__name__}") from exc
    return parse_nvidia_smi_inventory(result.stdout)


def build_verified_index_map(
    inventory: list[dict[str, Any]],
    expected_uuids: tuple[str, ...] = EXPECTED_GPU_UUIDS,
) -> dict[str, Any]:
    """Build numeric CVD values only when NVML index == PCI-order ordinal.

    CUDA_DEVICE_ORDER=PCI_BUS_ID makes CUDA physical ordinals follow PCI bus
    order.  vLLM 0.9.2 then interprets a numeric CVD token as an NVML index.
    Requiring both orders to agree avoids relying on an undocumented ordering
    assumption.  The real probe separately verifies every visible CUDA UUID.
    """
    if len(inventory) != len(expected_uuids) or len(expected_uuids) != 8:
        raise DeviceMapError("exactly the eight authorized GPUs must be present")
    indexes = [row.get("index") for row in inventory]
    uuids = [row.get("uuid") for row in inventory]
    pci_ids = [row.get("pci_bus_id") for row in inventory]
    if any(type(index) is not int for index in indexes) or len(set(indexes)) != 8:
        raise DeviceMapError("GPU indexes must be unique integers")
    if len(set(uuids)) != 8 or set(uuids) != set(expected_uuids):
        raise DeviceMapError("live GPU UUID set does not exactly match the authorized set")
    parsed_pci = [parse_pci_bus_id(str(value)) for value in pci_ids]
    if len(set(parsed_pci)) != 8:
        raise DeviceMapError("GPU PCI bus IDs are not unique")

    by_uuid = {str(row["uuid"]): row for row in inventory}
    pci_order = sorted(inventory, key=lambda row: parse_pci_bus_id(str(row["pci_bus_id"])))
    pci_order_indexes = [int(row["index"]) for row in pci_order]
    if pci_order_indexes != list(range(8)):
        raise DeviceMapError(
            "NVML indexes are not the CUDA_DEVICE_ORDER=PCI_BUS_ID ordinals; refusing numeric CVD"
        )

    expected_rows = [by_uuid[uuid] for uuid in expected_uuids]
    visible_indexes = [int(row["index"]) for row in expected_rows]
    return {
        "schema": "TASK120_GPU_INDEX_MAP_V1",
        "cuda_device_order": "PCI_BUS_ID",
        "authorized_uuid_order": list(expected_uuids),
        "visible_device_indices": visible_indexes,
        "cuda_visible_devices": ",".join(str(index) for index in visible_indexes),
        "nvml_index_equals_pci_order_ordinal": True,
        "inventory_by_authorized_uuid": expected_rows,
    }


def resolve_gpu_index_map() -> dict[str, Any]:
    return build_verified_index_map(query_nvidia_smi_inventory())
