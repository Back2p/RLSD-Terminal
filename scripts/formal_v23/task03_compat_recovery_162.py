#!/usr/bin/env python3
"""Protocol 162: metadata-only TASK03 checkpoint compatibility recovery.

This utility never instantiates a model and never edits an original export.
Gate A creates one fresh copy and proves the exact config-byte substitution.
Gate B re-hashes both trees and performs CPU-only Transformers/tokenizer/index
checks. The separate GPU load-only smoke is deliberately not implemented here.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


OLD_ARCH = "FSDPQwen3ForCausalLM"
NEW_ARCH = "Qwen3ForCausalLM"
MODEL_TYPE = "qwen3"
MIN_FREE_BYTES = 1_100_000_000_000
FROZEN_HASHES = {
    "manifests/task03_eval_manifest.json": "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864",
    "configs/task03_eval_contract.json": "c7bb986651fcc118357481a7efbf83921032da7cc216931ba57aad70d7addc9d",
    "configs/task03_resolved.json": "2a2b777056df69a0763490f51dd14803de30b6620d666d6b6679e167bf2bf7d3",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def tree_manifest(root: Path) -> list[dict[str, Any]]:
    root = root.resolve(strict=True)
    files: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"symlink prohibited in export tree: {path}")
        if path.is_file():
            files.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "size_bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
        elif not path.is_dir():
            raise RuntimeError(f"non-regular export entry: {path}")
    if not files:
        raise RuntimeError(f"empty export tree: {root}")
    return files


def write_json_exclusive(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with path.open("xb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def gate_a(
    source: Path,
    destination: Path,
    evidence_dir: Path,
    guard_path: Path,
    minimum_free_bytes: int = MIN_FREE_BYTES,
) -> None:
    source = source.resolve(strict=True)
    if destination.exists() or destination.is_symlink():
        raise RuntimeError(f"compat destination already exists; refusing overwrite: {destination}")
    if evidence_dir.exists() or evidence_dir.is_symlink():
        raise RuntimeError(f"Gate A evidence path already exists; refusing overwrite: {evidence_dir}")
    if source == destination or source in destination.parents or destination in source.parents:
        raise RuntimeError("source and compatibility destination must be disjoint")

    free_before = shutil.disk_usage(guard_path.resolve(strict=True)).free
    if free_before < minimum_free_bytes:
        raise RuntimeError(f"disk guard failed before copy: free={free_before}")

    original_config_bytes = (source / "config.json").read_bytes()
    original_config = json.loads(original_config_bytes)
    if original_config.get("architectures") != [OLD_ARCH]:
        raise RuntimeError(f"unexpected source architectures: {original_config.get('architectures')!r}")
    if original_config.get("model_type") != MODEL_TYPE:
        raise RuntimeError(f"unexpected source model_type: {original_config.get('model_type')!r}")
    old_token = json.dumps(OLD_ARCH, ensure_ascii=False).encode()
    new_token = json.dumps(NEW_ARCH, ensure_ascii=False).encode()
    if original_config_bytes.count(old_token) != 1:
        raise RuntimeError("expected architecture token must occur exactly once in config bytes")

    original_files = tree_manifest(source)
    shutil.copytree(source, destination, copy_function=shutil.copy2, symlinks=False)
    copied_files_before_edit = tree_manifest(destination)
    if original_files != copied_files_before_edit:
        raise RuntimeError("fresh copy does not exactly match source before metadata edit")

    copied_config_path = destination / "config.json"
    copied_config_before = copied_config_path.read_bytes()
    if copied_config_before != original_config_bytes:
        raise RuntimeError("copied config differs before authorized metadata edit")
    copied_config_after = copied_config_before.replace(old_token, new_token, 1)
    with copied_config_path.open("wb") as f:
        f.write(copied_config_after)
        f.flush()
        os.fsync(f.fileno())

    compat_files = tree_manifest(destination)
    source_by_path = {item["path"]: item for item in original_files}
    compat_by_path = {item["path"]: item for item in compat_files}
    if source_by_path.keys() != compat_by_path.keys():
        raise RuntimeError("source and compatibility file inventories differ")
    non_config_equal = all(
        source_by_path[p]["sha256"] == compat_by_path[p]["sha256"]
        for p in source_by_path
        if p != "config.json"
    )
    if not non_config_equal:
        raise RuntimeError("a non-config file changed in compatibility copy")

    compat_config_bytes = (destination / "config.json").read_bytes()
    if original_config_bytes.replace(old_token, new_token, 1) != compat_config_bytes:
        raise RuntimeError("config byte diff exceeds the one architecture-token substitution")
    compat_config = json.loads(compat_config_bytes)
    original_without_arch = dict(original_config)
    compat_without_arch = dict(compat_config)
    original_without_arch.pop("architectures", None)
    compat_without_arch.pop("architectures", None)
    if original_without_arch != compat_without_arch:
        raise RuntimeError("config semantic diff includes fields beyond architectures")
    if compat_config.get("architectures") != [NEW_ARCH] or compat_config.get("model_type") != MODEL_TYPE:
        raise RuntimeError("compat config has unexpected architecture or model_type")

    builder_sha = sha256_file(Path(__file__).resolve())
    write_json_exclusive(
        evidence_dir / "original_export_file_hashes_u5.json",
        {"checkpoint_update": 5, "source_export": str(source), "files": original_files},
    )
    write_json_exclusive(
        evidence_dir / "compat_export_file_hashes_u5.json",
        {"checkpoint_update": 5, "compat_export": str(destination), "files": compat_files},
    )
    write_json_exclusive(
        evidence_dir / "metadata_only_diff_u5.json",
        {
            "status": "TASK03_U5_COMPAT_COPY_METADATA_ONLY_PASS",
            "protocol": 162,
            "builder_sha256": builder_sha,
            "checkpoint_update": 5,
            "source_export": str(source),
            "compat_export": str(destination),
            "source_architectures": original_config["architectures"],
            "compat_architectures": compat_config["architectures"],
            "model_type_unchanged": original_config["model_type"] == compat_config["model_type"],
            "non_architecture_config_equal": original_without_arch == compat_without_arch,
            "config_exact_byte_transform": "one JSON string replacement: FSDPQwen3ForCausalLM -> Qwen3ForCausalLM",
            "only_changed_file": "config.json",
            "all_non_config_file_hashes_equal": non_config_equal,
            "file_count": len(original_files),
            "source_bytes": sum(i["size_bytes"] for i in original_files),
            "free_bytes_before": free_before,
            "free_bytes_after": shutil.disk_usage(guard_path.resolve(strict=True)).free,
        },
    )


def gate_b(
    source: Path,
    compat: Path,
    evidence_dir: Path,
    task_root: Path,
    base_model: Path,
) -> int:
    record: dict[str, Any] = {
        "protocol": 162,
        "checkpoint_update": 5,
        "source_export": str(source),
        "compat_export": str(compat),
        "model_instantiated": False,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    }
    try:
        import transformers
        import vllm
        from transformers import AutoConfig, AutoTokenizer

        tv = importlib.metadata.version("transformers")
        vv = importlib.metadata.version("vllm")
        record["transformers_version"] = tv
        record["vllm_version"] = vv
        if tv != "4.53.0" or vv != "0.9.2":
            raise RuntimeError(f"pinned runtime version mismatch: transformers={tv}, vllm={vv}")
        record["transformers_import"] = transformers.__version__
        record["vllm_import"] = getattr(vllm, "__version__", vv)

        source_files = tree_manifest(source.resolve(strict=True))
        compat_files = tree_manifest(compat.resolve(strict=True))
        source_by_path = {item["path"]: item for item in source_files}
        compat_by_path = {item["path"]: item for item in compat_files}
        if source_by_path.keys() != compat_by_path.keys():
            raise RuntimeError("current source/compat file inventories differ")
        if any(
            source_by_path[p]["sha256"] != compat_by_path[p]["sha256"]
            for p in source_by_path
            if p != "config.json"
        ):
            raise RuntimeError("current source/compat non-config hashes differ")

        source_cfg = load_json(source / "config.json")
        compat_cfg = load_json(compat / "config.json")
        if source_cfg.get("architectures") != [OLD_ARCH]:
            raise RuntimeError("original source architecture changed after Gate A")
        if compat_cfg.get("architectures") != [NEW_ARCH] or compat_cfg.get("model_type") != MODEL_TYPE:
            raise RuntimeError("compat config is not canonical Qwen3")
        source_cfg.pop("architectures", None)
        compat_cfg.pop("architectures", None)
        if source_cfg != compat_cfg:
            raise RuntimeError("source and compatibility configs differ beyond architectures")

        for rel, expected in FROZEN_HASHES.items():
            actual = sha256_file(task_root / rel)
            record.setdefault("frozen_hashes", {})[rel] = actual
            if actual != expected:
                raise RuntimeError(f"frozen Protocol 159 hash mismatch: {rel} {actual}")

        config = AutoConfig.from_pretrained(str(compat), local_files_only=True, trust_remote_code=False)
        if getattr(config, "model_type", None) != MODEL_TYPE:
            raise RuntimeError(f"AutoConfig model_type mismatch: {getattr(config, 'model_type', None)!r}")
        if getattr(config, "architectures", None) != [NEW_ARCH]:
            raise RuntimeError(f"AutoConfig architecture mismatch: {getattr(config, 'architectures', None)!r}")
        tokenizer = AutoTokenizer.from_pretrained(str(compat), local_files_only=True, trust_remote_code=False)
        record["autoconfig_class"] = type(config).__name__
        record["tokenizer_class"] = type(tokenizer).__name__
        record["tokenizer_length"] = len(tokenizer)
        record["tokenizer_vocab_size"] = getattr(tokenizer, "vocab_size", None)

        export_index_path = compat / "model.safetensors.index.json"
        base_index_path = base_model / "model.safetensors.index.json"
        export_index = load_json(export_index_path)
        base_index = load_json(base_index_path)
        export_map = export_index.get("weight_map")
        base_map = base_index.get("weight_map")
        if not isinstance(export_map, dict) or not isinstance(base_map, dict):
            raise RuntimeError("safetensors weight_map missing")
        export_keys, base_keys = set(export_map), set(base_map)
        if export_keys != base_keys:
            raise RuntimeError(
                f"state-dict key inventory mismatch: export={len(export_keys)}, base={len(base_keys)}, "
                f"only_export={len(export_keys-base_keys)}, only_base={len(base_keys-export_keys)}"
            )
        shard_names = set(export_map.values())
        if any(not (compat / shard).is_file() for shard in shard_names):
            raise RuntimeError("compat safetensors index references a missing shard")
        record["state_dict_key_count"] = len(export_keys)
        record["state_dict_keys_equal_to_base_qwen3"] = True
        record["referenced_shards"] = sorted(shard_names)
        record["compat_index_sha256"] = sha256_file(export_index_path)
        record["base_index_sha256"] = sha256_file(base_index_path)
        record["disk_free_bytes"] = shutil.disk_usage(task_root).free
        if record["disk_free_bytes"] < MIN_FREE_BYTES:
            raise RuntimeError(f"1.1 TB disk guard failed: {record['disk_free_bytes']}")
        record["status"] = "TASK03_U5_COMPAT_MODEL_FREE_PASS"
    except Exception as exc:  # Preserve a machine-readable failed preflight too.
        record["status"] = "TASK03_U5_COMPAT_MODEL_FREE_FAIL"
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        write_json_exclusive(evidence_dir / "model_free_preflight_u5.json", record)
        return 2

    write_json_exclusive(evidence_dir / "model_free_preflight_u5.json", record)
    return 0


def self_test() -> None:
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="task03-compat-162-selftest-") as tmp:
        base = Path(tmp)
        src = base / "source"
        src.mkdir()
        config = b'{\n  "architectures": ["FSDPQwen3ForCausalLM"],\n  "model_type": "qwen3",\n  "hidden_size": 8\n}\n'
        (src / "config.json").write_bytes(config)
        (src / "model.safetensors.index.json").write_text("{}\n", encoding="utf-8")
        (src / "shard.safetensors").write_bytes(b"fixture-only")
        dest = base / "compat" / "policy"
        evidence = base / "gate-a"
        # Only this synthetic, tiny fixture may bypass the production disk guard.
        gate_a(src, dest, evidence, base, minimum_free_bytes=1)
        assert load_json(dest / "config.json")["architectures"] == [NEW_ARCH]
        assert (src / "config.json").read_bytes() == config
        assert (src / "shard.safetensors").read_bytes() == (dest / "shard.safetensors").read_bytes()
        assert load_json(evidence / "metadata_only_diff_u5.json")["status"] == "TASK03_U5_COMPAT_COPY_METADATA_ONLY_PASS"
    print("TASK03_COMPAT_162_SELF_TEST_PASS")


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    a = sub.add_parser("gate-a")
    a.add_argument("--source", type=Path, required=True)
    a.add_argument("--destination", type=Path, required=True)
    a.add_argument("--evidence-dir", type=Path, required=True)
    a.add_argument("--guard-path", type=Path, required=True)
    b = sub.add_parser("gate-b")
    b.add_argument("--source", type=Path, required=True)
    b.add_argument("--compat", type=Path, required=True)
    b.add_argument("--evidence-dir", type=Path, required=True)
    b.add_argument("--task-root", type=Path, required=True)
    b.add_argument("--base-model", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "self-test":
        self_test()
    elif args.command == "gate-a":
        gate_a(args.source, args.destination, args.evidence_dir, args.guard_path)
    else:
        return gate_b(args.source, args.compat, args.evidence_dir, args.task_root, args.base_model)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
