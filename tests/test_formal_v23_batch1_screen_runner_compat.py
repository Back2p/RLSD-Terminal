from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
RUNNER = importlib.import_module("formal_v23_diversity_h8_screen")
B0_MANIFEST = ROOT / "docs/evidence/formal_v23/screening/batch_000_initial_96/formal_v23_h8_screen_execution_manifest.json"
B1_MANIFEST_DIR = ROOT / "docs/evidence/formal_v23/screening/batch_001_expansion/batch_001_pre_qwen/evidence/manifests"
B1_MANIFEST = B1_MANIFEST_DIR / "formal_v23_h8_batch1_screen_execution_manifest.json"


def test_batch0_frozen_manifest_remains_byte_and_semantically_unchanged() -> None:
    before = RUNNER.file_sha256(B0_MANIFEST)
    manifest = json.loads(B0_MANIFEST.read_text(encoding="utf-8"))
    normalized, audit = RUNNER.normalize_and_validate_frozen_manifest(manifest)
    assert audit["profile"] == "batch_000"
    assert audit["screen_rank_range"] == [1, 96]
    assert audit["rollout_key_count"] == 768
    assert len(normalized["training_screen_tasks"]) == 96
    assert RUNNER.file_sha256(B0_MANIFEST) == before


def test_batch1_frozen_manifest_accepts_only_its_exact_global_rank_key_lattice() -> None:
    before = RUNNER.file_sha256(B1_MANIFEST)
    manifest = json.loads(B1_MANIFEST.read_text(encoding="utf-8"))
    normalized, audit = RUNNER.normalize_and_validate_frozen_manifest(manifest)
    assert audit["profile"] == "batch_001"
    assert audit["screen_rank_range"] == [97, 128]
    assert audit["rollout_key_count"] == 256
    assert audit["seed_range"] == [70768, 71023]
    assert [task["screen_rank"] for task in normalized["training_screen_tasks"]] == list(range(97, 129))
    assert RUNNER.effective_seed(97, 1) == 70768
    assert RUNNER.effective_seed(128, 8) == 71023
    assert RUNNER.file_sha256(B1_MANIFEST) == before


def test_batch1_rejects_tampered_status_or_key_without_resampling() -> None:
    original = json.loads(B1_MANIFEST.read_text(encoding="utf-8"))
    for mutate in (
        lambda value: value.__setitem__("status", "FORMAL_V23_H8_SCREEN_FROZEN_MODEL_FREE_768_KEYS"),
        lambda value: value["rollout_keys"][0].__setitem__("effective_seed", 70000),
        lambda value: value["screening_tasks"].pop(),
    ):
        candidate = copy.deepcopy(original)
        mutate(candidate)
        with pytest.raises(RuntimeError):
            RUNNER.normalize_and_validate_frozen_manifest(candidate)


def test_batch1_source_preflight_requires_frozen_type_and_qualification_manifests(tmp_path: Path) -> None:
    manifest, _ = RUNNER.normalize_and_validate_frozen_manifest(
        json.loads(B1_MANIFEST.read_text(encoding="utf-8"))
    )
    source_path = B1_MANIFEST_DIR / "formal_v23_h8_batch1_source_resolution_manifest.json"
    with pytest.raises(RuntimeError, match="candidate-type manifest"):
        RUNNER.load_source_resolution_manifest(source_path, manifest)


def test_seed_formula_preserves_batch0_and_global_batch1_ranges() -> None:
    assert RUNNER.effective_seed(1, 1) == 70000
    assert RUNNER.effective_seed(96, 8) == 70767
    assert RUNNER.effective_seed(97, 1) == 70768
    assert RUNNER.effective_seed(128, 8) == 71023
    assert RUNNER.effective_seed(256, 8) == 72047
    with pytest.raises(ValueError):
        RUNNER.effective_seed(257, 1)
