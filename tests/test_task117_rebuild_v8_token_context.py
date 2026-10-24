from __future__ import annotations

import json

import pytest

from scripts.task117_rebuild_c_v8_launch import _token_context_summary


def _config(tmp_path, *, context_len=40960):
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text(
        json.dumps({"model_type": "qwen3", "max_position_embeddings": context_len}),
        encoding="utf-8",
    )
    model_path = str(model)
    return {
        "task86": {"model_path": model_path},
        "generator": {
            "max_input_length": 36608,
            "sampling_params": {"max_generate_length": 4096},
        },
        "trainer": {
            "max_prompt_length": 36608,
            "policy": {"model": {"path": model_path}},
        },
        "turn_credit": {
            "critic_max_output_tokens": 1024,
            "critic": {"max_input_length": 36608, "max_tokens_per_trajectory": 1024},
        },
    }


def test_v8_student_teacher_and_critic_budgets_fit_qwen3_context(tmp_path):
    summary = _token_context_summary(_config(tmp_path))

    assert summary["model_context_tokens"] == 40960
    assert summary["student_prompt_plus_action"] == 40704
    assert summary["teacher_prompt_plus_sampled_action"] == 40704
    assert summary["critic_prompt_plus_json_output"] == 37632


def test_v8_rejects_a_prompt_plus_output_budget_that_exceeds_context(tmp_path):
    with pytest.raises(ValueError, match="exceeds model context"):
        _token_context_summary(_config(tmp_path, context_len=37000))


def test_v8_rejects_misaligned_student_and_task86_model_paths(tmp_path):
    config = _config(tmp_path)
    other_model = tmp_path / "other-model"
    other_model.mkdir()
    (other_model / "config.json").write_text(
        json.dumps({"model_type": "qwen3", "max_position_embeddings": 40960}),
        encoding="utf-8",
    )
    config["task86"]["model_path"] = str(other_model)

    with pytest.raises(ValueError, match="model paths are not aligned"):
        _token_context_summary(config)
