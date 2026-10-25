#!/usr/bin/env python3
"""CPU-only, export-only adapter for the frozen Task117-v12 Step3 checkpoint.

This program is intentionally independent of SkyRL's trainer and FSDP runtime.
It reads only the four policy MODEL shards, concatenates the recorded
Shard(dim=0) local tensors on CPU, and writes a standalone HF safetensors tree
only when an explicit fresh export claim is supplied. It never restores an
optimizer or enters a training/evaluation path.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Mapping, Sequence

# This is a standalone CPU utility. Make GPUs invisible before importing torch.
os.environ["CUDA_VISIBLE_DEVICES"] = ""

import torch


WORLD_SIZE = 4
EXPECTED_MODEL_DTYPE = torch.float32
MODEL_SHARD_NAMES = tuple(
    f"policy/model_world_size_4_rank_{rank}.pt" for rank in range(WORLD_SIZE)
)
MODEL_METADATA_NAMES = (
    "config.json",
    "generation_config.json",
    "added_tokens.json",
    "chat_template.jinja",
    "merges.txt",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
)
CHECKPOINT_MANIFEST_SCHEMA = "TASK117_V12_STEP3_MODEL_SHARD_SHA256_V1"
METADATA_MANIFEST_SCHEMA = "TASK117_REBUILD_MODEL_METADATA_SHA256_V1"
EXPORT_CLAIM_SCHEMA = "TASK117_V12_STEP3_EXPORT_CLAIM_V1"
EXPORT_RUN_ID = "task117-v12-step3-hf-export-20261025"
EXPORT_STATUS = "APPROVED_FOR_SINGLE_CPU_EXPORT"
MIN_AVAILABLE_RAM_BYTES = 128 * 1024**3
MIN_OUTPUT_FREE_BYTES = 48 * 1024**3


@dataclass(frozen=True)
class ShardPart:
    """A CPU-local FSDP shard and the metadata needed to validate its join."""

    rank: int
    local_tensor: torch.Tensor
    global_shape: tuple[int, ...]
    placements: tuple[tuple[str, int | None], ...]
    mesh: tuple[int, ...]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def validate_qwen3_config(config_dict: Mapping[str, Any]) -> None:
    if config_dict.get("model_type") != "qwen3":
        raise ValueError("expected Qwen3 model_type")
    architectures = config_dict.get("architectures")
    if not isinstance(architectures, list) or "Qwen3ForCausalLM" not in architectures:
        raise ValueError("unexpected Qwen3 architecture declaration")
    if not isinstance(config_dict.get("vocab_size"), int) or config_dict["vocab_size"] <= 0:
        raise ValueError("invalid Qwen3 vocab_size")


def validate_tokenizer_vocab(tokenizer_length: int, model_vocab_size: int) -> None:
    # Qwen3's model embedding is padded beyond the tokenizer's highest ID.
    # Requiring equality would incorrectly reject the frozen source metadata.
    if tokenizer_length <= 0 or model_vocab_size <= 0:
        raise ValueError("tokenizer/model vocabulary sizes must be positive")
    if tokenizer_length > model_vocab_size:
        raise ValueError("tokenizer vocabulary exceeds model embedding vocabulary")


def _assert_cpu_only() -> None:
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA was initialized before the CPU export adapter ran")
    if torch.cuda.is_available():
        raise RuntimeError("CUDA is visible; run this adapter with CUDA disabled")


def _resolve_manifest_root(manifest: Mapping[str, Any], field: str, actual: Path) -> None:
    expected = manifest.get(field)
    if not isinstance(expected, str) or Path(expected).resolve() != actual.resolve():
        raise ValueError(f"manifest {field} does not match the supplied source path")


def verify_file_manifest(
    *,
    root: Path,
    manifest_path: Path,
    schema: str,
    expected_names: Sequence[str],
) -> dict[str, str]:
    """Verify a frozen exact file set and return its SHA256 values."""

    root = root.resolve(strict=True)
    manifest = _load_json(manifest_path)
    if manifest.get("schema") != schema:
        raise ValueError(f"unexpected manifest schema in {manifest_path}")
    _resolve_manifest_root(manifest, "root" if schema == METADATA_MANIFEST_SCHEMA else "checkpoint_dir", root)
    files = manifest.get("files")
    if not isinstance(files, dict) or set(files) != set(expected_names):
        raise ValueError("manifest file set differs from the frozen exact file list")

    actual_hashes: dict[str, str] = {}
    for relative_name in expected_names:
        entry = files[relative_name]
        if not isinstance(entry, dict):
            raise ValueError(f"invalid manifest entry: {relative_name}")
        source = (root / relative_name).resolve(strict=True)
        if not source.is_file() or not source.is_relative_to(root):
            raise ValueError(f"missing or unsafe source file: {source}")
        expected_size = entry.get("size_bytes")
        expected_hash = entry.get("sha256")
        if not isinstance(expected_size, int) or expected_size < 0:
            raise ValueError(f"invalid expected size for {relative_name}")
        if not isinstance(expected_hash, str) or len(expected_hash) != 64:
            raise ValueError(f"invalid expected SHA256 for {relative_name}")
        if source.stat().st_size != expected_size:
            raise ValueError(f"source size differs from frozen manifest: {relative_name}")
        actual_hash = sha256_file(source)
        if actual_hash != expected_hash:
            raise ValueError(f"source SHA256 differs from frozen manifest: {relative_name}")
        actual_hashes[relative_name] = actual_hash
        print(f"source_hash PASS {relative_name} bytes={expected_size} sha256={actual_hash}", flush=True)
    return actual_hashes


def validate_metadata_tree(metadata_root: Path) -> tuple[dict[str, Any], Any]:
    """Parse local Qwen3 config/tokenizer without loading model weights."""

    metadata_root = metadata_root.resolve(strict=True)
    for name in MODEL_METADATA_NAMES:
        path = metadata_root / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"required regular metadata file missing: {path}")
    config_dict = _load_json(metadata_root / "config.json")
    validate_qwen3_config(config_dict)

    # Parse every JSON metadata file and the tokenizer locally. No Hub/network
    # access, model weights, generation, or forward call is involved.
    for name in (
        "config.json",
        "generation_config.json",
        "added_tokens.json",
        "special_tokens_map.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "vocab.json",
    ):
        _load_json(metadata_root / name)
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        str(metadata_root), local_files_only=True, trust_remote_code=False
    )
    validate_tokenizer_vocab(len(tokenizer), int(config_dict["vocab_size"]))
    maximum_token_id = max(tokenizer.get_vocab().values())
    if maximum_token_id >= int(config_dict["vocab_size"]):
        raise ValueError("tokenizer contains an ID outside the model embedding vocabulary")
    return config_dict, tokenizer


def expected_hf_shapes(metadata_root: Path) -> dict[str, tuple[int, ...]]:
    """Build a meta-device architecture skeleton from local config only."""

    from transformers import AutoConfig, AutoModelForCausalLM

    config = AutoConfig.from_pretrained(
        str(metadata_root), local_files_only=True, trust_remote_code=False
    )
    if getattr(config, "model_type", None) != "qwen3":
        raise ValueError("HF config is not Qwen3")
    with torch.device("meta"):
        model = AutoModelForCausalLM.from_config(
            config, trust_remote_code=False, torch_dtype=torch.float32
        )
    shapes = {name: tuple(tensor.shape) for name, tensor in model.state_dict().items()}
    del model
    return shapes


def validate_state_shapes(
    state_shapes: Mapping[str, tuple[int, ...]],
    expected_shapes: Mapping[str, tuple[int, ...]],
) -> None:
    if set(state_shapes) != set(expected_shapes):
        missing = sorted(set(expected_shapes) - set(state_shapes))
        extra = sorted(set(state_shapes) - set(expected_shapes))
        raise ValueError(f"HF key mismatch missing={missing[:8]} extra={extra[:8]}")
    wrong = [
        name
        for name in state_shapes
        if tuple(state_shapes[name]) != tuple(expected_shapes[name])
    ]
    if wrong:
        raise ValueError(f"HF tensor shape mismatch: {wrong[:8]}")


def merge_shard_parts(
    parts: Sequence[ShardPart],
    *,
    expected_dtype: torch.dtype = EXPECTED_MODEL_DTYPE,
    expected_mesh: tuple[int, ...] = (0, 1, 2, 3),
) -> torch.Tensor:
    """Validate and concatenate one tensor's FSDP rank-local dim-0 shards."""

    if len(parts) != WORLD_SIZE:
        raise ValueError(f"expected {WORLD_SIZE} rank shards, got {len(parts)}")
    if tuple(part.rank for part in parts) != tuple(range(WORLD_SIZE)):
        raise ValueError("rank shards must be ordered exactly 0,1,2,3")
    first = parts[0]
    if not first.global_shape or any(size < 0 for size in first.global_shape):
        raise ValueError("invalid global tensor shape")
    if first.placements != (("Shard", 0),):
        raise ValueError(f"unsupported FSDP placement: {first.placements}")
    if first.mesh != expected_mesh:
        raise ValueError(f"unexpected FSDP mesh: {first.mesh}")
    if first.local_tensor.dtype != expected_dtype:
        raise ValueError(f"unexpected checkpoint dtype: {first.local_tensor.dtype}")

    local_parts: list[torch.Tensor] = []
    for part in parts:
        tensor = part.local_tensor
        if tensor.device.type != "cpu":
            raise ValueError("all local shards must be CPU tensors")
        if tensor.layout != torch.strided:
            raise ValueError("sparse/non-strided local shards are unsupported")
        if part.global_shape != first.global_shape:
            raise ValueError("rank global tensor shapes differ")
        if part.placements != first.placements or part.mesh != first.mesh:
            raise ValueError("rank placement/mesh metadata differs")
        if tensor.dtype != expected_dtype:
            raise ValueError("rank tensor dtypes differ from frozen FP32 checkpoint")
        if tensor.ndim != len(first.global_shape):
            raise ValueError("local tensor rank differs from global tensor rank")
        if tuple(tensor.shape[1:]) != tuple(first.global_shape[1:]):
            raise ValueError("non-sharded tensor dimensions do not match global shape")
        local_parts.append(tensor.detach().contiguous())

    joined = sum(int(tensor.shape[0]) for tensor in local_parts)
    if joined != int(first.global_shape[0]):
        raise ValueError("dim-0 shard lengths do not sum to the global tensor shape")
    merged = torch.cat(local_parts, dim=0).contiguous()
    if tuple(merged.shape) != first.global_shape or merged.dtype != expected_dtype:
        raise ValueError("merged tensor shape or dtype differs from frozen metadata")
    return merged


def merge_rank_state_dicts(
    rank_state_dicts: Sequence[Mapping[str, ShardPart]],
    *,
    expected_dtype: torch.dtype = EXPECTED_MODEL_DTYPE,
) -> dict[str, torch.Tensor]:
    if len(rank_state_dicts) != WORLD_SIZE:
        raise ValueError(f"expected {WORLD_SIZE} rank state dicts")
    expected_keys = set(rank_state_dicts[0])
    if not expected_keys:
        raise ValueError("empty model state dict")
    for rank, state in enumerate(rank_state_dicts):
        if set(state) != expected_keys:
            missing = sorted(expected_keys - set(state))
            extra = sorted(set(state) - expected_keys)
            raise ValueError(
                f"rank {rank} key set mismatch missing={missing[:8]} extra={extra[:8]}"
            )
        if any(part.rank != rank for part in state.values()):
            raise ValueError(f"rank {rank} contains a part with incorrect rank identity")
    merged: dict[str, torch.Tensor] = {}
    for name in sorted(expected_keys):
        parts = [state[name] for state in rank_state_dicts]
        merged[name] = merge_shard_parts(parts, expected_dtype=expected_dtype)
    return merged


def _state_dict_from_payload(payload: Any, rank: int) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise TypeError(f"rank {rank} checkpoint root is not a mapping")
    nested = payload.get("model")
    state = nested if isinstance(nested, Mapping) else payload
    if not state or not all(isinstance(value, torch.distributed.tensor.DTensor) for value in state.values()):
        raise TypeError(f"rank {rank} does not contain a DTensor-only policy model state")
    return state


def load_policy_model_shards(checkpoint_dir: Path) -> dict[str, torch.Tensor]:
    """Load exactly the four policy MODEL shards and merge them on CPU."""

    _assert_cpu_only()
    from torch.distributed.tensor import DTensor

    rank_states: list[dict[str, ShardPart]] = []
    for rank in range(WORLD_SIZE):
        shard_path = checkpoint_dir / "policy" / f"model_world_size_4_rank_{rank}.pt"
        payload = torch.load(
            shard_path,
            map_location="cpu",
            weights_only=False,
            mmap=True,
        )
        raw_state = _state_dict_from_payload(payload, rank)
        state: dict[str, ShardPart] = {}
        for name, value in raw_state.items():
            if not isinstance(value, DTensor):
                raise TypeError(f"rank {rank} {name} is not a DTensor")
            placements = tuple(
                (type(placement).__name__, getattr(placement, "dim", None))
                for placement in value.placements
            )
            mesh = tuple(int(index) for index in value.device_mesh.mesh.tolist())
            state[name] = ShardPart(
                rank=rank,
                local_tensor=value.to_local(),
                global_shape=tuple(int(size) for size in value.shape),
                placements=placements,
                mesh=mesh,
            )
        rank_states.append(state)
        del payload, raw_state
        print(
            f"loaded policy model shard rank={rank} tensors={len(state)} cuda_initialized={torch.cuda.is_initialized()}",
            flush=True,
        )
    merged = merge_rank_state_dicts(rank_states)
    del rank_states
    _assert_cpu_only()
    return merged


def validate_export_sources(
    *,
    checkpoint_dir: Path,
    metadata_root: Path,
    checkpoint_manifest: Path,
    metadata_manifest: Path,
) -> tuple[dict[str, str], dict[str, str], dict[str, Any]]:
    checkpoint_dir = checkpoint_dir.resolve(strict=True)
    metadata_root = metadata_root.resolve(strict=True)
    source_hashes = verify_file_manifest(
        root=checkpoint_dir,
        manifest_path=checkpoint_manifest,
        schema=CHECKPOINT_MANIFEST_SCHEMA,
        expected_names=MODEL_SHARD_NAMES,
    )
    metadata_hashes = verify_file_manifest(
        root=metadata_root,
        manifest_path=metadata_manifest,
        schema=METADATA_MANIFEST_SCHEMA,
        expected_names=MODEL_METADATA_NAMES,
    )
    config_dict, _tokenizer = validate_metadata_tree(metadata_root)
    return source_hashes, metadata_hashes, config_dict


def validate_real_checkpoint(
    *, checkpoint_dir: Path, metadata_root: Path
) -> tuple[dict[str, torch.Tensor], dict[str, Any]]:
    _assert_cpu_only()
    config_dict, _tokenizer = validate_metadata_tree(metadata_root)
    merged = load_policy_model_shards(checkpoint_dir)
    actual_shapes = {name: tuple(tensor.shape) for name, tensor in merged.items()}
    target_shapes = expected_hf_shapes(metadata_root)
    validate_state_shapes(actual_shapes, target_shapes)
    for name, tensor in merged.items():
        if tensor.dtype != EXPECTED_MODEL_DTYPE or tensor.device.type != "cpu":
            raise ValueError(f"unexpected merged tensor type for {name}")
    _assert_cpu_only()
    return merged, config_dict


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(parent.resolve(strict=True))
        return True
    except ValueError:
        return False


def validate_output_isolation(checkpoint_dir: Path, output_dir: Path) -> None:
    checkpoint_dir = checkpoint_dir.resolve(strict=True)
    output_dir = output_dir.resolve(strict=False)
    protected_run_root = checkpoint_dir.parents[2]
    if output_dir == protected_run_root or _is_within(output_dir, protected_run_root):
        raise ValueError("export output must be outside the frozen v12 run tree")
    if output_dir == checkpoint_dir or _is_within(output_dir, checkpoint_dir):
        raise ValueError("export output must be outside the checkpoint tree")
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError(f"export output already exists: {output_dir}")


def _available_ram_bytes() -> int:
    try:
        import psutil

        return int(psutil.virtual_memory().available)
    except ImportError as exc:
        raise RuntimeError("psutil is required for export memory preflight") from exc


def _free_space_bytes(path: Path) -> int:
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return int(shutil.disk_usage(probe).free)


def validate_claim(
    *,
    claim_path: Path,
    checkpoint_dir: Path,
    checkpoint_manifest: Path,
    metadata_manifest: Path,
    output_dir: Path,
    script_path: Path,
) -> None:
    claim = _load_json(claim_path.resolve(strict=True))
    expected = {
        "schema": EXPORT_CLAIM_SCHEMA,
        "status": EXPORT_STATUS,
        "run_id": EXPORT_RUN_ID,
        "checkpoint_dir": str(checkpoint_dir.resolve(strict=True)),
        "checkpoint_manifest_sha256": sha256_file(checkpoint_manifest),
        "metadata_manifest_sha256": sha256_file(metadata_manifest),
        "output_dir": str(output_dir.resolve(strict=False)),
        "export_script_sha256": sha256_file(script_path.resolve(strict=True)),
        "max_gpu_count": 0,
    }
    for key, value in expected.items():
        if claim.get(key) != value:
            raise ValueError(f"export claim mismatch at {key}")
    if _is_within(claim_path, checkpoint_dir.parents[2]):
        raise ValueError("fresh export claim must not be stored in the frozen v12 run tree")


def _validate_safetensors_tree(
    *, output_dir: Path, expected_shapes: Mapping[str, tuple[int, ...]], expected_dtype: torch.dtype
) -> str:
    from safetensors import safe_open

    weights = output_dir / "model.safetensors"
    if not weights.is_file() or weights.stat().st_size <= 0:
        raise ValueError("exported model.safetensors missing or empty")
    with safe_open(str(weights), framework="pt", device="cpu") as handle:
        keys = set(handle.keys())
        if keys != set(expected_shapes):
            raise ValueError("exported safetensors keys differ from the validated model state")
        for name in keys:
            shape = tuple(handle.get_slice(name).get_shape())
            if shape != tuple(expected_shapes[name]):
                raise ValueError(f"exported safetensors shape mismatch: {name}")
            dtype = handle.get_slice(name).get_dtype()
            if dtype != "F32" or expected_dtype != torch.float32:
                raise ValueError(f"exported safetensors dtype mismatch: {name} {dtype}")
    # Re-hash the written artifact so a later evaluator can bind to exact bytes.
    return sha256_file(weights)


def execute_export(
    *,
    checkpoint_dir: Path,
    metadata_root: Path,
    checkpoint_manifest: Path,
    metadata_manifest: Path,
    output_dir: Path,
    claim_path: Path,
    script_path: Path,
) -> dict[str, Any]:
    checkpoint_dir = checkpoint_dir.resolve(strict=True)
    metadata_root = metadata_root.resolve(strict=True)
    output_dir = output_dir.resolve(strict=False)
    validate_output_isolation(checkpoint_dir, output_dir)
    validate_claim(
        claim_path=claim_path,
        checkpoint_dir=checkpoint_dir,
        checkpoint_manifest=checkpoint_manifest,
        metadata_manifest=metadata_manifest,
        output_dir=output_dir,
        script_path=script_path,
    )
    if _available_ram_bytes() < MIN_AVAILABLE_RAM_BYTES:
        raise RuntimeError("available RAM is below the 128 GiB CPU export reserve")
    if _free_space_bytes(output_dir.parent) < MIN_OUTPUT_FREE_BYTES:
        raise RuntimeError("free space is below the 48 GiB export reserve")
    source_hashes, metadata_hashes, config_dict = validate_export_sources(
        checkpoint_dir=checkpoint_dir,
        metadata_root=metadata_root,
        checkpoint_manifest=checkpoint_manifest,
        metadata_manifest=metadata_manifest,
    )
    merged, _ = validate_real_checkpoint(
        checkpoint_dir=checkpoint_dir, metadata_root=metadata_root
    )
    expected_shapes = {name: tuple(tensor.shape) for name, tensor in merged.items()}

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.staging-", dir=output_dir.parent))
    try:
        for name in MODEL_METADATA_NAMES:
            shutil.copyfile(metadata_root / name, staging / name)
        from safetensors.torch import save_file

        save_file(merged, str(staging / "model.safetensors"), metadata={"format": "pt"})
        output_sha256 = _validate_safetensors_tree(
            output_dir=staging,
            expected_shapes=expected_shapes,
            expected_dtype=EXPECTED_MODEL_DTYPE,
        )
        output_manifest = {
            "schema": "TASK117_V12_STEP3_HF_EXPORT_V1",
            "status": "HF_TREE_WRITTEN_CPU_STRUCTURAL_VALIDATION_PASS",
            "global_step": 3,
            "source_checkpoint_dir": str(checkpoint_dir),
            "source_checkpoint_model_shard_sha256": source_hashes,
            "metadata_source_dir": str(metadata_root),
            "metadata_file_sha256": metadata_hashes,
            "model_type": config_dict["model_type"],
            "architecture": config_dict["architectures"],
            "tensor_count": len(merged),
            "tensor_dtype": "float32",
            "weights_file": "model.safetensors",
            "weights_sha256": output_sha256,
            "init_identity_status": "INIT_IDENTITY_UNPROVEN",
            "model_forward_loadability": "NOT_RUN",
        }
        (staging / "step3_export_manifest.json").write_text(
            json.dumps(output_manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        if output_dir.exists() or output_dir.is_symlink():
            raise FileExistsError(output_dir)
        os.replace(staging, output_dir)
        return output_manifest
    except Exception:
        if staging.exists():
            shutil.rmtree(staging)
        raise
    finally:
        del merged


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--validate-only", action="store_true")
    mode.add_argument("--execute-export", action="store_true")
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--metadata-root", type=Path, required=True)
    parser.add_argument("--checkpoint-manifest", type=Path, required=True)
    parser.add_argument("--metadata-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--claim-record", type=Path)
    return parser


def main() -> None:
    _assert_cpu_only()
    args = _parser().parse_args()
    if args.execute_export:
        if args.output_dir is None or args.claim_record is None:
            raise SystemExit("--execute-export requires --output-dir and --claim-record")
        result = execute_export(
            checkpoint_dir=args.checkpoint_dir,
            metadata_root=args.metadata_root,
            checkpoint_manifest=args.checkpoint_manifest,
            metadata_manifest=args.metadata_manifest,
            output_dir=args.output_dir,
            claim_path=args.claim_record,
            script_path=Path(__file__),
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return

    if args.output_dir is not None or args.claim_record is not None:
        raise SystemExit("--validate-only must not receive an output path or claim")
    available_ram = _available_ram_bytes()
    if available_ram < MIN_AVAILABLE_RAM_BYTES:
        raise RuntimeError("available RAM is below the 128 GiB CPU validation reserve")
    source_hashes, metadata_hashes, _config = validate_export_sources(
        checkpoint_dir=args.checkpoint_dir,
        metadata_root=args.metadata_root,
        checkpoint_manifest=args.checkpoint_manifest,
        metadata_manifest=args.metadata_manifest,
    )
    merged, config = validate_real_checkpoint(
        checkpoint_dir=args.checkpoint_dir,
        metadata_root=args.metadata_root,
    )
    summary = {
        "status": "CPU_EXPORT_ADAPTER_PASS",
        "mode": "VALIDATE_ONLY_NO_EXPORT",
        "global_step": 3,
        "model_type": config["model_type"],
        "tensor_count": len(merged),
        "tensor_dtype": "float32",
        "source_model_shard_count": len(source_hashes),
        "metadata_file_count": len(metadata_hashes),
        "available_ram_bytes_at_start": available_ram,
        "all_tensors_cpu": all(tensor.device.type == "cpu" for tensor in merged.values()),
        "cuda_initialized": torch.cuda.is_initialized(),
        "weights_written": False,
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    del merged


if __name__ == "__main__":
    main()
