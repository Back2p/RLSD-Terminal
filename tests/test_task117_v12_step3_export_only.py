from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
import torch

from scripts.task117_v12_step3_export_only import (
    MODEL_METADATA_NAMES,
    ShardPart,
    merge_rank_state_dicts,
    merge_shard_parts,
    sha256_file,
    validate_output_isolation,
    validate_qwen3_config,
    validate_state_shapes,
    validate_tokenizer_vocab,
)


def _parts(full: torch.Tensor) -> list[ShardPart]:
    split = torch.chunk(full, 4, dim=0)
    return [
        ShardPart(
            rank=rank,
            local_tensor=split[rank].contiguous(),
            global_shape=tuple(full.shape),
            placements=(("Shard", 0),),
            mesh=(0, 1, 2, 3),
        )
        for rank in range(4)
    ]


def test_four_rank_concat_preserves_exact_values_dtype_and_shape() -> None:
    expected = torch.arange(24, dtype=torch.float32).reshape(8, 3)
    actual = merge_shard_parts(_parts(expected))
    assert actual.dtype == torch.float32
    assert actual.device.type == "cpu"
    assert tuple(actual.shape) == (8, 3)
    assert torch.equal(actual, expected)


def test_state_dict_merge_and_hf_shape_binding() -> None:
    a = torch.arange(24, dtype=torch.float32).reshape(8, 3)
    b = torch.arange(8, dtype=torch.float32).reshape(8, 1)
    parts_a, parts_b = _parts(a), _parts(b)
    ranks = [
        {"embed.weight": parts_a[i], "norm.weight": parts_b[i]}
        for i in range(4)
    ]
    merged = merge_rank_state_dicts(ranks)
    assert torch.equal(merged["embed.weight"], a)
    assert torch.equal(merged["norm.weight"], b)
    validate_state_shapes(
        {name: tuple(tensor.shape) for name, tensor in merged.items()},
        {"embed.weight": (8, 3), "norm.weight": (8, 1)},
    )


def test_missing_rank_is_rejected() -> None:
    with pytest.raises(ValueError, match="expected 4 rank shards"):
        merge_shard_parts(_parts(torch.arange(24, dtype=torch.float32).reshape(8, 3))[:3])


def test_missing_key_on_one_rank_is_rejected() -> None:
    full = torch.arange(24, dtype=torch.float32).reshape(8, 3)
    parts = _parts(full)
    ranks = [{"weight": parts[i]} for i in range(4)]
    ranks[2] = {}
    with pytest.raises(ValueError, match="key set mismatch"):
        merge_rank_state_dicts(ranks)


@pytest.mark.parametrize(
    "mutate,match",
    [
        (lambda parts: parts.__setitem__(2, ShardPart(2, parts[2].local_tensor, (9, 3), parts[2].placements, parts[2].mesh)), "global tensor shapes differ"),
        (lambda parts: parts.__setitem__(1, ShardPart(1, parts[1].local_tensor[:, :2], parts[1].global_shape, parts[1].placements, parts[1].mesh)), "non-sharded tensor dimensions"),
        (lambda parts: parts.__setitem__(1, ShardPart(1, parts[1].local_tensor.to(torch.bfloat16), parts[1].global_shape, parts[1].placements, parts[1].mesh)), "dtype"),
        (lambda parts: parts.__setitem__(3, ShardPart(3, parts[3].local_tensor, parts[3].global_shape, (("Shard", 1),), parts[3].mesh)), "placement"),
        (lambda parts: parts.__setitem__(0, ShardPart(1, parts[0].local_tensor, parts[0].global_shape, parts[0].placements, parts[0].mesh)), "ordered exactly"),
    ],
)
def test_malformed_shards_fail_closed(mutate, match: str) -> None:
    parts = _parts(torch.arange(24, dtype=torch.float32).reshape(8, 3))
    mutate(parts)
    with pytest.raises(ValueError, match=match):
        merge_shard_parts(parts)


def test_wrong_mesh_and_incomplete_concat_are_rejected() -> None:
    parts = _parts(torch.arange(24, dtype=torch.float32).reshape(8, 3))
    parts[0] = ShardPart(0, parts[0].local_tensor, parts[0].global_shape, parts[0].placements, (0, 1, 2, 4))
    with pytest.raises(ValueError, match="mesh"):
        merge_shard_parts(parts)

    parts = _parts(torch.arange(24, dtype=torch.float32).reshape(8, 3))
    parts[3] = ShardPart(3, parts[3].local_tensor[:1], parts[3].global_shape, parts[3].placements, parts[3].mesh)
    with pytest.raises(ValueError, match="do not sum"):
        merge_shard_parts(parts)


def test_architecture_missing_key_and_wrong_shape_are_rejected() -> None:
    with pytest.raises(ValueError, match="key mismatch"):
        validate_state_shapes({"w": (2, 2)}, {"w": (2, 2), "b": (2,)})
    with pytest.raises(ValueError, match="shape mismatch"):
        validate_state_shapes({"w": (2, 3)}, {"w": (2, 2)})


def test_wrong_model_config_and_architecture_are_rejected() -> None:
    valid = {
        "model_type": "qwen3",
        "architectures": ["Qwen3ForCausalLM"],
        "vocab_size": 151936,
    }
    validate_qwen3_config(valid)
    with pytest.raises(ValueError, match="model_type"):
        validate_qwen3_config({**valid, "model_type": "qwen2"})
    with pytest.raises(ValueError, match="architecture"):
        validate_qwen3_config({**valid, "architectures": ["OtherModel"]})
    validate_tokenizer_vocab(151669, 151936)
    with pytest.raises(ValueError, match="exceeds"):
        validate_tokenizer_vocab(151937, 151936)


def test_file_manifest_checks_hash_and_rejects_missing_or_changed_file(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    payload = source / "model.bin"
    payload.write_bytes(b"fixture model shard")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": "test-schema",
                "checkpoint_dir": str(source),
                "files": {
                    "model.bin": {
                        "size_bytes": payload.stat().st_size,
                        "sha256": sha256_file(payload),
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    # Exercise the file-manifest validator through its test schema adapter.
    from scripts.task117_v12_step3_export_only import verify_file_manifest

    assert verify_file_manifest(
        root=source,
        manifest_path=manifest,
        schema="test-schema",
        expected_names=("model.bin",),
    )["model.bin"] == sha256_file(payload)
    payload.write_bytes(b"tampered model shard")
    with pytest.raises(ValueError, match="size differs|SHA256 differs"):
        verify_file_manifest(
            root=source,
            manifest_path=manifest,
            schema="test-schema",
            expected_names=("model.bin",),
        )
    with pytest.raises(ValueError, match="file set"):
        verify_file_manifest(
            root=source,
            manifest_path=manifest,
            schema="test-schema",
            expected_names=("model.bin", "missing.bin"),
        )


def test_frozen_source_manifest_uses_full_sha256_and_discloses_audit_typo() -> None:
    path = Path(__file__).parents[1] / "handoff" / "v12_step3_export" / "STEP3_SOURCE_MODEL_SHA256.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert "63-character" in manifest["audit_digest_note"]
    assert all(len(row["sha256"]) == 64 for row in manifest["files"].values())


def test_output_must_not_touch_checkpoint_run_tree(tmp_path: Path) -> None:
    run_root = tmp_path / "frozen-run"
    checkpoint = run_root / "run" / "checkpoints" / "global_step_3"
    checkpoint.mkdir(parents=True)
    with pytest.raises(ValueError, match="outside the frozen v12 run tree"):
        validate_output_isolation(checkpoint, run_root / "exports" / "hf")
    output = tmp_path / "new-export" / "hf"
    validate_output_isolation(checkpoint, output)


def test_exporter_ast_has_no_training_or_gpu_execution_path() -> None:
    path = Path(__file__).parents[1] / "scripts" / "task117_v12_step3_export_only.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    forbidden_import_roots = {"ray", "skyrl_train", "turn_credit_pilot_train"}
    forbidden_calls = {
        "train",
        "fit",
        "backward",
        "step",
        "save_checkpoint",
        "save_ckpt",
        "save_hf_model",
        "resume",
        "generate",
        "rollout",
        "optimizer_step",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not ({alias.name.split(".")[0] for alias in node.names} & forbidden_import_roots)
        elif isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] not in forbidden_import_roots
        elif isinstance(node, ast.Call):
            function = node.func
            name = function.id if isinstance(function, ast.Name) else function.attr if isinstance(function, ast.Attribute) else ""
            assert name not in forbidden_calls
    source = path.read_text(encoding="utf-8")
    assert "CUDA_VISIBLE_DEVICES" in source
    assert "torch.cuda.is_initialized" in source
    assert "INIT_IDENTITY_UNPROVEN" in source
    assert "model.safetensors.index.json" not in MODEL_METADATA_NAMES

