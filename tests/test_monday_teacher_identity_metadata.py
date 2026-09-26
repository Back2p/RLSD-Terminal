from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "turn_credit_pilot_train.py"
    spec = importlib.util.spec_from_file_location("turn_credit_pilot_train_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Batch:
    def __init__(self, metadata=None):
        self.metadata = metadata


def test_missing_teacher_identity_metadata_is_filled_from_exact_response_ids():
    module = _load_module()
    batch = _Batch(metadata={"sentinel": "keep"})
    generator_output = {"response_ids": [[1, 2, 3], [7, 8]]}

    result = module._ensure_teacher_target_identity_metadata(batch, generator_output)

    assert result == [[1, 2, 3], [7, 8]]
    assert batch.metadata["teacher_target_response_ids"] == [[1, 2, 3], [7, 8]]
    assert batch.metadata["sentinel"] == "keep"
    assert generator_output == {"response_ids": [[1, 2, 3], [7, 8]]}


def test_matching_existing_teacher_identity_metadata_is_preserved_canonically():
    module = _load_module()
    batch = _Batch(metadata={"teacher_target_response_ids": [(1, 2), (3,)]})
    generator_output = {"response_ids": [[1, 2], [3]]}

    result = module._ensure_teacher_target_identity_metadata(batch, generator_output)

    assert result == [[1, 2], [3]]
    assert batch.metadata["teacher_target_response_ids"] == [[1, 2], [3]]


def test_real_teacher_identity_mismatch_still_fails_closed():
    module = _load_module()
    batch = _Batch(metadata={"teacher_target_response_ids": [[1, 9]]})
    generator_output = {"response_ids": [[1, 2]]}

    with pytest.raises(ValueError, match="teacher target IDs differ from student response IDs"):
        module._ensure_teacher_target_identity_metadata(batch, generator_output)
