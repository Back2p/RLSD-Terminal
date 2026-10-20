from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import types

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/task106_real_env_smoke.py"
SPEC = importlib.util.spec_from_file_location("task106_real_env_smoke_under_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
task106 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(task106)


def _append(events, event_type, payload, run_id=task106.TASK106_RUN_ID):
    previous = events[-1]["event_sha256"] if events else None
    identity = {
        "run_id": run_id,
        "task_id": task106.TASK_ID,
        "seed": 17,
        "slot_id": 0,
        "trajectory_id": "task106-uuid",
        "environment": {"env_class": "test", "sif_sha256": "1" * 64,
                        "verifier_sha256": "2" * 64},
        "code": {"source_commit": "test", "source_sha256": "3" * 64,
                 "parser_source": "test", "parser_sha256": "4" * 64},
    }
    base = {
        "schema_version": 1,
        "event_index": len(events),
        "event_type": event_type,
        "recorded_at": "2026-10-20T00:00:00+00:00",
        "identity": identity,
        "previous_event_sha256": previous,
        "payload": payload,
    }
    events.append({**base, "event_sha256": hashlib.sha256(task106.canonical_json(base)).hexdigest()})


def _receipt(tmp_path, *, reward=0.0, with_command=False, break_observation=False,
             remove_completion=False, tamper_hash=False, run_id=None):
    run_id = run_id or task106.TASK106_RUN_ID
    def append(events, event_type, payload):
        _append(events, event_type, payload, run_id=run_id)
    events = []
    request0 = {"prompts": [[{"role": "user", "content": "frozen task"}]],
                "trajectory_ids": ["task106-uuid"], "sampling_params": {"temperature": 0.0}}
    request1 = {"prompts": [[{"role": "user", "content": "frozen task"},
                             {"role": "assistant", "content": "<command>ref</command>"},
                             {"role": "user", "content": "actual observation"}]],
                "trajectory_ids": ["task106-uuid"], "sampling_params": {"temperature": 0.0}}
    requests = [request0, request1] if with_command else [request0]
    append(events, "episode_started", {"identity": {"task_id": task106.TASK_ID}})
    for index, request in enumerate(requests):
        append(events, "model_input", {"turn_index": index, "input_kind": "conversation",
                                        "model_input": request,
                                        "model_input_sha256": task106.sha256_json(request)})
        if with_command and index == 0:
            append(events, "assistant_action", {"turn_index": 0, "raw_action": "<command>ref</command>",
                                                  "parser_result": {"action_type": "command",
                                                                    "command": "ref"}})
            observation = [{"role": "user", "content": "actual observation"}]
            stored = [{"role": "user", "content": "wrong observation"}] if break_observation else observation
            append(events, "tool_feedback", {
                "turn_index": 0,
                "tool_status": "EXECUTED",
                "command": {"status": "AVAILABLE", "value": "ref"},
                "stdout": {"status": "AVAILABLE", "value": "out"},
                "stderr": {"status": "AVAILABLE", "value": ""},
                "returncode": {"status": "AVAILABLE", "value": 0},
                "timed_out": {"status": "AVAILABLE", "value": False},
                "cwd": {"status": "NOT_CAPTURED", "value": None},
                "next_observation": {"status": "AVAILABLE", "value": stored},
                "next_observation_sha256": task106.sha256_json(stored),
            })
            append(events, "generator_feedback", {"turn_index": 0, "observation": observation,
                                                    "observation_sha256": task106.sha256_json(observation)})
        elif not with_command:
            append(events, "assistant_action", {"turn_index": 0, "raw_action": "<action>done</action>",
                                                  "parser_result": {"action_type": "done", "command": None}})
            observation = [{"role": "user", "content": "pristine verifier failed"}]
            append(events, "tool_feedback", {
                "turn_index": 0, "tool_status": "NOT_APPLICABLE",
                "next_observation": {"status": "AVAILABLE", "value": observation},
                "next_observation_sha256": task106.sha256_json(observation),
            })
            append(events, "generator_feedback", {"turn_index": 0, "observation": observation,
                                                    "observation_sha256": task106.sha256_json(observation)})
        else:
            append(events, "assistant_action", {"turn_index": 1, "raw_action": "<action>done</action>",
                                                  "parser_result": {"action_type": "done", "command": None}})
            observation = [{"role": "user", "content": "Verifier passed"}]
            append(events, "tool_feedback", {"turn_index": 1, "tool_status": "NOT_APPLICABLE",
                                               "next_observation": {"status": "AVAILABLE", "value": observation},
                                               "next_observation_sha256": task106.sha256_json(observation)})
            append(events, "generator_feedback", {"turn_index": 1, "observation": observation,
                                                    "observation_sha256": task106.sha256_json(observation)})
    append(events, "verifier_result", {"status": "COMPLETED", "evidence_origin": "TermiGenSifEnv.verify",
                                        "result": {"reward": {"status": "AVAILABLE", "value": reward}},
                                        "hidden_assertions": {"status": "NOT_EXPOSED", "value": None}})
    if not remove_completion:
        append(events, "generator_result_completed", {
            "termination_reason": "stop", "reward": {"status": "AVAILABLE", "value": reward},
            "environment_done": {"status": "AVAILABLE", "value": True},
            "generation_result": {"response_ids_count": 2},
        })
    if tamper_hash:
        events[1]["payload"]["turn_index"] = 100
    path = tmp_path / "receipt.jsonl"
    path.write_text("".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events), encoding="utf-8")
    return path, SimpleNamespace(requests=requests)


def test_pristine_negative_receipt_requires_real_zero_reward(tmp_path):
    path, client = _receipt(tmp_path, reward=0.0)
    result = task106._verify_receipt(path, expected_reward=0.0,
                                    expected_command_sha256=None, client=client)
    assert result["hash_chain_valid"] is True
    assert result["tool_command_count"] == 0


def test_reference_receipt_requires_real_tool_feedback_and_observation_binding(tmp_path):
    path, client = _receipt(tmp_path, reward=1.0, with_command=True)
    result = task106._verify_receipt(path, expected_reward=1.0,
                                    expected_command_sha256=hashlib.sha256(b"ref").hexdigest(),
                                    client=client)
    assert result["tool_command_count"] == 1
    assert result["inference_request_count"] == 2


def test_receipt_can_bind_task108_without_accepting_task106_identity(tmp_path):
    task108_run_id = "task108-train-only-positive-smoke-20261020"
    path, client = _receipt(tmp_path, reward=1.0, with_command=True, run_id=task108_run_id)
    result = task106._verify_receipt(
        path,
        expected_reward=1.0,
        expected_command_sha256=hashlib.sha256(b"ref").hexdigest(),
        client=client,
        expected_run_id=task108_run_id,
    )
    assert result["tool_command_count"] == 1
    with pytest.raises(task106.GateError, match="expected run"):
        task106._verify_receipt(
            path,
            expected_reward=1.0,
            expected_command_sha256=hashlib.sha256(b"ref").hexdigest(),
            client=client,
        )


def test_reference_rejects_observation_not_used_by_next_request(tmp_path):
    path, client = _receipt(tmp_path, reward=1.0, with_command=True, break_observation=True)
    with pytest.raises(task106.GateError, match="feedback"):
        task106._verify_receipt(path, expected_reward=1.0,
                                expected_command_sha256=hashlib.sha256(b"ref").hexdigest(),
                                client=client)


def test_receipt_without_generator_completion_is_not_complete(tmp_path):
    path, client = _receipt(tmp_path, reward=0.0, remove_completion=True)
    with pytest.raises(task106.GateError, match="completion"):
        task106._verify_receipt(path, expected_reward=0.0,
                                expected_command_sha256=None, client=client)


def test_receipt_hash_chain_tampering_is_rejected(tmp_path):
    path, client = _receipt(tmp_path, reward=0.0, tamper_hash=True)
    with pytest.raises(task106.GateError, match="hash"):
        task106._verify_receipt(path, expected_reward=0.0,
                                expected_command_sha256=None, client=client)


@pytest.mark.parametrize("bind", ["/x:/y:rw", "/x:/y:ro", "/x:/y:invalid"])
def test_bind_parser_requires_explicit_mode(bind):
    if bind.endswith(":rw") or bind.endswith(":ro"):
        assert task106._split_bind(bind)[2] == bind.rsplit(":", 1)[1]
    else:
        with pytest.raises(task106.GateError):
            task106._split_bind(bind)


def _install_control_fakes(monkeypatch, tmp_path):
    cache_seed = tmp_path / "frozen-cache-seed"
    cache_seed.mkdir()
    (cache_seed / "seed.marker").write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(task106, "FROZEN_UV_CACHE", cache_seed)
    monkeypatch.setattr(task106, "_tree_size", lambda _path: 1)
    monkeypatch.setattr(task106, "bind_tree_sha256", lambda _path: "frozen-cache-identity")

    termigen_module = types.ModuleType("terminal_rlsd.termigen_skyrl_env")

    class SyntheticTermiGenAdapter:
        def __init__(self, *, extras):
            self.extras = extras
            self.adapter = SimpleNamespace(active=False)

    termigen_module.TermiGenSkyRLEnv = SyntheticTermiGenAdapter
    monkeypatch.setitem(sys.modules, "terminal_rlsd.termigen_skyrl_env", termigen_module)

    assembled = []

    def assemble(_repo_root, assembly_root, env_factory, phase_callback=None,
                 phase="runtime_assembly"):
        task106._set_phase(phase_callback, phase)
        assembly_root.mkdir(parents=True, mode=0o700, exist_ok=False)
        source = assembly_root / task106.SKYRL_RELATIVE
        source.parent.mkdir(parents=True, mode=0o700, exist_ok=False)
        source.write_text("synthetic generator assembly", encoding="utf-8")
        assembled.append(assembly_root)

        class SyntheticGenerator:
            def __init__(self, _config, _gym_config, client, _tokenizer, model_name):
                assert model_name == "task106-no-model"
                self.client = client

            async def agent_loop(self, prompt, env_class, extras, **_kwargs):
                environment = env_factory(env_class, env_config={}, extras=extras)
                control = extras["interaction_evidence"]["identity"]["runtime_assembly"]["control"]
                request = SimpleNamespace(
                    prompts=[[{"role": "user", "content": str(prompt)}]],
                    trajectory_ids=[f"synthetic-{control}-uid"],
                    sampling_params={"temperature": 0.0},
                )
                generated = await self.client.generate(request)
                assert environment.extras is extras
                return generated

        return SyntheticGenerator, {}, {}, f"synthetic_{len(assembled)}", source

    monkeypatch.setattr(task106, "_assemble_pinned_generator", assemble)
    return assembled


def _synthetic_row():
    return {
        "prompt": "synthetic Task106 control prompt",
        "env_class": "task106_synthetic_termigen",
        "extra_info": {"task_id": "task106-synthetic", "instance_binds": []},
    }


def test_sequential_controls_use_distinct_private_assembly_and_fake_feedback(
    tmp_path, monkeypatch
):
    assembled = _install_control_fakes(monkeypatch, tmp_path)
    run_root = tmp_path / "run"
    repo_root = SCRIPT.resolve().parents[1]
    run_root.mkdir()
    observed = {}

    for control in ("pristine_negative", "certified_reference_positive"):
        pieces = task106._make_control_generator(
            repo_root, run_root, control, _synthetic_row(), [f"reply-{control}"],
            "task107-test-commit", "a" * 64,
        )
        generator, client, environments, extras, prompt, *_rest = pieces
        generated = asyncio.run(generator.agent_loop(prompt, _synthetic_row()["env_class"], extras))
        assert generated["responses"] == [f"reply-{control}"]
        assert len(client.requests) == 1
        assert len(environments) == 1
        paths = task106._control_paths(run_root, control)
        assert extras["interaction_evidence"]["identity"]["runtime_assembly"] == {
            "control": control,
            "root": str(paths["runtime_assembly"].resolve()),
        }
        assert paths["runtime_assembly"].is_dir()
        observed[control] = paths

    assert len(assembled) == 2
    assert observed["pristine_negative"]["runtime_assembly"] != observed[
        "certified_reference_positive"
    ]["runtime_assembly"]
    for key in ("runtime_root", "receipts", "private_cache", "private_logs",
                "apptainer_cache", "apptainer_tmp", "apptainer_config"):
        assert observed["pristine_negative"][key] != observed["certified_reference_positive"][key]


def test_existing_control_directory_is_rejected_without_overwrite(tmp_path, monkeypatch):
    assembled = _install_control_fakes(monkeypatch, tmp_path)
    run_root = tmp_path / "run"
    control_root = task106._control_paths(run_root, "pristine_negative")["control_root"]
    control_root.mkdir(parents=True)
    sentinel = control_root / "preserve.me"
    sentinel.write_text("keep existing evidence", encoding="utf-8")
    before = sentinel.read_bytes()

    with pytest.raises(task106.GateError, match="already exists"):
        task106._make_control_generator(
            SCRIPT.resolve().parents[1], run_root, "pristine_negative", _synthetic_row(), ["unused"],
            "task107-test-commit", "a" * 64,
        )

    assert sentinel.read_bytes() == before
    assert assembled == []


def test_existing_runtime_assembly_is_rejected_before_pinned_source_access(tmp_path):
    assembly = tmp_path / "controls" / "pristine_negative" / "runtime_assembly"
    assembly.mkdir(parents=True)
    sentinel = assembly / "keep.me"
    sentinel.write_text("do not replace", encoding="utf-8")

    with pytest.raises(task106.GateError, match="refusing reuse"):
        task106._assemble_pinned_generator(tmp_path, assembly, lambda *_args, **_kwargs: None)

    assert sentinel.read_text(encoding="utf-8") == "do not replace"


def test_shared_legacy_assembly_path_reproduces_original_file_exists_error(tmp_path):
    run_root = tmp_path / "legacy-run"
    for _control in ("pristine_negative", "certified_reference_positive"):
        source = run_root / "runtime_assembly" / task106.SKYRL_RELATIVE
        if _control == "pristine_negative":
            source.parent.mkdir(parents=True, mode=0o700)
        else:
            with pytest.raises(FileExistsError):
                source.parent.mkdir(parents=True, mode=0o700)


def test_failure_marker_records_exact_phase_and_never_overwrites(tmp_path, monkeypatch):
    _install_control_fakes(monkeypatch, tmp_path)
    run_root = tmp_path / "run"
    run_root.mkdir()

    def fail_during_assembly(_repo_root, _assembly, _env_factory, phase_callback=None,
                             phase="runtime_assembly"):
        task106._set_phase(phase_callback, phase)
        raise FileExistsError("synthetic assembly collision")

    monkeypatch.setattr(task106, "_assemble_pinned_generator", fail_during_assembly)
    phases = []
    with pytest.raises(FileExistsError, match="synthetic") as caught:
        task106._make_control_generator(
            SCRIPT.resolve().parents[1], run_root, "certified_reference_positive", _synthetic_row(),
            ["unused"], "task107-test-commit", "a" * 64, phase_callback=phases.append,
        )

    assert phases[-1] == "certified_reference_positive.runtime_assembly"
    assert task106._persist_task106_failure(run_root, caught.value, phases[-1]) is True
    marker = run_root / "TASK106_FAILURE.json"
    record = json.loads(marker.read_text(encoding="utf-8"))
    assert record["phase"] == phases[-1]
    assert record["exception_type"] == "FileExistsError"
    assert record["exception_message_redacted"] is True
    assert "exception_message" not in record

    before = marker.read_bytes()
    assert task106._persist_task106_failure(run_root, RuntimeError("later"), "later") is False
    assert marker.read_bytes() == before
