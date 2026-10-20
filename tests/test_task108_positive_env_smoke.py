from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/task108_positive_env_smoke.py"
SPEC = importlib.util.spec_from_file_location("task108_positive_env_smoke_under_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
task108 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(task108)


def _valid_frozen_gate():
    return {
        "status": "PASS",
        "task_id": task108.task106.TASK_ID,
        "sif_sha256": task108.task106.EXPECTED_SIF_SHA256,
        "reference_rollout_id": task108.task106.REFERENCE_ROLLOUT_ID,
        "reference_command_sha256": task108.task106.EXPECTED_REFERENCE_COMMAND_SHA256,
        "heldout_overlap": False,
    }


def test_task108_contract_is_positive_only_and_frozen_task_bound():
    task108._validate_frozen_contract(_valid_frozen_gate())
    assert task108.TASK108_CONTROL == "certified_reference_positive"
    assert task108.TASK108_BUDGET["positive_controls"] == 1
    assert task108.TASK108_BUDGET["certified_reference_commands"] == 1
    assert task108.TASK108_BUDGET["fake_inference_calls_max"] == 2
    assert task108.TASK108_BUDGET["real_model_loads"] == 0
    assert task108.TASK108_BUDGET["api_calls"] == 0
    assert task108.TASK108_BUDGET["gpu"] == 0
    assert task108.TASK108_BUDGET["training_updates"] == 0
    assert task108.TASK108_BUDGET["dev40"] == 0
    assert task108.TASK108_BUDGET["automatic_retries"] == 0


@pytest.mark.parametrize("field,value", [
    ("task_id", "task_000000_not_frozen"),
    ("sif_sha256", "0" * 64),
    ("reference_rollout_id", "other-rollout"),
    ("reference_command_sha256", "f" * 64),
    ("heldout_overlap", True),
    ("status", "BLOCKED"),
])
def test_task108_contract_fails_closed_on_identity_mismatch(field, value):
    gate = _valid_frozen_gate()
    gate[field] = value
    with pytest.raises(task108.Task108GateError):
        task108._validate_frozen_contract(gate)


def test_runtime_identity_binds_task108_runner_and_task107_helper():
    root = SCRIPT.resolve().parents[1]
    digest, entries = task108._runtime_bundle_identity(root)
    by_path = {entry["path"]: entry["sha256"] for entry in entries}
    assert "scripts/task108_positive_env_smoke.py" in by_path
    assert "scripts/task106_real_env_smoke.py" in by_path
    assert digest == task108.hashlib.sha256(
        "\n".join(f"{entry['sha256']}  {entry['path']}" for entry in entries).encode()
    ).hexdigest()


def test_launch_revalidation_allows_only_the_qualified_directory_not_a_run_root(
    tmp_path, monkeypatch
):
    run_root = tmp_path / "run"
    qualification_root = tmp_path / "qualification"
    monkeypatch.setattr(task108, "OUTPUT_PARENT", tmp_path)
    monkeypatch.setattr(task108, "TASK108_RUN_ROOT", run_root)
    monkeypatch.setattr(task108, "TASK108_QUALIFICATION_ROOT", qualification_root)
    qualification_root.mkdir()
    with pytest.raises(task108.Task108GateError, match="qualification path already exists"):
        task108._assert_fresh_paths()
    task108._assert_fresh_paths(allow_qualified_directory=True)
    run_root.mkdir()
    with pytest.raises(task108.Task108GateError, match="run root already exists"):
        task108._assert_fresh_paths(allow_qualified_directory=True)


def _install_control_fakes(monkeypatch, tmp_path):
    helper = task108.task106
    cache_seed = tmp_path / "cache-seed"
    cache_seed.mkdir()
    (cache_seed / "seed.marker").write_text("synthetic", encoding="utf-8")
    logs_seed = tmp_path / "relay-seed"
    logs_seed.mkdir()
    (logs_seed / "log.marker").write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(helper, "FROZEN_UV_CACHE", cache_seed)
    monkeypatch.setattr(helper, "FROZEN_RELAY_LOGS", logs_seed)
    monkeypatch.setattr(helper, "_tree_size", lambda _path: 1)
    monkeypatch.setattr(helper, "bind_tree_sha256", lambda _path: "same-frozen-tree")

    termigen_module = type(sys)("terminal_rlsd.termigen_skyrl_env")

    class SyntheticTermiGen:
        def __init__(self, *, extras):
            self.extras = extras
            self.adapter = type("Adapter", (), {"active": False})()

    termigen_module.TermiGenSkyRLEnv = SyntheticTermiGen
    monkeypatch.setitem(sys.modules, "terminal_rlsd.termigen_skyrl_env", termigen_module)

    def assemble(_repo, assembly_root, _env_factory, phase_callback=None,
                 phase="runtime_assembly"):
        helper._set_phase(phase_callback, phase)
        assembly_root.mkdir(mode=0o700, parents=False, exist_ok=False)
        source = assembly_root / helper.SKYRL_RELATIVE
        source.parent.mkdir(mode=0o700, parents=True, exist_ok=False)
        source.write_text("synthetic pinned source", encoding="utf-8")

        class SyntheticGenerator:
            def __init__(self, _config, _gym, _client, _tokenizer, model_name):
                assert model_name == "task106-no-model"

        return SyntheticGenerator, {}, {}, "synthetic_module", source

    monkeypatch.setattr(helper, "_assemble_pinned_generator", assemble)


def test_task108_passes_its_own_run_identity_to_isolated_positive_paths(
    tmp_path, monkeypatch
):
    _install_control_fakes(monkeypatch, tmp_path)
    run_root = tmp_path / "task108-run"
    run_root.mkdir()
    helper = task108.task106
    row = {
        "prompt": [{"role": "user", "content": "synthetic"}],
        "env_class": "synthetic-termigen",
        "extra_info": {"instance_binds": []},
    }
    pieces = helper._make_control_generator(
        SCRIPT.resolve().parents[1], run_root, task108.TASK108_CONTROL, row,
        ["<command>frozen</command>", "<action>done</action>"],
        "a" * 40, "b" * 64, run_id=task108.TASK108_RUN_ID,
    )
    extras = pieces[3]
    identity = extras["interaction_evidence"]["identity"]
    assert identity["run_id"] == task108.TASK108_RUN_ID
    assert identity["runtime_assembly"]["control"] == task108.TASK108_CONTROL
    assert identity["runtime_assembly"]["root"].startswith(str(run_root))
    assert (run_root / "controls" / task108.TASK108_CONTROL / "runtime_assembly").is_dir()
    assert not (run_root / "controls" / "pristine_negative").exists()


def _install_launch_fakes(monkeypatch, tmp_path, *, fail=False):
    root = tmp_path / "fresh-task108-run"
    qualification_root = tmp_path / "fresh-task108-qualification"
    monkeypatch.setattr(task108, "TASK108_RUN_ROOT", root)
    monkeypatch.setattr(task108, "TASK108_QUALIFICATION_ROOT", qualification_root)
    preflight = {
        "runtime_bundle_sha256": "a" * 64,
        "runtime_files": [{"path": "scripts/task108_positive_env_smoke.py", "sha256": "b" * 64}],
        "source_commit": "c" * 40,
        "frozen_environment_gate": {"status": "PASS"},
        "budget": dict(task108.TASK108_BUDGET),
    }
    monkeypatch.setattr(
        task108,
        "build_preflight_record",
        lambda *_args, **_kwargs: preflight,
    )
    qualification = {
        "status": "PASS",
        "source_commit": "c" * 40,
        "runtime_bundle_sha256": "a" * 64,
        "upstream_commit": task108.task106.EXPECTED_SKYRL_COMMIT,
        "upstream_sha256": task108.task106.EXPECTED_SKYRL_SHA256,
        "patched_agent_loop_sha256": "d" * 64,
    }
    monkeypatch.setattr(task108, "_load_qualification", lambda _preflight: qualification)
    monkeypatch.setattr(task108.task106, "_validate_live_inputs", lambda _gate: None)
    monkeypatch.setattr(task108, "_runtime_bundle_identity", lambda _root: ("a" * 64, preflight["runtime_files"]))
    monkeypatch.setattr(task108, "_validate_runtime_manifest", lambda *_args: None)
    monkeypatch.setattr(task108, "_assert_no_conflicting_instance", lambda: None)
    monkeypatch.setattr(task108.task106, "_load_certified_reference", lambda: (
        ["private-response-1", "private-response-2"],
        {"rollout_id": task108.task106.REFERENCE_ROLLOUT_ID},
    ))
    monkeypatch.setattr(task108.task106, "_load_task_row", lambda: {"synthetic": True})
    calls = []

    def run_control(*args, **kwargs):
        calls.append((args, kwargs))
        if fail:
            raise RuntimeError("synthetic post-claim failure")
        return {
            "inference_request_count": 2,
            "tool_command_count": 1,
            "verifier_reward": 1.0,
            "hash_chain_valid": True,
            "completion_event_valid": True,
            "receipt_sha256": "e" * 64,
        }

    monkeypatch.setattr(task108.task106, "_run_control", run_control)
    return root, calls


def test_launch_consumes_one_positive_only_claim_and_stops(tmp_path, monkeypatch):
    root, calls = _install_launch_fakes(monkeypatch, tmp_path)
    result = task108.launch(SCRIPT.resolve().parents[1], "c" * 40)
    assert result["status"] == "PASS"
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args[2] == "certified_reference_positive"
    assert kwargs["run_id"] == task108.TASK108_RUN_ID
    assert (root / task108.TASK108_CLAIM_NAME).is_file()
    claim = json.loads((root / task108.TASK108_CLAIM_NAME).read_text(encoding="utf-8"))
    assert claim["budget"] == task108.TASK108_BUDGET
    assert not (root / "controls" / "pristine_negative").exists()
    assert (root / task108.TASK108_SUMMARY_NAME).is_file()


def test_launch_failure_after_claim_is_terminal_and_not_retried(tmp_path, monkeypatch):
    root, calls = _install_launch_fakes(monkeypatch, tmp_path, fail=True)
    with pytest.raises(RuntimeError, match="synthetic"):
        task108.launch(SCRIPT.resolve().parents[1], "c" * 40)
    assert len(calls) == 1
    assert (root / task108.TASK108_CLAIM_NAME).is_file()
    failure = json.loads((root / task108.TASK108_FAILURE_NAME).read_text(encoding="utf-8"))
    assert failure["status"] == "FAILED / ONE_SHOT_CONSUMED"
    assert failure["no_retry"] is True
    assert "exception_message" not in failure
    assert not (root / task108.TASK108_SUMMARY_NAME).exists()
