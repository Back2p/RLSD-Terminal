from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]
for _source_path in (ROOT, ROOT / "src"):
    if str(_source_path) not in sys.path:
        sys.path.insert(0, str(_source_path))

from handoff.task146.runtime import task146_receipt_auth as task146
from handoff.task150.runtime.task150_producer_capture import (
    Task150CaptureError,
    validate_capture,
)
from terminal_rlsd.termigen_env import StepResult, VerifyResult
from terminal_rlsd.termigen_skyrl_env import TermiGenSkyRLEnv


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def frozen_test_identity() -> dict[str, object]:
    return {
        "run_id": "task150-cpu-producer-integration",
        "condition": "M0",
        "model_tree_sha256": digest("model-tree"),
        "task_id": "task_000000_synthetic",
        "source_tree_sha256": digest("source-tree"),
        "seed": 17,
        "slot": 0,
        "environment_image_id": "sha256:" + digest("image"),
        "environment_manifest_sha256": digest("environment-manifest"),
        "protocol_sha256": digest("protocol"),
        "environment_registry_sha256": digest("environment-registry"),
    }


class _Tokenizer:
    def apply_chat_template(self, history, **kwargs):
        text = "\n".join(row["content"] for row in history)
        return [101, *text.encode("utf-8")]


class _BaseGenerator:
    def __init__(self):
        self.tokenizer = _Tokenizer()
        self.skyrl_gym_cfg = {}
        self.use_conversation_multi_turn = False
        self.custom_chat_template = None
        self.env_executor = None

    def _update_engine_input_chat_history(
        self, history, chat_end_index, _unused, input_ids, assistant, new_obs,
    ):
        updated = list(history)
        updated.append({"role": "assistant", "content": assistant})
        updated.extend(dict(row) for row in new_obs)
        # The returned token IDs represent the exact next input used by the
        # existing Stage0A loop; the observation bytes also remain in history.
        updated_ids = list(input_ids) + [202] + list(
            "\n".join(row["content"] for row in new_obs).encode("utf-8")
        )
        return updated, len(updated), None, updated_ids


class _FakeAdapter:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.active = False
        self.episode_id = "episode-task150-cpu-001"
        self.agent_timeout_s = 3.0
        self.verifier_timeout_s = 5.0
        self.calls = []

    def reset(self):
        self.active = True
        return self.episode_id

    def step(self, command, timeout_s=None):
        self.calls.append((command, timeout_s))
        return StepResult(
            turn_index=0, command=command, stdout="synthetic stdout",
            stderr="synthetic stderr", returncode=0, timed_out=False,
            observation="synthetic stdout\nsynthetic stderr\nreturncode=0",
            started_at=1.0, finished_at=1.1, duration_s=0.1,
        )

    def verify(self, timeout_s=None):
        return VerifyResult(
            command="synthetic verifier", stdout="4 passed", stderr="",
            returncode=0, timed_out=False, reward=1.0, reward_text="1",
            reward_path="/synthetic/reward.txt", observation="synthetic verifier passed",
            started_at=2.0, finished_at=2.1, duration_s=0.1,
        )

    def close(self):
        self.active = False


class _FakeInferenceInput(dict):
    __getattr__ = dict.__getitem__


class _FakeInferenceClient:
    def __init__(self):
        self.inputs = []
        self.outputs = iter((
            "<command>printf synthetic</command>",
            "<action>done</action>",
        ))

    async def generate(self, engine_input):
        self.inputs.append(list(engine_input["prompt_token_ids"][0]))
        response = next(self.outputs)
        return {
            "responses": [response], "stop_reasons": ["stop"],
            "engine_stop_details": [{}], "generated_token_counts": [4],
        }


class Task150ProducerIntegrationTests(unittest.TestCase):
    def _install_skyrl_test_modules(self):
        skyrl_gym = types.ModuleType("skyrl_gym")
        skyrl_gym.make = lambda _name, env_config, extras: TermiGenSkyRLEnv(
            env_config=env_config, extras=extras, adapter_factory=_FakeAdapter,
        )
        skyrl_train = types.ModuleType("skyrl_train")
        skyrl_train.__path__ = []
        engines = types.ModuleType("skyrl_train.inference_engines")
        engines.__path__ = []
        base = types.ModuleType("skyrl_train.inference_engines.base")
        base.InferenceEngineInput = _FakeInferenceInput
        modules = {
            "skyrl_gym": skyrl_gym,
            "skyrl_train": skyrl_train,
            "skyrl_train.inference_engines": engines,
            "skyrl_train.inference_engines.base": base,
        }
        return mock.patch.dict(sys.modules, modules)

    def test_real_stage0a_and_termigen_producers_emit_complete_unsigned_capture(self):
        stage0a = importlib.import_module("scripts.formal_v22_stage0a_action_format")
        identity = frozen_test_identity()
        with tempfile.TemporaryDirectory(prefix="task150-real-producer-") as temp_name:
            root = Path(temp_name)
            runtime_root = root / "runtime"
            runtime_root.mkdir()
            client = _FakeInferenceClient()
            generator = stage0a.Stage0AGenerator(
                _BaseGenerator(), client, generation_budget=32, max_input_length=4096,
            )
            extras = {"extra_info": {
                "task_id": identity["task_id"], "task_instruction": "synthetic task",
                "sif_path": str(root / "not-used.sif"),
                "tests_path": str(root / "tests"),
                "runtime_root": str(runtime_root),
                "apptainer_path": str(root / "not-used-apptainer"),
                "source_commit": "synthetic-source-commit",
                "task150_capture_identity": identity,
            }}
            prompt = [
                {"role": "system", "content": "synthetic system"},
                {"role": "user", "content": "synthetic task"},
            ]
            with self._install_skyrl_test_modules():
                result = asyncio.run(generator.agent_loop(
                    prompt, "termigen_stage0a", extras,
                    {"temperature": 0.0, "max_tokens": 32},
                ))

            capture_root = runtime_root / "task150_capture"
            checked = validate_capture(capture_root, identity)
            self.assertEqual(checked["status"], "UNSIGNED_CAPTURE_VALID")
            self.assertFalse(checked["observed_receipt_issued"])
            self.assertEqual(result["reward"], 1.0)
            self.assertEqual(len(client.inputs), 2)

            manifest = json.loads((capture_root / "capture_manifest.json").read_text())
            self.assertEqual(manifest["request_count"], 2)
            self.assertEqual(manifest["tool_action_count"], 1)
            self.assertEqual(manifest["observation_count"], 1)
            self.assertEqual(manifest["signing_status"], "PRODUCTION_PROVENANCE_PENDING")
            self.assertIsNone(manifest["signatures"])
            self.assertEqual(manifest["identity"], identity)

            request = manifest["generation_requests"][1]
            request_raw = (capture_root / request["input_artifact"]["path"]).read_bytes()
            header, marker, framed_observations = request_raw.partition(
                b"\n--TASK150-EXACT-OBSERVATION-BYTES-V1--\n"
            )
            self.assertTrue(marker)
            input_snapshot = json.loads(header.removeprefix(b"TASK150_GENERATION_INPUT_V1\n"))
            self.assertEqual(client.inputs[1], input_snapshot["input_ids"])
            self.assertIn("synthetic stdout", json.dumps(input_snapshot["chat_history"]))
            observation_sha = request["observation_refs"][0]
            observation_ref = next(
                row["payload"]["artifact"]
                for row in map(json.loads, (capture_root / "events.jsonl").read_text().splitlines())
                if row["event_type"] == "observation"
            )
            observation_bytes = (capture_root / observation_ref["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(observation_bytes).hexdigest(), observation_sha)
            self.assertIn(observation_bytes, request_raw)
            self.assertIn(observation_bytes, framed_observations)
            self.assertIn(b"synthetic stdout", (capture_root / "artifacts/actions/action_0.stdout.txt").read_bytes())
            self.assertIn(b"synthetic stderr", (capture_root / "artifacts/actions/action_0.stderr.txt").read_bytes())
            self.assertEqual(json.loads((capture_root / manifest["verifier_artifact"]["path"]).read_text())["reward"], 1.0)

            # The production Task146 interaction validator accepts the capture
            # only as raw event evidence; it still does not authenticate it or
            # convert the unsigned capture into OBSERVED.
            events, _tip = task146._validate_event_log(
                (capture_root / "events.jsonl").read_bytes(),
                generation_payload={"requests": manifest["generation_requests"]},
                root=capture_root,
            )
            self.assertEqual(sum(row["event_type"] == "generation_request" for row in events), 2)
            self.assertEqual(sum(row["event_type"] == "tool_action" for row in events), 1)

    def test_capture_fails_closed_on_artifact_tamper_and_observed_relabel(self):
        stage0a = importlib.import_module("scripts.formal_v22_stage0a_action_format")
        identity = frozen_test_identity()
        with tempfile.TemporaryDirectory(prefix="task150-tamper-") as temp_name:
            root = Path(temp_name)
            runtime_root = root / "runtime"
            runtime_root.mkdir()
            generator = stage0a.Stage0AGenerator(
                _BaseGenerator(), _FakeInferenceClient(), generation_budget=32,
                max_input_length=4096,
            )
            extras = {"extra_info": {
                "task_id": identity["task_id"], "task_instruction": "synthetic task",
                "sif_path": str(root / "not-used.sif"), "tests_path": str(root / "tests"),
                "runtime_root": str(runtime_root), "apptainer_path": str(root / "not-used"),
                "source_commit": "synthetic-source-commit",
                "task150_capture_identity": identity,
            }}
            with self._install_skyrl_test_modules():
                asyncio.run(generator.agent_loop(
                    [{"role": "user", "content": "synthetic task"}],
                    "termigen_stage0a", extras, {"temperature": 0.0},
                ))
            capture_root = runtime_root / "task150_capture"
            response = next((capture_root / "artifacts/responses").glob("*.txt"))
            response.write_text("tampered", encoding="utf-8")
            with self.assertRaises(Task150CaptureError):
                validate_capture(capture_root, identity)

            manifest_path = capture_root / "capture_manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["evidence_class"] = "OBSERVED_AUTHENTICATED"
            # Even a self-recomputed content digest cannot create a trusted
            # producer signature or pass the explicit unsigned-only validator.
            from handoff.task150.runtime.task150_producer_capture import canonical_bytes, sha256_bytes
            manifest.pop("capture_manifest_sha256", None)
            raw = canonical_bytes(manifest) + b"\n"
            manifest["capture_manifest_sha256"] = sha256_bytes(raw)
            manifest_path.write_bytes(canonical_bytes(manifest) + b"\n")
            with self.assertRaises(Task150CaptureError):
                validate_capture(capture_root, identity)


if __name__ == "__main__":
    unittest.main()
