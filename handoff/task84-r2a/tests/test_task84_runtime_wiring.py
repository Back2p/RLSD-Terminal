"""CPU-only tests against the candidate's real SkyRL API method bodies.

All external runtime modules are stubs. No torch/Ray/CUDA/model initialization occurs.
"""

from __future__ import annotations

import ast
import asyncio
import math
import hashlib
import importlib.util
import inspect
import json
import os
import socket
import threading
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "candidate" / "skyrl_train"
sys.path.insert(0, str(CANDIDATE))
import task84_diagnostics as diag  # noqa: E402


def _load_training_batch():
    class FakeTensor:
        def __init__(self, values):
            self.values = list(values)
            self.device = "cpu"

        def __len__(self):
            return len(self.values)

        def __getitem__(self, item):
            return FakeTensor(self.values[item])

    class TypeSpec:
        def __class_getitem__(cls, _):
            return object

    torch_stub = types.ModuleType("torch")
    torch_stub.Tensor = FakeTensor
    torch_stub.device = lambda value=None: value
    torch_stub.dtype = object
    jaxtyping_stub = types.ModuleType("jaxtyping")
    jaxtyping_stub.Float = TypeSpec
    jaxtyping_stub.Integer = TypeSpec

    spec = importlib.util.spec_from_file_location(
        "task84_actual_training_batch", CANDIDATE / "training_batch.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"torch": torch_stub, "jaxtyping": jaxtyping_stub}):
        spec.loader.exec_module(module)
    return module, FakeTensor


def _load_weights_manager(ray_stub, diagnostics_root_fn):
    skyrl_pkg = types.ModuleType("skyrl_train")
    skyrl_pkg.__path__ = []
    workers_pkg = types.ModuleType("skyrl_train.workers")
    workers_pkg.__path__ = []
    worker_mod = types.ModuleType("skyrl_train.workers.worker")
    worker_mod.PPORayActorGroup = object
    engines_pkg = types.ModuleType("skyrl_train.inference_engines")
    engines_pkg.__path__ = []
    client_mod = types.ModuleType("skyrl_train.inference_engines.inference_engine_client")
    client_mod.InferenceEngineClient = object
    utils_mod = types.ModuleType("skyrl_train.utils")

    class Timer:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    utils_mod.Timer = Timer
    ray_stub.ObjectRef = object
    diagnostics_mod = types.ModuleType("skyrl_train.task84_diagnostics")
    diagnostics_mod.append_jsonl_fsync = diag.append_jsonl_fsync
    diagnostics_mod.diagnostics_root = diagnostics_root_fn
    diagnostics_mod.flatten_records = diag.flatten_records

    modules = {
        "skyrl_train": skyrl_pkg,
        "skyrl_train.workers": workers_pkg,
        "skyrl_train.workers.worker": worker_mod,
        "skyrl_train.inference_engines": engines_pkg,
        "skyrl_train.inference_engines.inference_engine_client": client_mod,
        "skyrl_train.utils": utils_mod,
        "skyrl_train.task84_diagnostics": diagnostics_mod,
        "ray": ray_stub,
    }
    spec = importlib.util.spec_from_file_location(
        "task84_actual_weights_manager", CANDIDATE / "weights_manager.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


def _load_method_from_class_source(path: Path, class_name: str, method_name: str, globals_dict):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    method = next(
        node
        for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name
    )
    module = ast.Module(body=[method], type_ignores=[])
    ast.fix_missing_locations(module)
    code = compile(module, str(path), "exec")
    exec(code, globals_dict)
    return globals_dict[method_name]


class ActualTrainingBatchApiTests(unittest.TestCase):
    def test_training_output_batch_chunk_slices_actual_row_metadata_16_to_8_to_1(self):
        module, fake_tensor = _load_training_batch()
        fields = {
            "uids": [f"uid-{i}" for i in range(16)],
            "turn_metadata": [{"row": i} for i in range(16)],
            "teacher_target_response_ids": [[i, i + 1] for i in range(16)],
            "turn_credit_records": [{"credit": i} for i in range(16)],
            "turn_credit_values": [[float(i)] for i in range(16)],
            "task84_row_records": [{"task": i, "tokens": [i, i + 1]} for i in range(16)],
            "opaque_run_metadata": {"keep": "whole"},
        }
        batch = module.TrainingOutputBatch({"tensor_rows": fake_tensor(range(16))})
        batch.metadata = fields
        shards = batch.chunk(8)
        self.assertEqual([chunk.batch_size for chunk in shards], [8, 8])
        microbatches = [micro for shard in shards for micro in shard.chunk(1)]
        self.assertEqual(len(microbatches), 16)
        for row, microbatch in enumerate(microbatches):
            self.assertEqual(microbatch.metadata["uids"], [f"uid-{row}"])
            self.assertEqual(microbatch.metadata["turn_metadata"], [{"row": row}])
            self.assertEqual(microbatch.metadata["teacher_target_response_ids"], [[row, row + 1]])
            self.assertEqual(microbatch.metadata["turn_credit_records"], [{"credit": row}])
            self.assertEqual(microbatch.metadata["turn_credit_values"], [[float(row)]])
            self.assertEqual(microbatch.metadata["task84_row_records"], [{"task": row, "tokens": [row, row + 1]}])
            self.assertEqual(microbatch.metadata["opaque_run_metadata"], {"keep": "whole"})
            self.assertEqual(microbatch["tensor_rows"].values, [row])


class ActualGeneratorTraceTests(unittest.TestCase):
    def _finalize_trace(self, tokenizer):
        path = CANDIDATE / "generators" / "skyrl_gym_generator.py"
        return _load_method_from_class_source(
            path,
            "SkyRLGymGenerator",
            "_task84_finalize_trace",
            {
                "List": list,
                "Dict": dict,
                "Any": object,
                "diagnostics_root": lambda: Path("/tmp/task84-generator-test"),
                "qwen3_message_char_regions": diag.qwen3_message_char_regions,
                "token_regions_from_offsets": diag.token_regions_from_offsets,
            },
        )

    def test_action_region_and_span_are_derived_from_template_offsets_not_loss_mask(self):
        class Tokenizer:
            def apply_chat_template(self, messages, **_kwargs):
                return diag.qwen3_message_char_regions(messages, [1])[0]

            def __call__(self, text, **_kwargs):
                return {
                    "input_ids": [ord(char) for char in text],
                    "offset_mapping": [(index, index + 1) for index in range(len(text))],
                }

        messages = [
            {"role": "assistant", "content": "cmd"},
            {"role": "user", "content": "observation"},
        ]
        rendered, char_regions = diag.qwen3_message_char_regions(messages, [1])
        response_ids = [ord(char) for char in rendered]
        action_region = next(region for region in char_regions if region["region"] == "action")
        sampled_action_ids = [
            ord(char) for char in rendered[action_region["char_start"]:action_region["char_end"]]
        ]
        turn = {
            "turn_index": 0,
            "assistant_message_index": 0,
            "observation_message_indices": [1],
            "sampled_token_ids": sampled_action_ids,
        }
        finalize = self._finalize_trace(Tokenizer())
        trace = finalize(
            types.SimpleNamespace(
                custom_chat_template="qwen3",
                use_conversation_multi_turn=True,
                tokenizer=Tokenizer(),
            ),
            rollout_uid="r-template-map",
            prompt_ids=[7],
            response_ids=response_ids,
            loss_mask=[0] * len(response_ids),
            response_messages=messages,
            turns=[turn],
        )

        action_positions = [
            index for index, region in enumerate(trace["token_regions"]) if region["region"] == "action"
        ]
        self.assertEqual(
            action_positions,
            list(range(trace["turns"][0]["action_start"], trace["turns"][0]["action_end"])),
        )
        self.assertTrue(trace["turn_identity_checks"][0]["sampled_training_ids_equal"])
        self.assertTrue(trace["turn_span_mapping_valid"])
        self.assertTrue(trace["template_mirror_exact"])
        self.assertTrue(trace["rendered_token_ids_equal_training_response"])
        self.assertIsNone(trace["template_mapping_error"])
        self.assertEqual(trace["independent_region_mapping_status"], "PASS")
        self.assertTrue(
            all(
                trace["token_regions"][index]["region"] == "action"
                for index in action_positions
            )
        )

    def test_real_generator_mapping_failure_blocks_g1_even_when_mask_and_sampled_ids_agree(self):
        class MismatchedTokenizer:
            def apply_chat_template(self, messages, **_kwargs):
                return diag.qwen3_message_char_regions(messages, [])[0] + "drift"

            def __call__(self, text, **_kwargs):
                return {
                    "input_ids": [ord(char) for char in text],
                    "offset_mapping": [(index, index + 1) for index in range(len(text))],
                }

        tokenizer = MismatchedTokenizer()
        messages = [{"role": "assistant", "content": "cmd"}]
        sampled_ids = [ord(char) for char in "cmd"]
        loss_mask = [1, 1, 1]
        trace = self._finalize_trace(tokenizer)(
            types.SimpleNamespace(
                custom_chat_template="qwen3",
                use_conversation_multi_turn=True,
                tokenizer=tokenizer,
            ),
            rollout_uid="r-map-fail",
            prompt_ids=[7],
            response_ids=sampled_ids,
            loss_mask=loss_mask,
            response_messages=messages,
            turns=[
                {
                    "turn_index": 0,
                    "assistant_message_index": 0,
                    "observation_message_indices": [],
                    "sampled_token_ids": sampled_ids,
                    "sampling_prompt_token_ids": [7],
                }
            ],
        )
        self.assertEqual(trace["training_response_token_ids"], sampled_ids)
        self.assertEqual(trace["loss_mask"], [1, 1, 1])
        self.assertEqual(trace["token_regions"], [
            {"region": "template_or_unmapped", "message_index": None, "turn_index": None}
            for _ in sampled_ids
        ])
        self.assertFalse(trace["template_mirror_exact"])
        self.assertFalse(trace["rendered_token_ids_equal_training_response"])
        self.assertIsNotNone(trace["template_mapping_error"])
        self.assertEqual(trace["independent_region_mapping_status"], "FAIL")

        summary, _ = diag.rollout_token_records(
            rollout_uid="r-map-fail",
            task_id="task-map-fail",
            update=1,
            training_prompt_ids=[7],
            training_response_ids=trace["training_response_token_ids"],
            expected_training_response_ids=sampled_ids,
            response_mask=[1, 1, 1],
            loss_mask=trace["loss_mask"],
            token_regions=trace["token_regions"],
            turns=trace["turns"],
            old_logprobs=[-1.0, -1.0, -1.0],
            current_logprobs=[-1.0, -1.0, -1.0],
            reference_logprobs=[-1.0, -1.0, -1.0],
            turn_span_mapping_valid=trace["turn_span_mapping_valid"],
            template_mirror_exact=trace["template_mirror_exact"],
            rendered_token_ids_equal_training_response=trace[
                "rendered_token_ids_equal_training_response"
            ],
            template_mapping_error=trace["template_mapping_error"],
            independent_region_mapping_status=trace["independent_region_mapping_status"],
        )
        self.assertFalse(summary["independent_region_mapping_pass"])
        self.assertFalse(summary["token_identity_pass"])
        self.assertFalse(summary["pass"])

    def test_unavailable_token_offsets_remain_unknown_and_cannot_pass_g1(self):
        class OffsetUnavailableTokenizer:
            def apply_chat_template(self, messages, **_kwargs):
                return diag.qwen3_message_char_regions(messages, [])[0]

            def __call__(self, _text, **_kwargs):
                raise ValueError("offset mapping unsupported")

        tokenizer = OffsetUnavailableTokenizer()
        messages = [{"role": "assistant", "content": "cmd"}]
        trace = self._finalize_trace(tokenizer)(
            types.SimpleNamespace(
                custom_chat_template="qwen3",
                use_conversation_multi_turn=True,
                tokenizer=tokenizer,
            ),
            rollout_uid="r-offset-unknown",
            prompt_ids=[7],
            response_ids=[99],
            loss_mask=[1],
            response_messages=messages,
            turns=[
                {
                    "turn_index": 0,
                    "assistant_message_index": 0,
                    "observation_message_indices": [],
                    "sampled_token_ids": [99],
                    "sampling_prompt_token_ids": [7],
                }
            ],
        )
        self.assertTrue(trace["template_mirror_exact"])
        self.assertFalse(trace["rendered_token_ids_equal_training_response"])
        self.assertTrue(trace["template_mapping_error"].startswith("tokenizer_offset_mapping_unavailable:"))
        self.assertEqual(trace["independent_region_mapping_status"], "UNKNOWN")
        self.assertEqual(trace["turns"][0]["action_start"], -1)

        summary, _ = diag.rollout_token_records(
            rollout_uid="r-offset-unknown",
            task_id="task-offset-unknown",
            update=1,
            training_prompt_ids=[7],
            training_response_ids=trace["training_response_token_ids"],
            expected_training_response_ids=[99],
            response_mask=[1],
            loss_mask=trace["loss_mask"],
            token_regions=trace["token_regions"],
            turns=trace["turns"],
            old_logprobs=[-1.0],
            current_logprobs=[-1.0],
            reference_logprobs=[-1.0],
            turn_span_mapping_valid=trace["turn_span_mapping_valid"],
            template_mirror_exact=trace["template_mirror_exact"],
            rendered_token_ids_equal_training_response=trace[
                "rendered_token_ids_equal_training_response"
            ],
            template_mapping_error=trace["template_mapping_error"],
            independent_region_mapping_status=trace["independent_region_mapping_status"],
        )
        self.assertFalse(summary["independent_region_mapping_pass"])
        self.assertFalse(summary["pass"])


class ActualWeightsManagerApiTests(unittest.TestCase):
    def _make_ray(self, events, summary):
        ray_stub = types.ModuleType("ray")

        def get(refs):
            events.append(("ray.get", refs))
            return [summary, None]

        ray_stub.get = get
        return ray_stub

    def test_sync_entry_routes_versioned_ack_and_waits_before_return(self):
        events = []
        digest = "a" * 64
        summary = {
            "task84_policy_version": 0,
            "source_manifest_sha256": digest,
            "loaded_payload_manifests_sha256": {"worker-0": digest},
            "tensor_count": 8,
        }
        ray_stub = self._make_ray(events, summary)
        with tempfile.TemporaryDirectory() as directory:
            manager_mod = _load_weights_manager(ray_stub, lambda: Path(directory))

            class Policy:
                def async_run_ray_method(self, *args, **kwargs):
                    events.append(("dispatch", args, kwargs))
                    return ["ref0", "ref1"]

            manager = manager_mod.InferenceWeightsManager(Policy(), object(), colocate_all=False)
            with manager:
                events.append(("inside_context",))
            self.assertEqual([event[0] for event in events], ["dispatch", "ray.get", "inside_context"])
            self.assertEqual(events[0][2]["task84_policy_version"], 0)
            self.assertEqual(manager.last_synced_policy_version, 0)
            self.assertEqual(manager._task84_next_policy_version, 1)
            record = (Path(directory) / "weights_sync.jsonl").read_text(encoding="utf-8")
            self.assertIn('"ack_is_not_readback_proof":true', record)

    def test_async_sync_awaits_direct_ray_get_before_advancing_version(self):
        events = []
        digest = "b" * 64
        summary = {
            "task84_policy_version": 0,
            "source_manifest_sha256": digest,
            "loaded_payload_manifests_sha256": {"worker-0": digest},
            "tensor_count": 4,
        }
        ray_stub = self._make_ray(events, summary)
        with tempfile.TemporaryDirectory() as directory:
            manager_mod = _load_weights_manager(ray_stub, lambda: Path(directory))

            class Policy:
                def async_run_ray_method(self, *args, **kwargs):
                    events.append(("dispatch", args, kwargs))
                    return ["ref0"]

            manager = manager_mod.InferenceWeightsManager(Policy(), object(), colocate_all=False)
            async def enter_and_check():
                await manager.__aenter__()
                self.assertEqual(manager.last_synced_policy_version, 0)
                self.assertEqual(manager._task84_next_policy_version, 1)

            asyncio.run(enter_and_check())
            self.assertEqual([event[0] for event in events], ["dispatch", "ray.get"])
            self.assertEqual(events[0][2]["task84_policy_version"], 0)

    def test_diagnostics_off_preserves_unversioned_sync_call_shape(self):
        events = []
        ray_stub = types.ModuleType("ray")
        ray_stub.get = lambda refs: events.append(("ray.get", refs)) or []
        manager_mod = _load_weights_manager(ray_stub, lambda: None)

        class Policy:
            def async_run_ray_method(self, *args, **kwargs):
                events.append(("dispatch", args, kwargs))
                return ["legacy-ref"]

        manager = manager_mod.InferenceWeightsManager(Policy(), object(), colocate_all=False)
        with manager:
            pass
        self.assertEqual(events[0][0], "dispatch")
        self.assertNotIn("task84_policy_version", events[0][2])
        self.assertIsNone(manager.last_synced_policy_version)


class ActualWorkerAndVllmApiTests(unittest.TestCase):
    def test_worker_guard_status_reports_fresh_guard_without_model_call(self):
        fn = _load_method_from_class_source(
            CANDIDATE / "workers" / "worker.py",
            "PolicyWorkerBase",
            "task84_guard_status",
            {"Dict": dict, "Any": object, "os": os, "socket": socket},
        )
        guard = diag.OneOptimizerUpdateGuard()
        record = fn(types.SimpleNamespace(_task84_optimizer_guard=guard))
        self.assertTrue(record["worker_id"])
        self.assertTrue(record["guard_enabled"])
        self.assertEqual(record["optimizer_attempts"], 0)
        self.assertEqual(record["optimizer_applied"], 0)
        self.assertIsNone(record["parameter_manifest_changed"])

    def test_worker_math_diagnostic_expressions_execute_with_imported_math(self):
        source = CANDIDATE / "workers" / "worker.py"
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        self.assertTrue(
            any(
                isinstance(node, ast.Import) and any(alias.name == "math" for alias in node.names)
                for node in tree.body
            ),
            "worker.py must import math for its actual finite-gradient diagnostics",
        )
        worker_class = next(
            node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "PolicyWorkerBase"
        )
        training_step = next(
            node for node in worker_class.body if isinstance(node, ast.FunctionDef) and node.name == "training_step"
        )
        assignments = [
            node
            for node in ast.walk(training_step)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id in {"gradient_finite", "task84_applied"}
                    for target in node.targets)
        ]
        self.assertEqual(len(assignments), 2)
        namespace = {"math": math, "grad_norm": 0.25, "task84_delta": {"parameter_manifest_changed": False}}
        module = ast.Module(body=assignments, type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(source), "exec"), namespace)
        self.assertTrue(namespace["gradient_finite"])
        self.assertTrue(namespace["task84_applied"])
        namespace.update(grad_norm=float("nan"), task84_delta={"parameter_manifest_changed": True})
        exec(compile(module, str(source), "exec"), namespace)
        self.assertFalse(namespace["gradient_finite"])
        self.assertFalse(namespace["task84_applied"])

    def test_failed_token_identity_is_fsynced_then_refuses_optimizer_path(self):
        class FakeTensor:
            def __init__(self, values):
                self.values = values
                self.shape = (len(values), len(values[0])) if values and isinstance(values[0], list) else (len(values),)

            def detach(self):
                return self

            def cpu(self):
                return self

            def tolist(self):
                return self.values

            def __getitem__(self, key):
                if isinstance(key, tuple):
                    row_selector, col_selector = key
                    selected = self.values[row_selector]
                    return FakeTensor([row[col_selector] for row in selected])
                selected = self.values[key]
                return FakeTensor(selected) if isinstance(selected, list) else selected

        class DistributedStub:
            @staticmethod
            def is_initialized():
                return False

            @staticmethod
            def get_rank():
                return 0

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fn = _load_method_from_class_source(
                CANDIDATE / "workers" / "worker.py",
                "PolicyWorkerBase",
                "_task84_record_policy_tokens",
                {
                    "diagnostics_root": lambda: root,
                    "rollout_token_records": diag.rollout_token_records,
                    "append_jsonl_fsync": diag.append_jsonl_fsync,
                    "torch": types.SimpleNamespace(distributed=DistributedStub),
                },
            )
            experience = types.SimpleNamespace(
                metadata={
                    "task84_row_records": [
                        {
                            "rollout_uid": "r-mismatch",
                            "task_id": "t-1",
                            "training_prompt_token_ids": [1],
                            "training_response_token_ids": [10, 11],
                            "token_regions": [
                                {"region": "action", "turn_index": 0},
                                {"region": "action", "turn_index": 0},
                            ],
                            "sampling_turns": [
                                {
                                    "turn_index": 0,
                                    "action_start": 0,
                                    "action_end": 2,
                                    "sampled_token_ids": [10, 11],
                                    "sampling_prompt_token_ids": [9],
                                }
                            ],
                            "policy_version": 0,
                        }
                    ]
                },
                sequences=FakeTensor([[1, 10, 99]]),
                num_actions=2,
                action_mask=FakeTensor([[1, 1]]),
                loss_mask=FakeTensor([[1, 1]]),
                action_log_probs=FakeTensor([[-0.1, -0.2]]),
                base_action_log_probs=None,
                advantages=FakeTensor([[0.5, 0.5]]),
            )
            fake_self = types.SimpleNamespace(
                mesh_rank=types.SimpleNamespace(dp=0),
                cfg=types.SimpleNamespace(
                    trainer=types.SimpleNamespace(
                        algorithm=types.SimpleNamespace(use_kl_loss=False)
                    )
                ),
                actor_loss_fn=types.SimpleNamespace(
                    clip_eps_low=0.2, clip_eps_high=0.2, loss_type="regular", clip_ratio_c=3.0
                ),
            )
            with self.assertRaisesRegex(RuntimeError, "durable evidence was written"):
                fn(
                    fake_self,
                    experience,
                    global_step=1,
                    local_step=0,
                    ppo_pass=0,
                    current_logprobs=FakeTensor([[-0.11, -0.21]]),
                )
            evidence_path = root / "token_alignment.rank0.dp0.jsonl"
            self.assertTrue(evidence_path.exists())
            evidence = json.loads(evidence_path.read_text(encoding="utf-8").strip())
            self.assertFalse(evidence["summary"]["pass"])
            self.assertEqual(evidence["rollout_uid"], "r-mismatch")

        source = CANDIDATE / "workers" / "worker.py"
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "PolicyWorkerBase")
        training_step = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "training_step")
        calls = {
            node.func.attr: node.lineno
            for node in ast.walk(training_step)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        self.assertLess(calls["_task84_record_policy_tokens"], calls["backward"])
        self.assertLess(calls["_task84_record_policy_tokens"], calls["optimizer_step"])

    def test_r2_action_mask_and_active_kl_failures_are_durable_pre_optimizer(self):
        class FakeTensor:
            def __init__(self, values):
                self.values = values
                self.shape = (
                    (len(values), len(values[0]))
                    if values and isinstance(values[0], list)
                    else (len(values),)
                )

            def detach(self):
                return self

            def cpu(self):
                return self

            def tolist(self):
                return self.values

            def __getitem__(self, key):
                if isinstance(key, tuple):
                    row_selector, col_selector = key
                    selected = self.values[row_selector]
                    return FakeTensor([row[col_selector] for row in selected])
                selected = self.values[key]
                return FakeTensor(selected) if isinstance(selected, list) else selected

        class DistributedStub:
            @staticmethod
            def is_initialized():
                return False

            @staticmethod
            def get_rank():
                return 0

        def make_experience(rollout_uid, loss_values, reference_values):
            return types.SimpleNamespace(
                metadata={
                    "task84_row_records": [
                        {
                            "rollout_uid": rollout_uid,
                            "task_id": "t-r2",
                            "training_prompt_token_ids": [1],
                            "training_response_token_ids": [10, 11, 90],
                            "token_regions": [
                                {"region": "action", "turn_index": 0},
                                {"region": "action", "turn_index": 0},
                                {"region": "observation", "turn_index": 0},
                            ],
                            "turn_span_mapping_valid": True,
                            "template_mirror_exact": True,
                            "rendered_token_ids_equal_training_response": True,
                            "template_mapping_error": None,
                            "independent_region_mapping_status": "PASS",
                            "sampling_turns": [
                                {
                                    "turn_index": 0,
                                    "action_start": 0,
                                    "action_end": 2,
                                    "sampled_token_ids": [10, 11],
                                    "sampling_prompt_token_ids": [1],
                                }
                            ],
                            "policy_version": 0,
                        }
                    ]
                },
                sequences=FakeTensor([[1, 10, 11, 90]]),
                num_actions=3,
                action_mask=FakeTensor([[1, 1, 1]]),
                loss_mask=FakeTensor([loss_values]),
                action_log_probs=FakeTensor([[-0.1, -0.2, -0.3]]),
                base_action_log_probs=(
                    FakeTensor([reference_values]) if reference_values is not None else None
                ),
                advantages=FakeTensor([[0.5, 0.5, 0.0]]),
            )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fn = _load_method_from_class_source(
                CANDIDATE / "workers" / "worker.py",
                "PolicyWorkerBase",
                "_task84_record_policy_tokens",
                {
                    "diagnostics_root": lambda: root,
                    "rollout_token_records": diag.rollout_token_records,
                    "append_jsonl_fsync": diag.append_jsonl_fsync,
                    "torch": types.SimpleNamespace(distributed=DistributedStub),
                },
            )
            fake_self = types.SimpleNamespace(
                mesh_rank=types.SimpleNamespace(dp=0),
                cfg=types.SimpleNamespace(
                    trainer=types.SimpleNamespace(
                        algorithm=types.SimpleNamespace(use_kl_loss=True)
                    )
                ),
                actor_loss_fn=types.SimpleNamespace(
                    clip_eps_low=0.2,
                    clip_eps_high=0.2,
                    loss_type="regular",
                    clip_ratio_c=3.0,
                ),
            )
            cases = (
                (
                    make_experience("r2-observation-mask", [1, 1, 1], [-1.0, -2.0, -3.0]),
                    [[-1.1, -2.1, -3.1]],
                    "token identity",
                ),
                (
                    make_experience("r2-missing-reference", [1, 1, 0], None),
                    [[-1.1, -2.1, -3.1]],
                    "probability validation",
                ),
            )
            for experience, current, message in cases:
                optimizer_calls = []

                def guarded_optimizer_path():
                    fn(
                        fake_self,
                        experience,
                        global_step=1,
                        local_step=0,
                        ppo_pass=0,
                        current_logprobs=FakeTensor(current),
                    )
                    optimizer_calls.append("optimizer_step")

                with self.assertRaisesRegex(RuntimeError, message):
                    guarded_optimizer_path()
                self.assertEqual(optimizer_calls, [])

            evidence_path = root / "token_alignment.rank0.dp0.jsonl"
            self.assertTrue(evidence_path.exists())
            evidence = [
                json.loads(line) for line in evidence_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(evidence), 2)
            self.assertEqual(
                evidence[0]["summary"]["loss_mask_outside_validated_action_span_or_wrong_region"],
                [2],
            )
            self.assertFalse(evidence[0]["summary"]["token_identity_pass"])
            self.assertTrue(evidence[0]["summary"]["probability_validation_pass"])
            self.assertTrue(evidence[1]["summary"]["token_identity_pass"])
            self.assertFalse(evidence[1]["summary"]["probability_validation_pass"])
            reference_check = evidence[1]["summary"]["probability_checks"]["reference_logprobs"]
            self.assertTrue(reference_check["required"])
            self.assertFalse(reference_check["present"])

    def test_task84_driver_uses_all_worker_status_before_authorizing_b1(self):
        source = CANDIDATE / "trainer.py"
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "RayPPOTrainer")
        train = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "train")
        text = ast.unparse(train)
        self.assertIn("task84_guard_status", text)
        self.assertIn("validate_task84_worker_update_status", text)
        self.assertIn("optimizer_update_all_workers.jsonl", text)
        self.assertNotIn("status.get(", text)
        self.assertLess(text.index("validate_task84_worker_update_status"), text.index("record_optimizer_result(attempts=1, applied=1)"))

    def test_blocking_broadcast_thread_keeps_receiver_rpc_scheduled(self):
        source = CANDIDATE / "workers" / "fsdp_worker.py"
        broadcast_entered = threading.Event()
        receiver_ran_during_broadcast = []
        receiver_release = threading.Event()

        class Payload:
            shape = (2,)
            data = "payload-data"

            def to(self, *_args, **_kwargs):
                return self

            def contiguous(self):
                return self

        class DistributedStub:
            @staticmethod
            def get_rank():
                return 0

            @staticmethod
            def broadcast(*_args, **_kwargs):
                broadcast_entered.set()
                if not receiver_release.wait(timeout=2):
                    raise TimeoutError("receiver RPC was not scheduled during blocking broadcast")

            @staticmethod
            def barrier():
                return None

        class Client:
            async def update_named_weight(self, request):
                receiver_ran_during_broadcast.append(broadcast_entered.is_set())
                receiver_release.set()
                return [{
                    "task84_load_ack": True,
                    "task84_policy_version": request["extras"]["task84_policy_version"],
                    "name": request["name"],
                    "dtype": request["dtype"],
                    "shape": list(request["shape"]),
                    "tensor_sha256": request["extras"]["task84_tensor_sha256"],
                    "worker_gpu_uuid": "gpu-test-0",
                }]

        torch_stub = types.SimpleNamespace(
            uint8="uint8",
            cuda=types.SimpleNamespace(current_device=lambda: "cuda:0", empty_cache=lambda: None),
            distributed=DistributedStub,
        )
        fn = _load_method_from_class_source(
            source,
            "FSDPPolicyRayActorBase",
            "broadcast_to_inference_engines",
            {
                "asyncio": asyncio,
                "torch": torch_stub,
                "DTensor": type("DTensor", (), {}),
                "FSDP": object,
                "StateDictType": types.SimpleNamespace(SHARDED_STATE_DICT=1),
                "ShardedStateDictConfig": lambda: object(),
                "fsdp_version": lambda _model: 2,
                "str_to_torch_dtype": lambda value: value,
                "diagnostics_root": lambda: Path(tempfile.gettempdir()),
                "tensor_payload_sha256": lambda *_args: "payload-sha256",
                "flatten_records": diag.flatten_records,
                "validate_tensor_acks": diag.validate_tensor_acks,
                "tensor_manifest_sha256": diag.tensor_manifest_sha256,
                "append_jsonl_fsync": lambda *_args: None,
            },
        )
        fake_self = types.SimpleNamespace(
            cfg=types.SimpleNamespace(
                generator=types.SimpleNamespace(enable_prefix_caching=False, model_dtype="bfloat16"),
                trainer=types.SimpleNamespace(placement=types.SimpleNamespace(colocate_all=False)),
            ),
            model=types.SimpleNamespace(model=types.SimpleNamespace(state_dict=lambda: {"layer.weight": Payload()})),
            use_cuda_ipc=False,
            _model_update_group=object(),
        )
        result = asyncio.run(asyncio.wait_for(fn(fake_self, Client(), task84_policy_version=3), timeout=3))
        self.assertTrue(broadcast_entered.is_set())
        self.assertEqual(receiver_ran_during_broadcast, [True])
        self.assertEqual(result["task84_policy_version"], 3)

    def test_worker_signature_and_second_update_gate_precede_model_access(self):
        guard_calls = []

        class Guard:
            def before_policy_forward(self):
                guard_calls.append("guard")
                raise RuntimeError("one-update gate")

        class ModelSpy:
            def __init__(self):
                self.train_calls = 0
                self.forward_calls = 0

            def train(self):
                self.train_calls += 1

            def __call__(self, *_args, **_kwargs):
                self.forward_calls += 1

        class ExperienceSpy:
            def to_device(self, _device):
                raise AssertionError("guard must run before device transfer")

        fn = _load_method_from_class_source(
            CANDIDATE / "workers" / "worker.py",
            "PolicyWorkerBase",
            "training_step",
            {"Dict": dict, "Experience": object},
        )
        self.assertEqual(
            list(inspect.signature(fn).parameters),
            ["self", "experience", "global_step", "local_step", "accumulation_steps", "ppo_pass"],
        )
        model = ModelSpy()
        fake_self = types.SimpleNamespace(model=model, _task84_optimizer_guard=Guard())
        with self.assertRaisesRegex(RuntimeError, "one-update gate"):
            fn(fake_self, ExperienceSpy(), 1, 0, 1)
        self.assertEqual(guard_calls, ["guard"])
        self.assertEqual(model.train_calls, 0)
        self.assertEqual(model.forward_calls, 0)

    def test_actual_vllm_adapter_default_and_diagnostic_return_contracts(self):
        source = CANDIDATE / "inference_engines" / "vllm" / "vllm_engine.py"
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "BaseVLLMInferenceEngine")
        method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "_postprocess_outputs")
        module_ast = ast.Module(body=[method], type_ignores=[])
        ast.fix_missing_locations(module_ast)

        class InferenceEngineOutput(dict):
            def __init__(self, responses, stop_reasons):
                super().__init__(responses=responses, stop_reasons=stop_reasons)

        def run(root):
            namespace = {
                "List": list,
                "hashlib": hashlib,
                "InferenceEngineOutput": InferenceEngineOutput,
                "diagnostics_root": lambda: root,
            }
            exec(compile(module_ast, str(source), "exec"), namespace)
            engine = types.SimpleNamespace()
            engine._postprocess_outputs = types.MethodType(namespace["_postprocess_outputs"], engine)
            resp = types.SimpleNamespace(
                text="echo ok", finish_reason="stop", token_ids=[7, 8], logprobs=None
            )
            return engine._postprocess_outputs(
                [types.SimpleNamespace(outputs=[resp])],
                prompt_token_ids=[[1, 2]],
                sampling_params=types.SimpleNamespace(temperature=0.7, top_p=0.95, max_tokens=64),
            )

        legacy = run(None)
        self.assertEqual(set(legacy), {"responses", "stop_reasons"})
        self.assertEqual(legacy["responses"], ["echo ok"])
        with tempfile.TemporaryDirectory() as directory:
            diagnostic = run(Path(directory))
        self.assertEqual(set(diagnostic), {"responses", "stop_reasons", "task84_sampling"})
        self.assertEqual(diagnostic["task84_sampling"][0]["sampled_token_ids"], [7, 8])
        self.assertEqual(diagnostic["task84_sampling"][0]["sampling"]["temperature"], 0.7)
        self.assertEqual(diagnostic["task84_sampling"][0]["sampling"]["top_p"], 0.95)


if __name__ == "__main__":
    unittest.main()
