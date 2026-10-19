#!/usr/bin/env python3
"""Build the preregistered Task92 0.75*M3 + 0.25*M0 HF checkpoint on CPU only.

This program is intentionally standalone and fail-closed. It never imports a
GPU runtime, never performs a model forward, and never modifies either source
model. A failed build leaves its new staging directory intact for inspection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from contextlib import ExitStack
from pathlib import Path
from typing import Any


EXPECTED_M0_TREE = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
EXPECTED_M3_TREE = "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
EXPECTED_KEYS = 399
EXPECTED_NUMEL = 8_190_735_360
ALPHA_M3 = 0.75
ALPHA_M0 = 0.25
MIN_DISK_FREE = 150_000_000_000
MAX_BUILD_DISK = 100 * 1024**3
MIN_RAM_AVAILABLE = 128 * 1024**3
MAX_TEMP_SHARD_BYTES = 8 * 1024**3


class GateError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inventory(root: Path) -> tuple[list[dict[str, Any]], int]:
    if root.is_symlink() or not root.is_dir():
        raise GateError(f"source root is not a real directory: {root}")
    rows: list[dict[str, Any]] = []
    total = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        parent = Path(current)
        for name in dirs:
            if (parent / name).is_symlink():
                raise GateError(f"symlink directory refused: {parent / name}")
        for name in files:
            path = parent / name
            if path.is_symlink() or not path.is_file():
                raise GateError(f"non-regular source file refused: {path}")
            size = path.stat().st_size
            total += size
            rows.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "size_bytes": size,
                    "sha256": sha256_file(path),
                }
            )
    rows.sort(key=lambda row: row["path"])
    return rows, total


def m0_tree_sha(rows: list[dict[str, Any]]) -> str:
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def m3_tree_sha(rows: list[dict[str, Any]]) -> str:
    payload = "\n".join(
        "{}\t{}\t{}".format(row["path"], row["size_bytes"], row["sha256"])
        for row in rows
    ) + "\n"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    parent_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def model_signature(root: Path, safe_open: Any) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    config = json.loads((root / "config.json").read_text())
    index = json.loads((root / "model.safetensors.index.json").read_text())
    weight_map = index.get("weight_map")
    if not isinstance(weight_map, dict) or len(weight_map) != EXPECTED_KEYS:
        raise GateError(f"expected {EXPECTED_KEYS} indexed tensors at {root}")
    signature: dict[str, Any] = {}
    shard_keys: dict[str, list[str]] = {}
    for key, shard in weight_map.items():
        if not isinstance(key, str) or not isinstance(shard, str):
            raise GateError("invalid safetensors weight_map entry")
        shard_keys.setdefault(shard, []).append(key)
    if not shard_keys:
        raise GateError(f"empty shard map at {root}")
    for shard, keys in sorted(shard_keys.items()):
        shard_path = root / shard
        if shard_path.is_symlink() or not shard_path.is_file():
            raise GateError(f"missing/indirect safetensors shard: {shard_path}")
        with safe_open(str(shard_path), framework="pt", device="cpu") as handle:
            actual = set(handle.keys())
            if actual != set(keys):
                raise GateError(f"index/shard key mismatch in {shard_path}")
            for key in keys:
                tensor_slice = handle.get_slice(key)
                signature[key] = {
                    "shape": list(tensor_slice.get_shape()),
                    "dtype": tensor_slice.get_dtype(),
                    "source_shard": shard,
                }
    if set(signature) != set(weight_map):
        raise GateError(f"index does not cover tensor metadata at {root}")
    return config, index, signature


def resolved_config_check(m0: Path, m3: Path) -> dict[str, Any]:
    # This checks config resolution only; it does not instantiate the model.
    from transformers import AutoConfig

    config0 = AutoConfig.from_pretrained(str(m0), local_files_only=True, trust_remote_code=False)
    config3 = AutoConfig.from_pretrained(str(m3), local_files_only=True, trust_remote_code=False)
    d0, d3 = config0.to_dict(), config3.to_dict()
    metadata_fields = {
        "_name_or_path",
        "architectures",
        "pad_token_id",
        "torch_dtype",
        "transformers_version",
        "use_cache",
    }
    differences = {
        key: {"M0": d0.get(key), "M3": d3.get(key)}
        for key in sorted(set(d0) | set(d3))
        if key not in metadata_fields and d0.get(key) != d3.get(key)
    }
    if differences:
        raise GateError(f"resolved native Qwen3 configs differ: {json.dumps(differences, sort_keys=True)}")
    if config0.model_type != "qwen3" or config3.model_type != "qwen3":
        raise GateError("both parents must resolve to native Qwen3 configs")
    raw0 = json.loads((m0 / "config.json").read_text())
    raw3 = json.loads((m3 / "config.json").read_text())
    raw_differences = {
        key: [raw0.get(key), raw3.get(key)]
        for key in sorted(set(raw0) | set(raw3))
        if raw0.get(key) != raw3.get(key)
    }
    expected_raw_fields = {
        "architectures",
        "layer_types",
        "pad_token_id",
        "torch_dtype",
        "transformers_version",
        "use_cache",
    }
    if set(raw_differences) != expected_raw_fields:
        raise GateError(f"raw config differences changed: {sorted(raw_differences)}")
    if any(value != "full_attention" for value in config0.to_dict().get("layer_types", [])):
        raise GateError("resolved Qwen3 layer_types are not all full_attention")
    return {
        "transformers_version": __import__("transformers").__version__,
        "resolved_config_equal": True,
        "resolved_config_sha256": hashlib.sha256(
            json.dumps(d0, sort_keys=True, separators=(",", ":"), default=str).encode()
        ).hexdigest(),
        "ignored_runtime_metadata_fields": sorted(metadata_fields),
        "raw_config_differences": raw_differences,
    }


def tokenizer_check(m0: Path, m3: Path) -> dict[str, Any]:
    from transformers import AutoTokenizer

    names = [
        "added_tokens.json",
        "chat_template.jinja",
        "merges.txt",
        "special_tokens_map.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "vocab.json",
    ]
    hashes: dict[str, str] = {}
    for name in names:
        a, b = m0 / name, m3 / name
        if not a.is_file() or not b.is_file() or sha256_file(a) != sha256_file(b):
            raise GateError(f"tokenizer/template file mismatch: {name}")
        hashes[name] = sha256_file(b)
    tok0 = AutoTokenizer.from_pretrained(str(m0), local_files_only=True, use_fast=True, trust_remote_code=False)
    tok3 = AutoTokenizer.from_pretrained(str(m3), local_files_only=True, use_fast=True, trust_remote_code=False)
    if tok0.get_vocab() != tok3.get_vocab() or tok0.chat_template != tok3.chat_template or len(tok0) != len(tok3):
        raise GateError("resolved tokenizer vocabulary/template mismatch")
    if (m0 / "generation_config.json").read_bytes() != (m3 / "generation_config.json").read_bytes():
        raise GateError("generation_config differs between M0 and M3")
    return {
        "tokenizer_file_hashes": hashes,
        "tokenizer_vocab_equal": True,
        "tokenizer_length": len(tok3),
        "chat_template_equal": True,
        "generation_config_equal": True,
    }


def finite_tensor(tensor: Any, torch: Any) -> bool:
    flat = tensor.reshape(-1)
    for start in range(0, flat.numel(), 1_000_000):
        if not bool(torch.isfinite(flat[start : start + 1_000_000]).all().item()):
            return False
    return True


def run_self_test() -> None:
    import torch

    a = torch.tensor([0.0, 1.0, -2.0], dtype=torch.bfloat16)
    b = torch.tensor([4.0, 5.0, 6.0], dtype=torch.float32)
    got = b.float() * ALPHA_M3 + a.float() * ALPHA_M0
    want = torch.tensor([3.0, 4.0, 4.0], dtype=torch.float32)
    if not torch.equal(got, want):
        raise GateError(f"synthetic FP32 interpolation test failed: {got}")
    if not finite_tensor(got, torch):
        raise GateError("synthetic finite check failed")
    print("SELF_TEST PASS: FP32 formula, BF16 source promotion, finite-value check")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--m0", type=Path, default=Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17"))
    parser.add_argument("--m3", type=Path, default=Path("/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy"))
    parser.add_argument("--out", type=Path, default=Path("/mnt/data/ywj/task92_weight_interp_20261019/models/task92_interp_0p75m3_0p25m0"))
    parser.add_argument("--receipt", type=Path, default=Path("/mnt/data/ywj/task92_weight_interp_20261019/status/TASK92_BUILD_RECEIPT.json"))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    if args.self_test:
        run_self_test()
        return 0
    if os.environ.get("CUDA_VISIBLE_DEVICES") not in ("", "-1"):
        raise GateError("CUDA_VISIBLE_DEVICES must be empty or -1")

    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file

    if torch.cuda.is_initialized():
        raise GateError("CUDA was initialized in a CPU-only builder")
    m0, m3 = args.m0.resolve(strict=True), args.m3.resolve(strict=True)
    out = args.out.absolute()
    receipt_path = args.receipt.absolute()
    if out.exists() or out.is_symlink():
        raise GateError(f"output already exists; no overwrite: {out}")
    if receipt_path.exists() or receipt_path.is_symlink():
        raise GateError(f"receipt already exists; no overwrite: {receipt_path}")
    if out == m0 or out == m3 or out in m0.parents or out in m3.parents or m0 in out.parents or m3 in out.parents:
        raise GateError("output/source path overlap refused")
    stage = out.with_name("." + out.name + ".task92-stage")
    if stage.exists() or stage.is_symlink():
        raise GateError(f"pre-existing stage path; preserve and stop: {stage}")
    if receipt_path.parent.parent != out.parent.parent or receipt_path.parent.name != "status":
        raise GateError("receipt must stay outside the HF model directory under Task92 status/")

    disk_anchor = out.parent
    while not disk_anchor.exists():
        disk_anchor = disk_anchor.parent
    free = shutil.disk_usage(disk_anchor).free
    try:
        available_ram = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))) * 1024
    except Exception as exc:
        raise GateError(f"cannot read available RAM: {exc}") from exc
    if free < MIN_DISK_FREE:
        raise GateError(f"disk free {free} < required {MIN_DISK_FREE}")
    if available_ram < MIN_RAM_AVAILABLE:
        raise GateError(f"available RAM {available_ram} < required {MIN_RAM_AVAILABLE}")

    rows0, bytes0 = inventory(m0)
    rows3, bytes3 = inventory(m3)
    sha0, sha3 = m0_tree_sha(rows0), m3_tree_sha(rows3)
    if sha0 != EXPECTED_M0_TREE or sha3 != EXPECTED_M3_TREE:
        raise GateError(f"source tree binding mismatch: M0={sha0}, M3={sha3}")
    if len(rows0) != 14 or len(rows3) != 17:
        raise GateError(f"unexpected source file counts: M0={len(rows0)}, M3={len(rows3)}")

    config0, index0, sig0 = model_signature(m0, safe_open)
    config3, index3, sig3 = model_signature(m3, safe_open)
    if set(sig0) != set(sig3) or len(sig0) != EXPECTED_KEYS:
        raise GateError("M0/M3 tensor key sets differ")
    total_numel = 0
    for key in sorted(sig0):
        if sig0[key]["shape"] != sig3[key]["shape"]:
            raise GateError(f"shape mismatch: {key}")
        shape = sig0[key]["shape"]
        numel = 1
        for dim in shape:
            numel *= int(dim)
        total_numel += numel
    if total_numel != EXPECTED_NUMEL:
        raise GateError(f"unexpected tensor element total: {total_numel}")
    if {meta["dtype"] for meta in sig0.values()} != {"BF16"}:
        raise GateError("M0 tensor dtypes differ from the frozen BF16 parent")
    if {meta["dtype"] for meta in sig3.values()} != {"F32"}:
        raise GateError("M3 tensor dtypes differ from the frozen F32 export")

    config_evidence = resolved_config_check(m0, m3)
    tokenizer_evidence = tokenizer_check(m0, m3)
    if config3.get("model_type") != "qwen3" or config3.get("num_hidden_layers") != 36 or config3.get("vocab_size") != 151936:
        raise GateError("M3 model family/dimensions differ from frozen Qwen3")

    source_shards3 = sorted({meta["source_shard"] for meta in sig3.values()})
    output_float_bytes = 0
    for key, meta in sig3.items():
        numel = 1
        for dim in meta["shape"]:
            numel *= int(dim)
        dtype0, dtype3 = sig0[key]["dtype"], meta["dtype"]
        if dtype0 == "BF16" and dtype3 == "F32":
            output_float_bytes += numel * 4
        else:
            raise GateError(f"unsupported dtype pair for {key}: M0={dtype0}, M3={dtype3}")
    max_shard_estimate = max(
        sum(
            (int(__import__("math").prod(sig3[key]["shape"])) * 4)
            for key, meta in sig3.items()
            if meta["source_shard"] == shard
        )
        for shard in source_shards3
    )
    estimated_bytes_with_atomic_temp = output_float_bytes + max_shard_estimate + 64 * 1024 * 1024
    if estimated_bytes_with_atomic_temp > MAX_BUILD_DISK:
        raise GateError(f"output plus atomic temporary exceeds 100 GiB: {estimated_bytes_with_atomic_temp}")

    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stage.mkdir(mode=0o700)
    stage_model = stage
    copied: list[str] = []
    for row in rows3:
        name = row["path"]
        if name.startswith("model-") and name.endswith(".safetensors"):
            continue
        if name == "model.safetensors.index.json" or name == "config.json":
            continue
        source = m3 / name
        shutil.copyfile(source, stage_model / name)
        copied.append(name)

    output_config = dict(config3)
    output_config["architectures"] = ["Qwen3ForCausalLM"]
    output_config["torch_dtype"] = "float32"
    (stage_model / "config.json").write_text(json.dumps(output_config, indent=2, sort_keys=True) + "\n")

    weight_map: dict[str, str] = {}
    changed_bf16_elements = 0
    changed_bf16_tensors = 0
    max_abs_diff_from_m3 = 0.0
    total_weight_bytes = 0
    with ExitStack() as stack:
        readers0 = {
            shard: stack.enter_context(safe_open(str(m0 / shard), framework="pt", device="cpu"))
            for shard in sorted({meta["source_shard"] for meta in sig0.values()})
        }
        readers3 = {
            shard: stack.enter_context(safe_open(str(m3 / shard), framework="pt", device="cpu"))
            for shard in source_shards3
        }
        for output_idx, source_shard3 in enumerate(source_shards3, start=1):
            filename = f"model-{output_idx:05d}-of-{len(source_shards3):05d}.safetensors"
            tensors: dict[str, Any] = {}
            for key in sorted(k for k, meta in sig3.items() if meta["source_shard"] == source_shard3):
                t0 = readers0[sig0[key]["source_shard"]].get_tensor(key).contiguous()
                t3 = readers3[source_shard3].get_tensor(key).contiguous()
                if list(t0.shape) != sig0[key]["shape"] or list(t3.shape) != sig3[key]["shape"]:
                    raise GateError(f"runtime tensor shape mismatch: {key}")
                if not finite_tensor(t0, torch) or not finite_tensor(t3, torch):
                    raise GateError(f"non-finite source value: {key}")
                if t0.is_floating_point() and t3.is_floating_point():
                    blended = t3.to(torch.float32) * ALPHA_M3 + t0.to(torch.float32) * ALPHA_M0
                    if not finite_tensor(blended, torch):
                        raise GateError(f"non-finite interpolated value: {key}")
                    bf16_changed = 0
                    flat_blend, flat_m3 = blended.reshape(-1), t3.to(torch.bfloat16).reshape(-1)
                    for start in range(0, flat_blend.numel(), 1_000_000):
                        left = flat_blend[start : start + 1_000_000].to(torch.bfloat16)
                        right = flat_m3[start : start + 1_000_000]
                        bf16_changed += int(torch.count_nonzero(left != right).item())
                        if left.numel():
                            max_abs_diff_from_m3 = max(
                                max_abs_diff_from_m3,
                                float(torch.max(torch.abs(flat_blend[start : start + 1_000_000] - t3.reshape(-1)[start : start + 1_000_000])).item()),
                            )
                    changed_bf16_elements += bf16_changed
                    changed_bf16_tensors += int(bf16_changed > 0)
                    out_tensor = blended.contiguous()
                    total_weight_bytes += out_tensor.numel() * out_tensor.element_size()
                else:
                    if not torch.equal(t0, t3):
                        raise GateError(f"non-floating tensors differ: {key}")
                    out_tensor = t3.contiguous()
                    total_weight_bytes += out_tensor.numel() * out_tensor.element_size()
                tensors[key] = out_tensor
                weight_map[key] = filename
                del t0, t3, out_tensor
            shard_path = stage_model / filename
            tmp_path = shard_path.with_suffix(shard_path.suffix + ".tmp")
            if tmp_path.exists() or tmp_path.is_symlink():
                raise GateError(f"unexpected temporary target exists: {tmp_path}")
            save_file(tensors, str(tmp_path), metadata={"format": "pt"})
            with tmp_path.open("rb") as stream:
                os.fsync(stream.fileno())
            os.replace(tmp_path, shard_path)
            del tensors
        if not weight_map or set(weight_map) != set(sig0):
            raise GateError("output weight map does not cover all source tensors")
        index = {
            "metadata": {"total_parameters": total_numel, "total_size": total_weight_bytes},
            "weight_map": weight_map,
        }
        (stage_model / "model.safetensors.index.json").write_text(json.dumps(index, indent=2, sort_keys=True) + "\n")

    if changed_bf16_elements == 0:
        raise GateError("blend is identical to M3 after BF16 cast; no distinguishable candidate")
    if total_weight_bytes > output_float_bytes + 64 * 1024 * 1024:
        raise GateError("actual output size exceeded the preflight estimate")
    if stage_model.resolve() in (m0, m3):
        raise GateError("stage unexpectedly aliases a source model")

    output_rows, output_bytes = inventory(stage_model)
    output_tree = hashlib.sha256(
        json.dumps(output_rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    os.replace(stage_model, out)
    parent_fd = os.open(out.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)

    receipt = {
        "schema": "TASK92_WEIGHT_INTERPOLATION_BUILD_RECEIPT_V1",
        "status": "BUILD_PASS_CPU_ONLY_NO_MODEL_FORWARD",
        "m0_path": str(m0),
        "m3_path": str(m3),
        "m0_tree_sha256": sha0,
        "m3_tree_sha256": sha3,
        "m0_file_count": len(rows0),
        "m3_file_count": len(rows3),
        "m0_bytes": bytes0,
        "m3_bytes": bytes3,
        "tensor_count": len(sig0),
        "total_numel": total_numel,
        "tensor_keys_shapes_equal": True,
        "source_dtypes": {"M0": sorted({m["dtype"] for m in sig0.values()}), "M3": sorted({m["dtype"] for m in sig3.values()})},
        "formula": "FP32(0.75 * M3 + 0.25 * M0) for every floating tensor; non-floating tensors required exact equality",
        "alpha_m3": ALPHA_M3,
        "alpha_m0": ALPHA_M0,
        "output_path": str(out),
        "output_tree_sha256": output_tree,
        "output_file_count": len(output_rows),
        "output_bytes": output_bytes,
        "output_weight_bytes": total_weight_bytes,
        "output_shards": len(source_shards3),
        "bf16_changed_elements_vs_m3": changed_bf16_elements,
        "bf16_changed_tensors_vs_m3": changed_bf16_tensors,
        "bf16_changed_fraction_vs_m3": changed_bf16_elements / total_numel,
        "max_abs_difference_from_m3_fp32": max_abs_diff_from_m3,
        "resolved_config": config_evidence,
        "tokenizer": tokenizer_evidence,
        "resource_gate": {
            "disk_free_before_bytes": free,
            "min_disk_free_bytes": MIN_DISK_FREE,
            "estimated_output_plus_temp_bytes": estimated_bytes_with_atomic_temp,
            "max_build_disk_bytes": MAX_BUILD_DISK,
            "ram_available_before_bytes": available_ram,
            "min_ram_available_bytes": MIN_RAM_AVAILABLE,
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "cuda_initialized": torch.cuda.is_initialized(),
        },
        "copied_m3_nonweight_files": sorted(copied),
        "weights_written_as_fp32": True,
        "model_instantiated": False,
        "model_forward_calls": 0,
        "generation_calls": 0,
        "optimizer_updates": 0,
        "evaluation_trajectories": 0,
    }
    atomic_json(receipt_path, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except GateError as exc:
        print(f"TASK92_GATE_BLOCKED: {exc}", file=sys.stderr)
        raise SystemExit(2)
