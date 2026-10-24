from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.turn_credit_pilot_train import (
    TurnCreditTrainerMixin,
    _critic_output_token_budget,
    _record_critic_response,
)
from terminal_rlsd.hindsight_credit import (
    HindsightCreditConfig,
    estimate_hindsight_turn_credit,
    parse_hindsight_credit_response,
)
from terminal_rlsd.task86_turnwise import (
    VLLM_SAMPLED_TOKEN_SOURCE,
    make_turn_record,
    token_ids_sha256,
)


def _critic_json(scores=(-0.75, 0.75)):
    return json.dumps(
        [
            {"turn_index": index, "credit_score": score, "uncertainty": 0.2 + index * 0.1}
            for index, score in enumerate(scores)
        ],
        separators=(",", ":"),
    )


def test_valid_multiturn_response_is_hashed_and_transforms_into_turn_credit():
    raw = _critic_json()
    parsed = parse_hindsight_credit_response(raw, 2, HindsightCreditConfig())

    assert parsed["parse_status"] == "VALID"
    assert parsed["raw_response"] == raw
    assert parsed["response_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    assert [row["turn_index"] for row in parsed["records"]] == [0.0, 1.0]
    assert [row["uncertainty"] for row in parsed["records"]] == pytest.approx([0.2, 0.3])

    credits, diagnostics = estimate_hindsight_turn_credit(
        [1.0], {"rollout-1": parsed["records"]}, {"rollout-1": 2}, HindsightCreditConfig()
    )
    assert diagnostics["critic_valid_ratio"] == 1.0
    assert credits["rollout-1", 0] < 1.0
    assert credits["rollout-1", 1] > 1.0


@pytest.mark.parametrize(
    "raw",
    [
        '[{"turn_index":0,"credit_score":-0.5,"uncertainty":0.2}',
        'prefix [{"turn_index":0,"credit_score":-0.5,"uncertainty":0.2},'
        '{"turn_index":1,"credit_score":0.5,"uncertainty":0.3}]',
        '[{"turn_index":0,"credit_score":-0.5,"uncertainty":0.2},'
        '{"turn_index":0,"credit_score":0.5,"uncertainty":0.3}]',
        '[{"turn_index":0,"credit_score":-1.5,"uncertainty":0.2},'
        '{"turn_index":1,"credit_score":0.5,"uncertainty":0.3}]',
        '[{"turn_index":0,"credit_score":true,"uncertainty":0.2},'
        '{"turn_index":1,"credit_score":0.5,"uncertainty":0.3}]',
        '[{"turn_index":0,"credit_score":"-0.5","uncertainty":0.2},'
        '{"turn_index":1,"credit_score":0.5,"uncertainty":0.3}]',
        '[{"turn_index":0,"credit_score":-0.5,"uncertainty":0.2},'
        '{"turn_index":1,"credit_score":0.5,"uncertainty":1.2}]',
    ],
)
def test_truncated_or_malformed_responses_remain_invalid(raw):
    parsed = parse_hindsight_credit_response(raw, 2, HindsightCreditConfig())
    assert parsed["parse_status"] == "INVALID"
    assert parsed["records"] is None
    assert parsed["response_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    assert parsed["parse_error"]


def test_non_string_inference_response_is_not_coerced_into_valid_json():
    parsed = parse_hindsight_credit_response(
        [{"turn_index": 0, "credit_score": 0.0, "uncertainty": 0.0}],
        1,
        HindsightCreditConfig(),
    )
    assert parsed["parse_status"] == "INVALID"
    assert parsed["response_type"].endswith("list")
    assert parsed["raw_response"] is None
    assert parsed["records"] is None


@pytest.mark.parametrize("turn_count", range(1, 9))
def test_v8_output_budget_gives_each_trajectory_the_full_configured_cap(turn_count):
    assert _critic_output_token_budget(turn_count, 1024) == 1024
    assert _critic_output_token_budget(turn_count, 256) == 256


@pytest.mark.parametrize(
    ("turn_count", "configured_max_tokens"),
    [(0, 1024), (-1, 1024), (1, 0), (1, -1)],
)
def test_critic_output_budget_rejects_non_positive_inputs(turn_count, configured_max_tokens):
    with pytest.raises(ValueError):
        _critic_output_token_budget(turn_count, configured_max_tokens)


def test_production_response_recorder_persists_raw_output_before_fallback(tmp_path):
    path = tmp_path / "metrics" / "critic_response_diagnostics.jsonl"
    row = {"rollout_id": "rollout-0"}
    raw = "not-json"
    parsed = _record_critic_response(
        row,
        raw,
        expected_turn_count=2,
        config=HindsightCreditConfig(),
        requested_max_tokens=64,
        stop_reason="length",
        diagnostic_path=path,
        run_id="test-run",
        execution_commit="a" * 40,
    )

    record = json.loads(path.read_text().splitlines()[0])
    assert parsed["parse_status"] == "INVALID"
    assert row["critic_valid"] is False
    assert row["critic_records"] is None
    assert record["raw_response"] == raw
    assert record["stop_reason"] == "length"
    assert record["fallback_pending"] is True
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


class _Scalar:
    def __init__(self, value):
        self.value = value

    def item(self):
        return self.value


class _Row(list):
    def __getitem__(self, index):
        if isinstance(index, _Scalar):
            index = index.item()
        return _Scalar(super().__getitem__(index))


class _MaskIndices(list):
    def flatten(self):
        return self


class _MaskRow:
    def bool(self):
        return self

    def nonzero(self, as_tuple=False):
        assert as_tuple is False
        return _MaskIndices([_Scalar(0)])


class _MaskBatch:
    ndim = 2

    def __init__(self, size):
        self.shape = (size, 1)
        self._size = size

    def bool(self):
        return self

    def all(self):
        return True

    def __iter__(self):
        return iter([_MaskRow() for _ in range(self._size)])


class _AdvantageBatch:
    def __init__(self, values):
        self.shape = (len(values), 1)
        self._rows = [_Row([value]) for value in values]

    def __iter__(self):
        return iter(self._rows)


class _Config(dict):
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc


def _episode(index, *, critic_valid=True, critic_records=None, fallback_reason=None):
    rollout_id = f"rollout-{index}"
    task_id = f"task-{index % 4}"
    turns = []
    for turn_index in range(2):
        token_ids = [300 + index, 400 + turn_index]
        turn = make_turn_record(
            episode_id=rollout_id,
            task_id=task_id,
            turn_index=turn_index,
            sampling_prompt_messages=[
                {"role": "system", "content": "fixture"},
                {"role": "user", "content": f"task {index}, turn {turn_index}"},
            ],
            sampling_prompt_token_ids=[100 + index, 200 + turn_index],
            sampled_action_token_ids=token_ids,
            sampled_token_source=VLLM_SAMPLED_TOKEN_SOURCE,
            generated_action=f"<command>action-{turn_index}</command>",
            environment_action=f"action-{turn_index}",
            observations=[{"role": "user", "content": f"obs-{turn_index}"}],
            stop_reason="stop",
            step_reward=0.0,
            returncode=0,
        )
        teacher_prompt = [900 + index, 910 + turn_index]
        turn["teacher_prompt_token_ids"] = teacher_prompt
        turn["teacher_prompt_token_ids_sha256"] = token_ids_sha256(teacher_prompt)
        turn["teacher_target_response_ids"] = token_ids
        turns.append(turn)
    return {
        "rollout_id": rollout_id,
        "task_id": task_id,
        "group_id": "same-update-group",
        "reward": float(index % 2),
        "critic_valid": critic_valid,
        "critic_records": critic_records,
        "critic_fallback_reason": fallback_reason,
        "turns": turns,
    }


class _Trainer(TurnCreditTrainerMixin):
    def __init__(self, tmp_path):
        self.cfg = _Config(
            task86={
                "training_budget": {
                    "schema": "task160_c_training_budget_v1",
                    "run_id": "task117-rebuild-c-v7-seed17-five-updates",
                    "expected_rollouts_per_update": 16,
                },
                "execution_commit": "b" * 40,
            },
            turn_credit={"max_critic_invalid_ratio": 0.05},
            trainer=SimpleNamespace(
                turn_credit=SimpleNamespace(
                    provenance_path=str(tmp_path / "metrics" / "provenance.jsonl")
                )
            ),
        )
        self.all_metrics = {}


class _TrainingBatch(dict):
    def __init__(self, episodes, advantages):
        super().__init__(
            advantages=_AdvantageBatch(advantages),
            response_mask=_MaskBatch(len(episodes)),
        )
        self.metadata = {
            "turn_metadata": episodes,
            "episode_reward_carrier_schema": "task86_episode_reward_carrier_v1",
            "turn_credit_condition": "hierarchical",
        }


def _training_batch(episodes, advantages):
    return _TrainingBatch(episodes, advantages)


def test_production_turn_credit_path_records_all_scores_before_quality_gate(tmp_path):
    episodes = []
    response_path = tmp_path / "metrics" / "critic_response_diagnostics.jsonl"
    for index in range(16):
        score = -1.0 + (2.0 * index / 15.0)
        row = {"rollout_id": f"rollout-{index}"}
        raw = _critic_json((score, -score))
        parsed = _record_critic_response(
            row,
            raw,
            expected_turn_count=2,
            config=HindsightCreditConfig(),
            requested_max_tokens=64,
            stop_reason="stop",
            diagnostic_path=response_path,
            run_id="task117-rebuild-c-v7-seed17-five-updates",
            execution_commit="b" * 40,
        )
        episodes.append(
            _episode(
                index,
                critic_valid=True,
                critic_records=parsed["records"],
            )
        )

    batch = _training_batch(episodes, [1.0 if index % 2 else -1.0 for index in range(16)])
    trainer = _Trainer(tmp_path)
    _, diagnostics = trainer._apply_task86_turn_credit(batch)

    assert diagnostics["critic_invalid_ratio"] == 0.0
    assert diagnostics["nontrivial_turn_variation"] is True
    assert len(batch.metadata["turn_credit_records"]) == 16
    assert batch.metadata["turn_credit_records"][0][0]["critic_uncertainty"] == 0.2
    response_records = [json.loads(line) for line in response_path.read_text().splitlines()]
    credit_path = tmp_path / "metrics" / "turn_credit_diagnostics.jsonl"
    credit_record = json.loads(credit_path.read_text().splitlines()[0])
    assert len(response_records) == 16
    assert credit_record["quality_gate_status"] == "PASS"
    assert credit_record["episodes"][0]["turns"][0]["credit_score"] is not None
    assert credit_record["episodes"][0]["turns"][0]["turn_advantage"] != -1.0


def test_invalid_critic_uses_episode_fallback_and_is_durable_before_gate(tmp_path):
    episodes = []
    response_path = tmp_path / "metrics" / "critic_response_diagnostics.jsonl"
    for index in range(16):
        row = {"rollout_id": f"rollout-{index}"}
        if index == 0:
            parsed = _record_critic_response(
                row,
                '[{"turn_index":0,"credit_score":0.0,"uncertainty":0.1}',
                expected_turn_count=2,
                config=HindsightCreditConfig(),
                requested_max_tokens=64,
                stop_reason="length",
                diagnostic_path=response_path,
                run_id="task117-rebuild-c-v7-seed17-five-updates",
                execution_commit="b" * 40,
            )
            episodes.append(
                _episode(
                    index,
                    critic_valid=False,
                    critic_records=None,
                    fallback_reason=f"{parsed['parse_error_type']}:{parsed['parse_error']}",
                )
            )
        else:
            parsed = _record_critic_response(
                row,
                _critic_json((-0.5 + index / 20.0, 0.7)),
                expected_turn_count=2,
                config=HindsightCreditConfig(),
                requested_max_tokens=64,
                stop_reason="stop",
                diagnostic_path=response_path,
                run_id="task117-rebuild-c-v7-seed17-five-updates",
                execution_commit="b" * 40,
            )
            episodes.append(
                _episode(index, critic_valid=True, critic_records=parsed["records"])
            )

    batch = _training_batch(episodes, [1.0] * 16)
    trainer = _Trainer(tmp_path)
    with pytest.raises(RuntimeError, match="0.062500 > 0.050000"):
        trainer._apply_task86_turn_credit(batch)

    response_records = [json.loads(line) for line in response_path.read_text().splitlines()]
    credit_path = tmp_path / "metrics" / "turn_credit_diagnostics.jsonl"
    credit_record = json.loads(credit_path.read_text().splitlines()[0])
    assert response_records[0]["parse_status"] == "INVALID"
    assert response_records[0]["fallback_pending"] is True
    assert credit_record["quality_gate_status"] == "BLOCKED"
    assert credit_record["episodes"][0]["fallback_applied"] is True
    assert credit_record["episodes"][0]["turns"][0]["turn_advantage"] == 1.0
    assert credit_record["episodes"][0]["turns"][0]["credit_score"] is None

