from __future__ import annotations

import asyncio
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import types
import urllib.request
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from terminal_rlsd import TermiGenSkyRLEnv, sha256_json
import terminal_rlsd.interaction_recorder as recorder_module
from terminal_rlsd.interaction_recorder import InteractionRecorderWriteError


SKYRL_COMMIT = "fc591709e31e215c0147db748cb03208bb1c9e8b"
SKYRL_PATH = "skyrl-train/skyrl_train/generators/skyrl_gym_generator.py"
SKYRL_URL = (
    "https://raw.githubusercontent.com/NovaSky-AI/SkyRL/"
    f"{SKYRL_COMMIT}/{SKYRL_PATH}"
)
SKYRL_SHA256 = "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b"
PATCH_PATH = (
    Path(__file__).resolve().parents[1]
    / "patches"
    / "skyrl_fc591709_task105_generator_completion.patch"
)
FINALIZER_PATCH_PATH = (
    Path(__file__).resolve().parents[1]
    / "patches"
    / "skyrl_fc591709_task105_result_finalizer.patch"
)
TASK104_PATCH_PATH = (
    Path(__file__).resolve().parents[1]
    / "patches"
    / "skyrl_fc591709_task104_interaction_recorder.patch"
)


def _load_patched_upstream(tmp_path: Path):
    """Fetch the exact pinned upstream file, verify it, apply Task105 patch."""

    local_pinned_source = os.environ.get("TASK105_PINNED_SKYRL_SOURCE")
    if local_pinned_source:
        source = Path(local_pinned_source).read_bytes()
    else:
        request = urllib.request.Request(SKYRL_URL, headers={"User-Agent": "Task105-CPU-test"})
        with urllib.request.urlopen(request, timeout=30) as response:
            source = response.read()
    actual_sha = hashlib.sha256(source).hexdigest()
    if actual_sha != SKYRL_SHA256:
        raise AssertionError(f"pinned SkyRL source SHA mismatch: {actual_sha}")

    root = tmp_path / "skyrl-checkout"
    source_path = root / SKYRL_PATH
    source_path.parent.mkdir(parents=True)
    source_path.write_bytes(source)
    subprocess.run(["git", "init", "--quiet"], cwd=root, check=True)
    subprocess.run(["git", "apply", "--check", str(TASK104_PATCH_PATH)], cwd=root, check=True)
    subprocess.run(["git", "apply", str(TASK104_PATCH_PATH)], cwd=root, check=True)
    subprocess.run(["git", "apply", "--check", str(PATCH_PATH)], cwd=root, check=True)
    subprocess.run(["git", "apply", str(PATCH_PATH)], cwd=root, check=True)
    subprocess.run(["git", "apply", "--check", str(FINALIZER_PATCH_PATH)], cwd=root, check=True)
    subprocess.run(["git", "apply", str(FINALIZER_PATCH_PATH)], cwd=root, check=True)
    return source_path


@pytest.fixture(scope="session")
def patched_skyrl_source(tmp_path_factory):
    return _load_patched_upstream(tmp_path_factory.mktemp("task105-pinned-skyrl"))


def _module(name: str, *, package: bool = False) -> types.ModuleType:
    module = types.ModuleType(name)
    if package:
        module.__path__ = []  # type: ignore[attr-defined]
    return module


class _Config(dict):
    def __init__(self, values=None, **kwargs):
        merged = dict(values or {})
        merged.update(kwargs)
        super().__init__(merged)
        self.__dict__.update(merged)


class _InferenceEngineInput:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def _install_skyrl_import_stubs(monkeypatch, env_factory):
    """Satisfy pinned module imports without Ray, CUDA, model or SkyRL install."""

    gym = _module("skyrl_gym", package=True)
    gym.make = env_factory
    gym_envs = _module("skyrl_gym.envs", package=True)
    gym_base = _module("skyrl_gym.envs.base_text_env")
    gym_base.BaseTextEnvStepOutput = dict
    gym.envs = gym_envs
    gym_envs.base_text_env = gym_base

    skyrl_train = _module("skyrl_train", package=True)
    generators = _module("skyrl_train.generators", package=True)
    generator_base = _module("skyrl_train.generators.base")
    generator_base.GeneratorInterface = type("GeneratorInterface", (), {})
    generator_base.GeneratorInput = dict
    generator_base.GeneratorOutput = dict
    generators.base = generator_base

    inference_engines = _module("skyrl_train.inference_engines", package=True)
    inference_client = _module("skyrl_train.inference_engines.inference_engine_client")
    inference_client.InferenceEngineClient = type("InferenceEngineClient", (), {})
    inference_base = _module("skyrl_train.inference_engines.base")
    inference_base.InferenceEngineInput = _InferenceEngineInput
    inference_base.ConversationType = list
    inference_engines.inference_engine_client = inference_client
    inference_engines.base = inference_base

    utils = _module("skyrl_train.generators.utils")
    utils.get_custom_chat_template = lambda model_name: (
        "qwen3-task105-template" if "qwen3" in str(model_name).casefold() else None
    )
    utils.get_generation_prompt_ids = lambda tokenizer: [9001]

    omegaconf = _module("omegaconf")
    omegaconf.DictConfig = _Config
    gym_base_package = _module("skyrl_gym.envs.base_text_env", package=False)

    numpy = _module("numpy")
    tqdm_package = _module("tqdm", package=True)
    tqdm_asyncio = _module("tqdm.asyncio")
    tqdm_asyncio.tqdm = SimpleNamespace(gather=None)
    tqdm_package.asyncio = tqdm_asyncio

    module_map = {
        "skyrl_gym": gym,
        "skyrl_gym.envs": gym_envs,
        "skyrl_gym.envs.base_text_env": gym_base_package,
        "skyrl_train": skyrl_train,
        "skyrl_train.generators": generators,
        "skyrl_train.generators.base": generator_base,
        "skyrl_train.generators.utils": utils,
        "skyrl_train.inference_engines": inference_engines,
        "skyrl_train.inference_engines.inference_engine_client": inference_client,
        "skyrl_train.inference_engines.base": inference_base,
        "omegaconf": omegaconf,
        "numpy": numpy,
        "tqdm": tqdm_package,
        "tqdm.asyncio": tqdm_asyncio,
    }
    # Correct the base-environment module before registering it.
    gym_base_package.BaseTextEnvStepOutput = dict
    gym.envs = gym_envs
    gym_envs.base_text_env = gym_base_package
    skyrl_train.generators = generators
    skyrl_train.inference_engines = inference_engines
    inference_engines.base = inference_base
    inference_engines.inference_engine_client = inference_client
    for name, module in module_map.items():
        monkeypatch.setitem(sys.modules, name, module)


def _import_patched_generator(source_path: Path, monkeypatch, env_factory):
    _install_skyrl_import_stubs(monkeypatch, env_factory)
    module_name = f"task105_pinned_skyrl_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(module_name, source_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, module_name, module)
    spec.loader.exec_module(module)
    return module.SkyRLGymGenerator


def _identity(task_id: str = "task105-synthetic") -> dict[str, Any]:
    return {
        "run_id": "task105-cpu-integration",
        "task_id": task_id,
        "seed": 17,
        "slot_id": 2,
        "environment": {
            "env_class": "task105_synthetic_termigen",
            "sif_sha256": "1" * 64,
            "verifier_sha256": "2" * 64,
        },
        "code": {
            "source_commit": "task105-synthetic-source",
            "source_sha256": "3" * 64,
            "parser_source": "synthetic-terminal-parser",
            "parser_sha256": "4" * 64,
        },
    }


class _SyntheticVerification:
    reward = 1.0
    observation = "synthetic verifier result: pass"

    def to_dict(self):
        return {
            "reward": self.reward,
            "observation": self.observation,
            "returncode": 0,
        }


class _SyntheticAdapter:
    evidence_origin = "synthetic_fixture"

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.active = False
        self.commands = []
        self.agent_timeout_s = None
        self.verifier_timeout_s = None

    def reset(self):
        self.active = True

    def step(self, command, timeout_s=None):
        self.commands.append(command)
        return SimpleNamespace(
            observation=f"stdout: {command}\nsynthetic observation",
            stdout=f"stdout: {command}",
            stderr="synthetic warning",
            returncode=7,
            timed_out=False,
        )

    def verify(self, timeout_s=None):
        return _SyntheticVerification()

    def close(self):
        self.active = False


class _ControlledTokenizer:
    eos_token = "<eos>"
    eos_token_id = 2

    def __init__(self, *, fail_final_masks: bool = False):
        self.fail_final_masks = fail_final_masks
        self.final_mask_call_seen = False

    @staticmethod
    def _serialize(messages):
        return "".join(f"<{item['role']}>{item['content']}" for item in messages)

    @staticmethod
    def encode(text, add_special_tokens=False):
        return [10 + ord(char) for char in text]

    def apply_chat_template(self, messages, *, tokenize, return_dict=False, **kwargs):
        if return_dict:
            self.final_mask_call_seen = True
            if self.fail_final_masks:
                raise RuntimeError("synthetic tokenizer finalization failure")
            ids = self.encode(self._serialize(messages))
            return {"input_ids": ids, "assistant_masks": [1] * len(ids)}
        serialized = self._serialize(messages)
        if tokenize:
            return self.encode(serialized)
        return serialized


class _FakeInferenceClient:
    def __init__(self, responses=None, *, fail_first: bool = False):
        self.responses = list(responses or [])
        self.fail_first = fail_first
        self.requests = []

    async def generate(self, engine_input):
        if hasattr(engine_input, "prompts"):
            request = {
                "prompts": copy.deepcopy(engine_input.prompts),
                "trajectory_ids": copy.deepcopy(engine_input.trajectory_ids),
                "sampling_params": copy.deepcopy(engine_input.sampling_params),
            }
        else:
            request = {
                "prompt_token_ids": copy.deepcopy(engine_input.prompt_token_ids),
                "trajectory_ids": copy.deepcopy(engine_input.trajectory_ids),
                "sampling_params": copy.deepcopy(engine_input.sampling_params),
            }
        self.requests.append(request)
        if self.fail_first and len(self.requests) == 1:
            raise RuntimeError("synthetic inference failure")
        response = self.responses.pop(0)
        return {"responses": [response], "stop_reasons": ["stop"]}


class _ReceiptVerifier:
    @staticmethod
    def events(path: Path):
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    @staticmethod
    def assert_chain(events):
        previous = None
        for index, item in enumerate(events):
            assert item["event_index"] == index
            assert item["previous_event_sha256"] == previous
            digest = item.pop("event_sha256")
            encoded = json.dumps(
                item, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            assert hashlib.sha256(encoded).hexdigest() == digest
            item["event_sha256"] = digest
            previous = digest


def _make_runtime(
    *, tmp_path, monkeypatch, patched_skyrl_source, mode="conversation", responses=None,
    tokenizer=None, fail_inference=False, extra_extras=None,
):
    task_id = "task105-synthetic"
    receipt_root = tmp_path / "receipts"
    info = {
        "task_id": task_id,
        "task_instruction": "inspect and verify the synthetic fixture",
        "sif_path": str(tmp_path / "synthetic.sif"),
        "tests_path": str(tmp_path / "tests"),
        "runtime_root": str(tmp_path / "runtime"),
        "apptainer_path": str(tmp_path / "not-executed-apptainer"),
        "source_commit": "task105-synthetic-source",
    }
    env_extras = {
        "extra_info": info,
        "interaction_evidence": {"directory": str(receipt_root), "identity": _identity(task_id)},
    }
    if extra_extras:
        env_extras.update(extra_extras)

    environments = []

    def make_env(env_class, *, env_config, extras):
        assert env_class == "task105_synthetic_termigen"
        env = TermiGenSkyRLEnv(extras=extras, adapter_factory=_SyntheticAdapter)
        environments.append(env)
        return env

    generator_class = _import_patched_generator(patched_skyrl_source, monkeypatch, make_env)
    tokenizer = tokenizer or _ControlledTokenizer()
    client = _FakeInferenceClient(
        responses or [
            "<think>inspect</think><command>printf task105</command>",
            "<action>done</action>",
        ],
        fail_first=fail_inference,
    )
    generator_cfg = _Config(
        max_turns=4,
        batched=False,
        use_conversation_multi_turn=(mode == "conversation"),
        sampling_params=SimpleNamespace(max_generate_length=512),
        max_input_length=4096,
        zero_reward_on_non_stop=False,
    )
    gym_cfg = _Config(max_env_workers=0)
    generator = generator_class(
        generator_cfg,
        gym_cfg,
        client,
        tokenizer,
        model_name="qwen3-task105-fixture",
    )
    prompt = [{"role": "system", "content": "synthetic system prompt"}]
    return generator, client, tokenizer, environments, env_extras, prompt


def _receipt_path(root: Path, trajectory_id: str) -> Path:
    return root / f"episode_{trajectory_id}.jsonl"


def test_real_pinned_agent_loop_conversation_path_persists_exact_next_observation(
    tmp_path, monkeypatch, patched_skyrl_source
):
    generator, client, _, environments, extras, prompt = _make_runtime(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        patched_skyrl_source=patched_skyrl_source,
    )

    result = asyncio.run(
        generator.agent_loop(
            prompt,
            "task105_synthetic_termigen",
            extras,
            max_tokens=512,
            max_input_length=4096,
            sampling_params={"temperature": 0.7},
        )
    )

    response_ids, reward, stop_reason, loss_mask, prompt_ids = result
    assert reward == 1.0 and stop_reason == "stop"
    assert len(client.requests) == 2
    trajectory_id = client.requests[0]["trajectory_ids"][0]
    events = _ReceiptVerifier.events(_receipt_path(tmp_path / "receipts", trajectory_id))
    _ReceiptVerifier.assert_chain(events)
    feedback = next(item["payload"] for item in events if item["event_type"] == "generator_feedback")
    tool = next(item["payload"] for item in events if item["event_type"] == "tool_feedback")
    next_prompt = client.requests[1]["prompts"][0][-1:]
    assert feedback["observation"] == next_prompt
    assert tool["next_observation"]["value"] == next_prompt
    assert feedback["observation_sha256"] == sha256_json(next_prompt)
    request_events = [item["payload"] for item in events if item["event_type"] == "model_input"]
    assert request_events[1]["model_input"] == client.requests[1]
    completed = events[-1]
    assert completed["event_type"] == "generator_result_completed"
    summary = completed["payload"]["generation_result"]
    assert summary["response_ids_count"] == len(response_ids)
    assert summary["response_ids_sha256"] == sha256_json(response_ids)
    assert summary["loss_mask_count"] == len(loss_mask)
    assert summary["loss_mask_sha256"] == sha256_json(loss_mask)
    assert summary["prompt_ids_count"] == len(prompt_ids)
    assert summary["prompt_ids_sha256"] == sha256_json(prompt_ids)
    assert completed["payload"]["environment_done"]["value"] is True
    assert environments[0]._verification_called is True


def test_real_pinned_agent_loop_token_id_path_records_observation_used_in_next_input(
    tmp_path, monkeypatch, patched_skyrl_source
):
    generator, client, tokenizer, environments, extras, prompt = _make_runtime(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        patched_skyrl_source=patched_skyrl_source,
        mode="token_ids",
    )

    result = asyncio.run(
        generator.agent_loop(
            prompt,
            "task105_synthetic_termigen",
            extras,
            max_tokens=512,
            max_input_length=4096,
            sampling_params={"temperature": 0.2},
        )
    )
    response_ids, reward, stop_reason, loss_mask, prompt_ids = result
    assert reward == 1.0 and stop_reason == "stop"
    assert len(client.requests) == 2
    trajectory_id = client.requests[0]["trajectory_ids"][0]
    events = _ReceiptVerifier.events(_receipt_path(tmp_path / "receipts", trajectory_id))
    _ReceiptVerifier.assert_chain(events)
    first_feedback = next(
        item["payload"] for item in events
        if item["event_type"] == "tool_feedback" and item["payload"]["turn_index"] == 0
    )
    observation = first_feedback["next_observation"]["value"][0]["content"]
    postprocessed_action = environments[0].turn_records[0]["postprocessed_action"]
    expected_next_ids = (
        client.requests[0]["prompt_token_ids"][0]
        + tokenizer.encode(postprocessed_action, add_special_tokens=False)
        + tokenizer.encode(observation, add_special_tokens=False)
    )
    actual_next_ids = client.requests[1]["prompt_token_ids"][0]
    first_difference = next(
        (
            index
            for index, (actual, expected) in enumerate(zip(actual_next_ids, expected_next_ids))
            if actual != expected
        ),
        min(len(actual_next_ids), len(expected_next_ids)),
    )
    assert actual_next_ids == expected_next_ids, (
        f"next token input differs at {first_difference}; "
        f"actual_len={len(actual_next_ids)} expected_len={len(expected_next_ids)}; "
        f"actual_tail={actual_next_ids[max(0, first_difference - 8):first_difference + 16]} "
        f"expected_tail={expected_next_ids[max(0, first_difference - 8):first_difference + 16]}"
    )
    second_request = next(
        item["payload"]["model_input"] for item in events
        if item["event_type"] == "model_input" and item["payload"]["turn_index"] == 1
    )
    assert second_request == client.requests[1]
    completed = events[-1]
    summary = completed["payload"]["generation_result"]
    assert summary["response_ids_sha256"] == sha256_json(response_ids)
    assert summary["loss_mask_sha256"] == sha256_json(loss_mask)
    assert summary["prompt_ids_sha256"] == sha256_json(prompt_ids)


def test_length_stop_is_a_returned_result_not_a_verified_success(
    tmp_path, monkeypatch, patched_skyrl_source
):
    generator, client, tokenizer, environments, extras, prompt = _make_runtime(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        patched_skyrl_source=patched_skyrl_source,
        mode="token_ids",
        responses=["<think>inspect</think><command>printf task105</command>"],
    )
    task_messages = prompt + [{"role": "user", "content": "inspect and verify the synthetic fixture"}]
    initial_len = len(tokenizer.apply_chat_template(task_messages, tokenize=True, add_generation_prompt=True))

    result = asyncio.run(
        generator.agent_loop(
            prompt,
            "task105_synthetic_termigen",
            extras,
            max_tokens=512,
            max_input_length=initial_len + 1,
            sampling_params={"temperature": 0.7},
        )
    )
    response_ids, reward, stop_reason, loss_mask, prompt_ids = result
    assert stop_reason == "length"
    assert len(client.requests) == 1
    trajectory_id = client.requests[0]["trajectory_ids"][0]
    events = _ReceiptVerifier.events(_receipt_path(tmp_path / "receipts", trajectory_id))
    completion = events[-1]
    assert completion["event_type"] == "generator_result_completed"
    assert completion["payload"]["termination_reason"] == "length"
    assert completion["payload"]["environment_done"]["value"] is False
    result_summary = completion["payload"]["generation_result"]
    assert result_summary["response_ids_count"] == len(response_ids)
    assert result_summary["loss_mask_count"] == len(loss_mask)
    assert result_summary["prompt_ids_count"] == len(prompt_ids)
    assert environments[0]._verification_called is False
    assert reward == 0.0


def test_final_tokenizer_exception_leaves_explicit_incomplete_receipt(
    tmp_path, monkeypatch, patched_skyrl_source
):
    tokenizer = _ControlledTokenizer(fail_final_masks=True)
    generator, client, _, _, extras, prompt = _make_runtime(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        patched_skyrl_source=patched_skyrl_source,
        tokenizer=tokenizer,
    )
    with pytest.raises(RuntimeError, match="synthetic tokenizer finalization failure"):
        asyncio.run(
            generator.agent_loop(
                prompt,
                "task105_synthetic_termigen",
                extras,
                max_tokens=512,
                max_input_length=4096,
                sampling_params={"temperature": 0.7},
            )
        )
    assert tokenizer.final_mask_call_seen
    assert len(client.requests) == 2
    trajectory_id = client.requests[0]["trajectory_ids"][0]
    events = _ReceiptVerifier.events(_receipt_path(tmp_path / "receipts", trajectory_id))
    _ReceiptVerifier.assert_chain(events)
    assert events[-1]["event_type"] == "generator_result_aborted"
    assert events[-1]["payload"] == {
        "stage": "result_finalization",
        "error_type": "RuntimeError",
    }
    assert not any(item["event_type"] == "generator_result_completed" for item in events)


def test_inference_exception_is_recorded_as_aborted_not_completed(
    tmp_path, monkeypatch, patched_skyrl_source
):
    generator, client, _, _, extras, prompt = _make_runtime(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        patched_skyrl_source=patched_skyrl_source,
        fail_inference=True,
    )
    with pytest.raises(RuntimeError, match="synthetic inference failure"):
        asyncio.run(
            generator.agent_loop(
                prompt,
                "task105_synthetic_termigen",
                extras,
                max_tokens=512,
                max_input_length=4096,
                sampling_params={"temperature": 0.7},
            )
        )
    assert len(client.requests) == 1
    trajectory_id = client.requests[0]["trajectory_ids"][0]
    events = _ReceiptVerifier.events(_receipt_path(tmp_path / "receipts", trajectory_id))
    assert events[-1]["event_type"] == "generator_result_aborted"
    assert events[-1]["payload"]["stage"] == "inference"
    assert not any(item["event_type"] == "generator_result_completed" for item in events)


def test_environment_step_exception_is_recorded_as_aborted_not_completed(
    tmp_path, monkeypatch, patched_skyrl_source
):
    generator, client, _, _, extras, prompt = _make_runtime(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        patched_skyrl_source=patched_skyrl_source,
    )

    def fail_environment_step(self, model_output):
        raise RuntimeError("synthetic environment-step failure")

    monkeypatch.setattr(TermiGenSkyRLEnv, "step", fail_environment_step)
    with pytest.raises(RuntimeError, match="synthetic environment-step failure"):
        asyncio.run(
            generator.agent_loop(
                prompt,
                "task105_synthetic_termigen",
                extras,
                max_tokens=512,
                max_input_length=4096,
                sampling_params={"temperature": 0.7},
            )
        )
    assert len(client.requests) == 1
    trajectory_id = client.requests[0]["trajectory_ids"][0]
    events = _ReceiptVerifier.events(_receipt_path(tmp_path / "receipts", trajectory_id))
    assert events[-1]["event_type"] == "generator_result_aborted"
    assert events[-1]["payload"] == {
        "stage": "environment_step",
        "error_type": "RuntimeError",
    }
    assert not any(item["event_type"] == "generator_result_completed" for item in events)


def test_failed_feedback_persistence_prevents_second_real_generator_request(
    tmp_path, monkeypatch, patched_skyrl_source
):
    generator, client, _, _, extras, prompt = _make_runtime(
        tmp_path=tmp_path,
        monkeypatch=monkeypatch,
        patched_skyrl_source=patched_skyrl_source,
    )
    real_write = os.write
    write_count = 0

    def fail_generator_feedback(fd, data):
        nonlocal write_count
        write_count += 1
        if write_count == 5:  # started, model input, action, tool feedback, generator feedback
            raise OSError(28, "synthetic disk full")
        return real_write(fd, data)

    monkeypatch.setattr(recorder_module.os, "write", fail_generator_feedback)
    with pytest.raises(InteractionRecorderWriteError, match="could not durably append"):
        asyncio.run(
            generator.agent_loop(
                prompt,
                "task105_synthetic_termigen",
                extras,
                max_tokens=512,
                max_input_length=4096,
                sampling_params={"temperature": 0.7},
            )
        )
    assert write_count == 5
    assert len(client.requests) == 1
    trajectory_id = client.requests[0]["trajectory_ids"][0]
    events = _ReceiptVerifier.events(_receipt_path(tmp_path / "receipts", trajectory_id))
    _ReceiptVerifier.assert_chain(events)
    assert events[-1]["event_type"] == "tool_feedback"
    assert not any(item["event_type"] == "generator_result_completed" for item in events)
