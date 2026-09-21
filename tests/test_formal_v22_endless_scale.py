from __future__ import annotations

import json
from pathlib import Path

import pytest

from formal_v22_endless_difficulty_screen import (
    CONTEXT_LIMIT,
    MAX_INPUT_LENGTH,
    PROTOCOL_G,
    effective_seed,
)
from formal_v22_endless_scale_inventory import ORDER_SALT, tree_sha256


def test_screen_context_formula_and_seed_cells_are_disjoint():
    assert PROTOCOL_G == 4096
    assert CONTEXT_LIMIT - PROTOCOL_G - 256 == 36608
    assert MAX_INPUT_LENGTH == 36608
    seeds = {effective_seed(rank, slot) for rank in range(1, 97) for slot in range(1, 9)}
    assert len(seeds) == 768
    assert min(seeds) == 42000
    assert max(seeds) == 42767
    assert effective_seed(1, 1) == 42000
    assert effective_seed(96, 8) == 42767


def test_inventory_tree_hash_is_order_stable(tmp_path: Path):
    root = tmp_path / "task"
    (root / "b").mkdir(parents=True)
    (root / "a").mkdir()
    (root / "b" / "z").write_text("z", encoding="utf-8")
    (root / "a" / "x").write_text("x", encoding="utf-8")
    first = tree_sha256(root)
    (root / "a" / "x").unlink()
    (root / "a" / "x").write_text("x", encoding="utf-8")
    assert tree_sha256(root) == first
    assert ORDER_SALT == "formal-v22-endless-credit-v1"


def test_screening_qualifier_boundary_is_not_ceiling():
    from formal_v22_endless_difficulty_screen import task_summary

    manifest = {
        "training_screen_tasks": [
            {"screen_rank": 1, "ordered_index": 25, "task_id": "task_1"},
        ]
    }
    rows = {}
    for slot in range(1, 9):
        rows[(1, slot)] = {
            "screen_rank": 1,
            "rollout_slot": slot,
            "verifier_reward": 1.0 if slot == 1 else 0.0,
            "valid_outcome": True,
            "effective_seed": effective_seed(1, slot),
        }
    summary = task_summary(manifest, rows)[0]
    assert summary["successes"] == 1
    assert summary["qualifier"] is True
