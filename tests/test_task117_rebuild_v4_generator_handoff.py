from __future__ import annotations

import asyncio
from copy import deepcopy
from types import MethodType, SimpleNamespace

import pytest

from scripts.turn_credit_pilot_train import TurnCreditTrainerMixin, make_instrumented_generator
from terminal_rlsd.alignment import ORACLE_GUIDELINE_PREFIX
from terminal_rlsd.hindsight_credit import HindsightCreditConfig, parse_hindsight_credit
from terminal_rlsd.task159_vllm_capture import bind_captured_output_to_request
from terminal_rlsd.task86_turnwise import (
    TURN_RECORD_SCHEMA,
    VLLM_SAMPLED_TOKEN_SOURCE_V2,
    make_turn_record,
    pack_turnwise_examples,
    token_ids_sha256,
)
from terminal_rlsd.task86_wiring import TASK86_ENV_ID


TASK_IDS = ["task-a", "task-b", "task-c", "task-d"]


class _AttrMap(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class _Mask:
    def __init__(self, shape, value):
        self.shape = shape
        self.value = value

    def bool(self):
        return self

    def all(self):
        return self.value

    def any(self):
        return self.value


class _TrainingInput(dict):
    def __init__(self, batch_size):
        super().__init__(
            response_mask=_Mask((batch_size, 1), True),
            loss_mask=_Mask((batch_size, 1), False),
        )
        self.batch_size = batch_size
        self.metadata = {}


class _BaseGenerator:
    def __init__(self):
        self.generator_cfg = SimpleNamespace(
            sampling_params=SimpleNamespace(max_generate_length=64),
            max_input_length=512,
        )


class _BaseTrainer:
    def convert_to_training_input(self, generator_output, uids, teacher_prompts=None, oracle_guidelines=None):
        assert len(uids) == len(generator_output["turn_metadata"])
        assert teacher_prompts is None
        assert oracle_guidelines is None
        self.base_converter_called = True
        return _TrainingInput(len(uids))


class _TinyTokenizer:
    def apply_chat_template(self, messages, **kwargs):
        assert kwargs == {
            "add_generation_prompt": True,
            "add_special_tokens": False,
            "return_dict": True,
            "tokenize": True,
        }
        return {"input_ids": [101, 102, len(messages)]}


class _FixtureCriticLifecycle:
    async def score_hindsight_rows(self, rows):
        # Synthetic critic metadata tests transport only; this is not a real
        # Critic call or evidence about Task117-Rebuild-C v3 scores.
        for row in rows:
            row["critic_raw"] = (
                '[{"turn_index":0,"credit_score":-0.5,"uncertainty":0.1},'
                '{"turn_index":1,"credit_score":0.75,"uncertainty":0.2}]'
            )
            row["critic_records"] = parse_hindsight_credit(
                row["critic_raw"], 2, HindsightCreditConfig()
            )
            row["critic_valid"] = True
            row["critic_fallback_reason"] = None


def _v2_binding(prompt_ids, response_ids, generated_action):
    sampling_params = {"temperature": 0.0, "top_p": 1.0}
    captured = {
        "responses": [generated_action],
        "stop_reasons": ["stop"],
        "response_token_ids": [response_ids],
        "completion_finish_reasons": ["stop"],
        "completion_stop_reasons": [None],
        "completion_indices": [0],
        "completion_sources": ["vllm.outputs.CompletionOutput"],
        # Contract-shape fixture only: no inference engine/model was run.
        "vllm_versions": ["test-fixture-vllm-version"],
    }
    sealed = bind_captured_output_to_request(
        captured,
        request_prompt_token_ids=[prompt_ids],
        request_sampling_params=sampling_params,
    )
    return sealed["completion_text_bindings"][0]


def _episode_row(task_id, sample_index, *, row_schema=TURN_RECORD_SCHEMA):
    rollout_id = f"{task_id}-rollout-{sample_index}"
    prompt_ids = [100 + sample_index, 200]
    turns = []
    for turn_index, (prompt_row, action_text, environment_action) in enumerate(
        [
            (prompt_ids, "<command>echo ok</command>", "echo ok"),
            ([101 + sample_index, 201, 202], "<command>pwd</command>", "pwd"),
        ]
    ):
        action_ids = [300 + sample_index + turn_index, 400 + turn_index]
        turns.append(
            make_turn_record(
                episode_id=rollout_id,
                task_id=task_id,
                turn_index=turn_index,
                sampling_prompt_messages=[
                    {"role": "system", "content": "fixture system"},
                    {"role": "user", "content": f"fixture task {task_id}, turn {turn_index}"},
                ],
                sampling_prompt_token_ids=prompt_row,
                sampled_action_token_ids=action_ids,
                sampled_token_source=VLLM_SAMPLED_TOKEN_SOURCE_V2,
                generated_action=action_text,
                environment_action=environment_action,
                observations=[{"role": "user", "content": f"fixture observation {turn_index}"}],
                stop_reason="stop",
                step_reward=0.0,
                returncode=0,
                completion_text_binding=_v2_binding(prompt_row, action_ids, action_text),
            )
        )
    return {
        "task_id": task_id,
        "rollout_id": rollout_id,
        "group_id": task_id,
        "seed": 17,
        "schedule_update": 1,
        "sample_index": sample_index,
        "rollout_slot": sample_index,
        "rollout_sampling_seeds": [17000 + sample_index],
        "condition": "hierarchical",
        "reward": float(sample_index % 2),
        "initial_sampling_prompt_token_ids": prompt_ids,
        "response_ids": [2],
        "loss_mask": [0],
        "turns": turns,
        "sampled_action_token_id_sha256": [turn["sampled_action_token_ids_sha256"] for turn in turns],
        "sampled_action_token_counts": [len(turn["sampled_action_token_ids"]) for turn in turns],
        "stop_reason": "stop",
        "critic_raw": "synthetic fixture only",
        "critic_records": None,
        "critic_valid": None,
        "critic_fallback_reason": None,
        "turn_representation_schema": row_schema,
    }


def _generator_and_batch(*, bad_row_schema=None):
    task86_config = {
        "turn_representation_schema": TURN_RECORD_SCHEMA,
        "rollouts_per_prompt": 4,
        "ordered_task_ids_by_update": {"1": TASK_IDS},
    }
    generator_cls = make_instrumented_generator(
        _BaseGenerator,
        task86_config=task86_config,
    )
    generator = generator_cls(
        condition="hierarchical",
        seed=17,
        lifecycle_manager=_FixtureCriticLifecycle(),
        task86_config=task86_config,
    )
    prompts = [
        [{"role": "system", "content": "fixture system"}, {"role": "user", "content": task_id}]
        for task_id in TASK_IDS
        for _ in range(4)
    ]
    env_extras = [
        {"extra_info": {"task_id": task_id, "schedule_update": 1}}
        for task_id in TASK_IDS
        for _ in range(4)
    ]
    rows_seen = 0

    async def fixture_agent_loop(
        _self,
        prompt,
        _env_class,
        env_extra,
        _max_tokens,
        _max_input_length,
        sampling_params=None,
        sample_index=0,
    ):
        nonlocal rows_seen
        del prompt, sampling_params
        task_id = env_extra["extra_info"]["task_id"]
        schema = "wrong_schema" if rows_seen == bad_row_schema else TURN_RECORD_SCHEMA
        rows_seen += 1
        return _episode_row(task_id, sample_index, row_schema=schema)

    generator.agent_loop = MethodType(fixture_agent_loop, generator)
    batch = {
        "prompts": prompts,
        "env_classes": [TASK86_ENV_ID] * 16,
        "env_extras": env_extras,
    }
    return generator, batch


class _Trainer(TurnCreditTrainerMixin, _BaseTrainer):
    def __init__(self):
        self.cfg = _AttrMap(
            task86={"turn_representation_schema": TURN_RECORD_SCHEMA},
            turn_credit=SimpleNamespace(condition="hierarchical"),
            trainer=SimpleNamespace(seed=17),
        )
        self.tokenizer = _TinyTokenizer()
        self.base_converter_called = False


def _generated_output():
    generator, batch = _generator_and_batch()
    return asyncio.run(generator.generate(batch))


def test_v3_shaped_generator_output_converts_all_16_v2_turn_episodes():
    output = _generated_output()
    assert output["turn_representation_schema"] == TURN_RECORD_SCHEMA
    assert len(output["turn_metadata"]) == 16
    assert all(row["turn_representation_schema"] == TURN_RECORD_SCHEMA for row in output["turn_metadata"])
    assert all(row["critic_valid"] is True for row in output["turn_metadata"])

    trainer = _Trainer()
    training_input = trainer.convert_to_training_input(
        output,
        uids=[f"uid-{index}" for index in range(16)],
        oracle_guidelines=[f"TRAIN-only guideline for {row['task_id']}" for row in output["turn_metadata"]],
    )
    assert trainer.base_converter_called is True
    assert training_input.batch_size == 16
    assert training_input.metadata["turn_representation_schema"] == TURN_RECORD_SCHEMA
    assert len(training_input.metadata["turn_metadata"]) == 16
    assert all(
        row["turns"][0]["teacher_target_response_ids"] == row["turns"][0]["sampled_action_token_ids"]
        for row in training_input.metadata["turn_metadata"]
    )
    expected_guidelines = [
        f"TRAIN-only guideline for {item['task_id']}" for item in output["turn_metadata"]
    ]
    for row, guideline in zip(training_input.metadata["turn_metadata"], expected_guidelines):
        for turn in row["turns"]:
            assert turn["teacher_prompt_token_ids_sha256"] == token_ids_sha256(
                turn["teacher_prompt_token_ids"]
            )
            assert turn["teacher_target_response_ids"] == turn["sampled_action_token_ids"]
            student_text = "\n".join(message["content"] for message in turn["sampling_prompt_messages"])
            assert guideline not in student_text
            assert ORACLE_GUIDELINE_PREFIX not in student_text
            assert turn["teacher_prompt_token_ids"] != turn["sampling_prompt_token_ids"]
    assert all(
        [record["credit_score"] for record in row["critic_records"]] == [-0.5, 0.75]
        for row in training_input.metadata["turn_metadata"]
    )
    assert all(len(row["turns"]) == 2 for row in training_input.metadata["turn_metadata"])

    episodes = training_input.metadata["turn_metadata"]
    student_packed = pack_turnwise_examples(
        episodes, pad_token_id=0, dispatch_multiple=4
    )
    teacher_packed = pack_turnwise_examples(
        episodes,
        pad_token_id=0,
        prompt_field="teacher_prompt_token_ids",
        dispatch_multiple=4,
    )
    assert student_packed["valid_turn_count"] == teacher_packed["valid_turn_count"] == 32
    assert student_packed["episode_indices"] == teacher_packed["episode_indices"]
    assert student_packed["turn_indices"] == teacher_packed["turn_indices"]
    assert student_packed["response_ids"] == teacher_packed["response_ids"]
    assert [item["target_token_ids_sha256"] for item in student_packed["turn_identity_map"]] == [
        item["target_token_ids_sha256"] for item in teacher_packed["turn_identity_map"]
    ]


@pytest.mark.parametrize("fault", ["missing_top_level", "wrong_top_level", "wrong_episode", "mixed_episode"])
def test_trainer_rejects_missing_wrong_or_mixed_schema(fault):
    output = deepcopy(_generated_output())
    if fault == "missing_top_level":
        output.pop("turn_representation_schema")
    elif fault == "wrong_top_level":
        output["turn_representation_schema"] = "task86_sampled_turn_v0"
    elif fault == "wrong_episode":
        output["turn_metadata"][0].pop("turn_representation_schema")
    else:
        output["turn_metadata"][8]["turn_representation_schema"] = "task86_sampled_turn_v0"

    trainer = _Trainer()
    with pytest.raises(ValueError, match="schema"):
        trainer.convert_to_training_input(
            output,
            uids=[f"uid-{index}" for index in range(16)],
            oracle_guidelines=["TRAIN-only fixture guideline"] * 16,
        )
    assert trainer.base_converter_called is False


def test_generator_rejects_mixed_episode_schema_before_hindsight_scoring():
    generator, batch = _generator_and_batch(bad_row_schema=5)
    with pytest.raises(ValueError, match="Episode rows do not share"):
        asyncio.run(generator.generate(batch))


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("teacher_prompt_ids", "Teacher prompt token hash mismatch"),
        ("teacher_prompt_hash", "Teacher prompt token hash mismatch"),
        ("teacher_target", "Teacher context/target"),
    ],
)
def test_teacher_turn_packer_rejects_tampered_prompt_or_raw_target(fault, message):
    output = _generated_output()
    trainer = _Trainer()
    training_input = trainer.convert_to_training_input(
        output,
        uids=[f"uid-{index}" for index in range(16)],
        oracle_guidelines=["TRAIN-only fixture guideline"] * 16,
    )
    turn = training_input.metadata["turn_metadata"][0]["turns"][0]
    if fault == "teacher_prompt_ids":
        turn["teacher_prompt_token_ids"] = [999, *turn["teacher_prompt_token_ids"][1:]]
    elif fault == "teacher_prompt_hash":
        turn["teacher_prompt_token_ids_sha256"] = "0" * 64
    else:
        turn["teacher_target_response_ids"] = [999, *turn["teacher_target_response_ids"][1:]]

    with pytest.raises(ValueError, match=message):
        pack_turnwise_examples(
            training_input.metadata["turn_metadata"],
            pad_token_id=0,
            prompt_field="teacher_prompt_token_ids",
        )


def test_trainer_refuses_train_guideline_leak_into_student_sampling_prompt():
    output = _generated_output()
    guideline = "TRAIN-only fixture guideline"
    output["turn_metadata"][0]["turns"][0]["sampling_prompt_messages"].append(
        {"role": "user", "content": ORACLE_GUIDELINE_PREFIX + guideline}
    )

    with pytest.raises(ValueError, match="privileged TRAIN guideline"):
        _Trainer().convert_to_training_input(
            output,
            uids=[f"uid-{index}" for index in range(16)],
            oracle_guidelines=[guideline] * 16,
        )
