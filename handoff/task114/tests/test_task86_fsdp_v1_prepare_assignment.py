"""CPU-only regression for the pinned Transformers 4.53.0 FSDP-v1 path.

Run with PYTHONPATH pointed at the Recovery-03 Transformers overlay and
TASK86_RECOVERY03_BASE_TRAINER pointing at the unmodified pinned trainer.py.
No model, CUDA operation, process group, or training batch is created.
"""
from __future__ import annotations

import difflib
import hashlib
import inspect
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

import transformers.trainer as trainer_module
from transformers import Trainer


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class StopBeforeForward(Exception):
    pass


class DummyModel:
    def train(self):
        return self


class DummyState:
    def __init__(self, stateful_callbacks=None):
        self.is_hyper_param_search = False
        self.train_batch_size = None

    def compute_steps(self, args, max_steps):
        return None


class DummyScheduler:
    def step(self):
        return None


class DummyAccelerator:
    def __init__(self, original, prepared, optimizer):
        self.original = original
        self.prepared = prepared
        self.optimizer = optimizer
        self.mixed_precision = "bf16"
        self.state = types.SimpleNamespace(
            fsdp_plugin=types.SimpleNamespace(fsdp_version=1)
        )
        self.prepare_calls = []

    def free_memory(self):
        return None

    def prepare(self, value):
        self.prepare_calls.append(value)
        if value is self.original:
            return self.prepared
        if value is self.optimizer:
            return self.optimizer
        raise AssertionError(f"unexpected accelerator.prepare input: {value!r}")


class DummyLoader:
    def __len__(self):
        return 1


def build_trainer():
    original = DummyModel()
    prepared = DummyModel()
    optimizer = object()
    trainer = object.__new__(Trainer)
    trainer.model = original
    trainer.model_wrapped = original
    trainer.optimizer = optimizer
    trainer.lr_scheduler = DummyScheduler()
    trainer.accelerator = DummyAccelerator(original, prepared, optimizer)
    trainer._memory_tracker = types.SimpleNamespace(start=lambda: None)
    trainer.callback_handler = types.SimpleNamespace(callbacks=[])
    trainer.control = object()
    trainer._created_lr_scheduler = False
    trainer.is_fsdp_enabled = True
    trainer.is_fsdp_xla_enabled = False
    trainer.is_fsdp_xla_v2_enabled = False
    trainer.is_tp_enabled = False
    trainer.is_deepspeed_enabled = False
    trainer.use_apex = False
    trainer.args = types.SimpleNamespace(
        auto_find_batch_size=False,
        gradient_checkpointing=False,
        gradient_checkpointing_kwargs=None,
        include_tokens_per_second=False,
        debug=[],
        gradient_accumulation_steps=1,
        max_grad_norm=1.0,
    )
    trainer._wrap_model = lambda model: model
    trainer.get_train_dataloader = lambda: DummyLoader()
    trainer.get_total_train_batch_size = lambda args: 8
    trainer.set_initial_training_values = lambda args, loader, batch: (
        1, 1, 1, 1, True, 1, 1
    )
    trainer._fsdp_qlora_plugin_updates = lambda: None
    trainer.create_optimizer_and_scheduler = lambda **kwargs: None
    return trainer, original, prepared


def assert_prepared_wrapper(model, trainer_model, trainer_model_wrapped, prepared):
    if not (model is prepared and trainer_model is prepared and
            trainer_model_wrapped is prepared):
        raise AssertionError("FSDP forward references do not all resolve to prepared wrapper")


class FSDPV1PrepareAssignmentTests(unittest.TestCase):
    def test_installed_overlay_is_exactly_one_upstream_style_assignment_change(self):
        base = Path(os.environ["TASK86_RECOVERY03_BASE_TRAINER"])
        patched = Path(inspect.getfile(Trainer)).resolve()
        self.assertEqual(sha256(base), os.environ["TASK86_RECOVERY03_BASE_SHA256"])
        self.assertEqual(sha256(patched), os.environ["TASK86_RECOVERY03_PATCHED_SHA256"])
        base_lines = base.read_text(encoding="utf-8").splitlines()
        patched_lines = patched.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(base_lines), len(patched_lines))
        changes = [(old, new) for old, new in zip(base_lines, patched_lines) if old != new]
        self.assertEqual(changes, [(
            "                    self.model = self.accelerator.prepare(self.model)",
            "                    model = self.accelerator.prepare(self.model)",
        )])

    def test_real_inner_training_loop_keeps_prepared_wrapper_before_first_forward(self):
        trainer, original, prepared = build_trainer()
        source, first_line = inspect.getsourcelines(Trainer._inner_training_loop)
        assignment_index = next(
            i for i, line in enumerate(source)
            if line.strip() == "self.model = self.model_wrapped = model"
        )
        post_assignment_index = next(
            i for i in range(assignment_index + 1, len(source))
            if source[i].strip() and not source[i].lstrip().startswith("#")
        )
        post_assignment_line = first_line + post_assignment_index
        captured = {}

        def trace(frame, event, arg):
            if frame.f_code is Trainer._inner_training_loop.__code__ and event == "line":
                if frame.f_lineno == post_assignment_line:
                    captured["trainer"] = frame.f_locals["self"]
                    captured["local_model"] = frame.f_locals["model"]
                    raise StopBeforeForward
            return trace

        with patch.object(trainer_module, "TrainerState", DummyState), \
             patch.object(trainer_module, "unwrap_model", lambda model, **kwargs: model):
            sys.settrace(trace)
            try:
                with self.assertRaises(StopBeforeForward):
                    trainer._inner_training_loop(
                        batch_size=8, args=trainer.args, resume_from_checkpoint=None,
                        trial=None, ignore_keys_for_eval=None,
                    )
            finally:
                sys.settrace(None)

        self.assertIs(captured["trainer"], trainer)
        self.assertIs(captured["local_model"], prepared)
        assert_prepared_wrapper(
            captured["local_model"], trainer.model, trainer.model_wrapped, prepared
        )
        self.assertIn(original, trainer.accelerator.prepare_calls)
        self.assertEqual(len(trainer.accelerator.prepare_calls), 2)

    def test_stale_unwrapped_reference_is_rejected(self):
        original = DummyModel()
        prepared = DummyModel()
        with self.assertRaisesRegex(AssertionError, "prepared wrapper"):
            assert_prepared_wrapper(original, original, original, prepared)


if __name__ == "__main__":
    unittest.main(verbosity=2)
