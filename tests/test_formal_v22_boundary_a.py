from __future__ import annotations

import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "formal_v22_endless_boundary_a_finalize.py"
SPEC = importlib.util.spec_from_file_location("boundary_a_finalize", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_seed_formula_covers_exact_768_disjoint_keys():
    keys = {
        (rank, slot, MODULE.seed_for(rank, slot))
        for rank in range(1, MODULE.SCREEN_TASKS + 1)
        for slot in range(1, MODULE.ROLLOUTS_PER_TASK + 1)
    }
    assert len(keys) == 768
    assert min(seed for _, _, seed in keys) == 42000
    assert max(seed for _, _, seed in keys) == 42767


def test_seed_formula_rejects_out_of_range_cells():
    for rank, slot in ((0, 1), (97, 1), (1, 0), (1, 9)):
        try:
            MODULE.seed_for(rank, slot)
        except ValueError:
            pass
        else:
            raise AssertionError((rank, slot))


def test_boundary_counts_are_frozen():
    assert MODULE.QUALIFIED_TARGET == 120
    assert MODULE.ORDERED_BOUNDARY == 128
    assert MODULE.SCREEN_TASKS == 96
    assert MODULE.ROLLOUTS_PER_TASK == 8
