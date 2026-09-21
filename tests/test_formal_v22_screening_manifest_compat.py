from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path

import pytest

from formal_v22_endless_difficulty_screen import (
    FROZEN_MANIFEST_CANONICAL_SHA256,
    FROZEN_MANIFEST_SCHEMA,
    FROZEN_MANIFEST_STATUS,
    EXPECTED_TASKS,
    RAY_TMPDIR,
    ROLLOUTS_PER_TASK,
    SEED_BASE,
    build_dependency_relay_contract,
    build_instrumented_client,
    canonical_sha,
    effective_seed,
    normalize_and_validate_frozen_manifest,
)


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = Path(
    os.environ.get(
        "FORMAL_V22_FROZEN_MANIFEST",
        str(ROOT / "docs/evidence/formal_v22/endless_v22_difficulty_execution_manifest.json"),
    )
)


def frozen_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def test_exact_boundary_a_manifest_is_accepted_without_rewriting() -> None:
    before = hashlib.sha256(MANIFEST_PATH.read_bytes()).hexdigest()
    manifest = frozen_manifest()
    normalized, audit = normalize_and_validate_frozen_manifest(manifest)
    after = hashlib.sha256(MANIFEST_PATH.read_bytes()).hexdigest()

    assert manifest["schema_version"] == FROZEN_MANIFEST_SCHEMA
    assert manifest["status"] == FROZEN_MANIFEST_STATUS
    assert canonical_sha(manifest) == FROZEN_MANIFEST_CANONICAL_SHA256
    assert len(normalized["training_screen_tasks"]) == EXPECTED_TASKS
    assert len(manifest["rollout_keys"]) == EXPECTED_TASKS * ROLLOUTS_PER_TASK
    assert audit["normalized_in_memory_only"] is True
    assert before == after


def test_screening_tasks_and_rollout_keys_are_cross_checked() -> None:
    manifest = frozen_manifest()
    normalized, _ = normalize_and_validate_frozen_manifest(manifest)
    tasks = normalized["training_screen_tasks"]
    assert tasks[0]["sif"]["path"]
    assert effective_seed(1, 1) == SEED_BASE
    assert effective_seed(96, 8) == 42767


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m["rollout_keys"].pop(),
        lambda m: m["rollout_keys"].__setitem__(1, copy.deepcopy(m["rollout_keys"][0])),
        lambda m: m["rollout_keys"][0].__setitem__("effective_seed", 99999),
        lambda m: m["rollout_keys"][0].__setitem__("task_id", "tampered-task"),
        lambda m: m["rollout_keys"][0].__setitem__("sif_sha256", "0" * 64),
        lambda m: m["rollout_keys"][0].__setitem__("sif_server_path", "/tmp/tampered.sif"),
        lambda m: m["screening_tasks"][0].__setitem__("boundary_role", "blind_primary"),
        lambda m: m.__setitem__("status", "FORMAL_V22_SCREENING_WINDOW_FROZEN"),
        lambda m: m.__setitem__("schema_version", "wrong-schema"),
    ],
)
def test_manifest_integrity_mutations_fail_closed(mutate) -> None:
    manifest = frozen_manifest()
    mutate(manifest)
    with pytest.raises(RuntimeError):
        normalize_and_validate_frozen_manifest(manifest)


def test_old_training_screen_alias_is_not_required() -> None:
    manifest = frozen_manifest()
    assert "training_screen_tasks" not in manifest
    normalized, _ = normalize_and_validate_frozen_manifest(manifest)
    assert normalized["training_screen_tasks"] is manifest["screening_tasks"]


def test_screening_config_explicitly_restores_frozen_4096_budget() -> None:
    from formal_v22_endless_difficulty_screen import build_config

    cfg = build_config("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
    assert int(cfg.generator.max_input_length) == 36608
    assert int(cfg.generator.sampling_params.max_generate_length) == 4096


def test_project_ray_tmpdir_keeps_ray_unix_socket_under_limit() -> None:
    representative = RAY_TMPDIR + "/ray/session_2026-09-21_010000_123456_12345/sockets/plasma_store"
    assert len(representative) < 107


def test_screening_uses_instrumented_client_for_engine_metadata() -> None:
    class FakeClient:
        def __init__(self, engines):
            self.engines = engines

    class FakeStage0A:
        InstrumentedInferenceEngineClient = FakeClient

    engines = object()
    client = build_instrumented_client(engines, FakeStage0A)
    assert isinstance(client, FakeClient)
    assert client.engines is engines


def test_screening_reuses_project_owned_dependency_relay_contract(tmp_path: Path) -> None:
    relay = tmp_path / "relay"
    (relay / "root_local_bin").mkdir(parents=True)
    (relay / "root_local_bin" / "uv").write_text("uv", encoding="utf-8")
    (relay / "root_local_bin" / "uvx-real").write_text("uvx", encoding="utf-8")
    (relay / "root_local_bin" / "curl").write_text("curl", encoding="utf-8")
    (relay / "apt_archives").mkdir()
    (relay / "uv_cache").mkdir()
    contract = build_dependency_relay_contract(relay)
    assert contract["dependency_strategy"] == "project_owned_uv_relay_and_writable_apt_cache"
    assert contract["instance_binds"] == [
        f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
        f"{relay / 'apt_archives'}:/var/cache/apt/archives",
        f"{relay / 'uv_cache'}:/root/.cache/uv",
    ]
    assert contract["instance_environment"]["PATH"].startswith("/root/.local/bin:")
