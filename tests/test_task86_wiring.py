from pathlib import Path
import hashlib
import json

import pytest

from terminal_rlsd.task86_wiring import (
    TASK86_ENV_ENTRY_POINT,
    TASK86_ENV_ID,
    assert_task86_prompt,
    bind_task86_ray_runtime_env,
    paired_rollout_seed,
    prepare_task86_env_extras,
    register_task86_environment,
    task86_sample_indices,
    task117_model_tree_identity,
)


def _expanded_extras():
    rows = []
    for task_id in ("task-a", "task-b", "task-c", "task-d"):
        for _ in range(4):
            rows.append({"extra_info": {"task_id": task_id, "schedule_update": 1}})
    return rows


def test_task86_expanded_batch_assigns_four_stable_slots_per_prompt():
    extras = _expanded_extras()
    assert task86_sample_indices(extras) == [0, 1, 2, 3] * 4
    assert task86_sample_indices(extras) == task86_sample_indices(extras)


def test_task86_sample_indices_rejects_incomplete_or_mixed_schedule_batches():
    with pytest.raises(ValueError, match="frozen rollout count"):
        task86_sample_indices(_expanded_extras()[:-1])
    mixed = _expanded_extras()
    mixed[-1]["extra_info"]["schedule_update"] = 2
    with pytest.raises(ValueError, match="exactly one schedule update"):
        task86_sample_indices(mixed)


def test_task86_rollout_seed_matches_pinned_formula_and_is_paired():
    expected = int.from_bytes(
        __import__("hashlib").sha256(
            b"formal-v23-monday-n36-rollout-v1|17|task-a|1|0|0"
        ).digest()[:8],
        "big",
    ) & 0x7FFFFFFF
    assert paired_rollout_seed(17, "task-a", 1, 0, 0) == expected
    assert paired_rollout_seed(17, "task-a", 1, 0, 1) != expected


def test_task86_runtime_extras_are_isolated_and_do_not_mutate_source(tmp_path: Path):
    source = {
        "extra_info": {
            "task_id": "task-a",
            "schedule_update": 2,
            "oracle_guideline": "privileged TRAIN-only teacher data",
        }
    }
    prepared, effective_seed = prepare_task86_env_extras(
        source,
        runtime_root=tmp_path / "baseline" / "runtime",
        seed=17,
        sample_index=3,
        max_turns=8,
    )
    info = prepared["extra_info"]
    assert info["runtime_root"].endswith("update_02/task-a/sample_04")
    assert info["rollout_slot"] == 4
    assert info["effective_seed"] == effective_seed
    assert info["journal_path"].endswith("terminal_env_journal.jsonl")
    assert "oracle_guideline" not in info
    assert prepared["max_turns"] == 8
    assert source["extra_info"]["oracle_guideline"] == "privileged TRAIN-only teacher data"
    assert "runtime_root" not in source["extra_info"]
    Path(info["runtime_root"]).mkdir(parents=True)
    with pytest.raises(FileExistsError):
        prepare_task86_env_extras(
            source,
            runtime_root=tmp_path / "baseline" / "runtime",
            seed=17,
            sample_index=3,
            max_turns=8,
        )


def test_task86_runtime_extras_rejects_source_runtime_path_and_wrong_horizon(tmp_path: Path):
    with pytest.raises(ValueError, match="must not provide"):
        prepare_task86_env_extras(
            {"extra_info": {"task_id": "task-a", "schedule_update": 1, "runtime_root": "/old"}},
            runtime_root=tmp_path / "runs",
            seed=17,
            sample_index=0,
            max_turns=8,
        )
    with pytest.raises(ValueError, match="requires H8"):
        prepare_task86_env_extras(
            {"extra_info": {"task_id": "task-a", "schedule_update": 1}},
            runtime_root=tmp_path / "runs",
            seed=17,
            sample_index=0,
            max_turns=4,
        )


def test_task86_registry_is_idempotent_and_rejects_collision():
    class Entry:
        entry_point = TASK86_ENV_ENTRY_POINT

    class Registry:
        entry = None

        def get(self, key):
            assert key == TASK86_ENV_ID
            return self.entry

    registry = Registry()
    calls = []

    def register(**kwargs):
        calls.append(kwargs)
        registry.entry = Entry()

    assert register_task86_environment(registry=registry, register=register) == TASK86_ENV_ENTRY_POINT
    assert calls == [{"id": TASK86_ENV_ID, "entry_point": TASK86_ENV_ENTRY_POINT}]
    register_task86_environment(registry=registry, register=register)
    assert len(calls) == 1
    registry.entry = type("Other", (), {"entry_point": "other:Env"})()
    with pytest.raises(RuntimeError, match="registry collision"):
        register_task86_environment(registry=registry, register=register)


def test_task86_student_prompt_must_match_frozen_system_and_task():
    prompt = [{"role": "system", "content": "H8 system"}, {"role": "user", "content": "task"}]
    assert_task86_prompt(prompt, "task", "H8 system")
    with pytest.raises(ValueError, match="frozen Task86"):
        assert_task86_prompt(prompt, "different task", "H8 system")


def test_task86_ray_runtime_env_propagates_exact_roots_and_rejects_conflicts():
    bound = bind_task86_ray_runtime_env(
        {"env_vars": {"EXISTING": "ok"}},
        {"PYTHONPATH": "/project/src:/n20", "PATH": "/usr/bin"},
    )
    assert bound["env_vars"] == {
        "EXISTING": "ok",
        "PYTHONPATH": "/project/src:/n20",
        "PATH": "/usr/bin",
    }
    with pytest.raises(ValueError, match="conflicts"):
        bind_task86_ray_runtime_env(
            {"env_vars": {"PYTHONPATH": "/wrong"}},
            {"PYTHONPATH": "/project/src:/n20"},
        )
    with pytest.raises(ValueError, match="working_dir"):
        bind_task86_ray_runtime_env({"working_dir": "."}, {"PYTHONPATH": "/project/src"})


def test_task117_tree_identity_hashes_files_without_model_loading(tmp_path: Path):
    (tmp_path / "b.bin").write_bytes(b"weights")
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    first = task117_model_tree_identity(tmp_path)
    second = task117_model_tree_identity(tmp_path)
    assert first == second
    assert first[:2] == (2, 9)
    rows = [
        {"path": "a.json", "size_bytes": 2, "sha256": hashlib.sha256(b"{}").hexdigest()},
        {"path": "b.bin", "size_bytes": 7, "sha256": hashlib.sha256(b"weights").hexdigest()},
    ]
    canonical = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    assert first[2] == hashlib.sha256(canonical).hexdigest()
