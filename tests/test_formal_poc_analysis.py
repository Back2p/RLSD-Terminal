import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))

from scripts.analyze_formal_poc import (  # noqa: E402
    analyze,
    paired_hierarchical_bootstrap,
    reward_auc,
    task_averaged_success,
)
from scripts.check_formal_config_equivalence import compare  # noqa: E402
from scripts.generate_formal_schedule import build_schedule  # noqa: E402


def mock_payload():
    runs = []
    for seed in (11, 23, 37, 53, 71):
        for method, offset in (("baseline", 0), ("rlsd", 1)):
            runs.append(
                {
                    "method": method,
                    "seed": seed,
                    "heldout_tasks": {
                        "easy": {"successes": 4 + offset, "trials": 8},
                        "hard": {"successes": 2 + offset, "trials": 8},
                    },
                    "training_updates": [
                        {"step": 1, "reward": 0.0},
                        {"step": 2, "reward": 1.0},
                    ],
                    "wall_clock_s": 10 + offset,
                }
            )
    return {"runs": runs}


def test_task_average_and_auc():
    assert task_averaged_success({"a": {"successes": 2, "trials": 4}, "b": 1.0}) == pytest.approx(0.75)
    assert reward_auc([{"step": 1, "reward": 0}, {"step": 2, "reward": 1}]) == pytest.approx(0.5)


def test_hierarchical_bootstrap_is_finite_and_reproducible():
    differences = {11: {"a": 0.1, "b": 0.2}, 23: {"a": 0.0, "b": 0.1}}
    first = paired_hierarchical_bootstrap(differences, iterations=500, seed=7)
    second = paired_hierarchical_bootstrap(differences, iterations=500, seed=7)
    assert first == second
    assert first[0] <= first[1]


def test_analysis_emits_five_scores_and_required_summaries():
    result = analyze(mock_payload(), iterations=500, bootstrap_seed=7)
    assert len(result["baseline_primary_scores"]) == 5
    assert len(result["rlsd_primary_scores"]) == 5
    assert len(result["paired_differences"]) == 5
    assert "heldout_task_level_differences" in result
    assert "training_reward_auc" in result
    assert "wall_clock_seconds" in result


def test_config_equivalence_allowlist():
    baseline = {
        "model": "qwen3-8b",
        "trainer": {
            "run_name": "baseline",
            "terminal_rlsd": {"enabled": False, "evidence_dir": ""},
        },
    }
    rlsd = {
        "model": "qwen3-8b",
        "trainer": {
            "run_name": "rlsd",
            "terminal_rlsd": {"enabled": True, "evidence_dir": "/audit/rlsd"},
        },
    }
    assert set(compare(baseline, rlsd)) == {
        "trainer.run_name",
        "trainer.terminal_rlsd.enabled",
        "trainer.terminal_rlsd.evidence_dir",
    }


def test_formal_schedule_is_balanced_and_seed_specific():
    task_ids = [f"task_{index}" for index in range(6)]
    payload = build_schedule(task_ids, [11, 23])
    assert payload["task_exposure_min_per_seed"] == 13
    for rows in payload["schedules"].values():
        assert len(rows) == 20
        counts = {task_id: 0 for task_id in task_ids}
        for row in rows:
            assert len(row["task_ids"]) == 4
            assert len(set(row["task_ids"])) == 4
            for task_id in row["task_ids"]:
                counts[task_id] += 1
        assert max(counts.values()) - min(counts.values()) <= 1
    assert payload["schedules"]["11"] != payload["schedules"]["23"]
