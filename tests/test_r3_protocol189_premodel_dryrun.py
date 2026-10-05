from __future__ import annotations

import ast
import importlib.util
import inspect
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_lightweight_executor():
    path = ROOT / "scripts/r3_sft_protocol189_premodel.py"
    spec = importlib.util.spec_from_file_location("r3_protocol189_premodel_under_test", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load executor: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Protocol189PremodelDryrunTests(unittest.TestCase):
    def test_executor_import_is_model_runtime_free(self):
        before = {name for name in sys.modules if name in {"torch", "transformers", "ray", "vllm"}}
        load_lightweight_executor()
        after = {name for name in sys.modules if name in {"torch", "transformers", "ray", "vllm"}}
        self.assertEqual(after, before)

    def test_only_dryrun_command_is_exposed(self):
        executor = load_lightweight_executor()
        source = inspect.getsource(executor.main)
        tree = ast.parse(source)
        long_options = {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value.startswith("--")
        }
        self.assertEqual(long_options, {"--project-root", "--dry-run-before-model-load"})
        self.assertFalse(hasattr(executor, "dispatch"))

    def test_protocol_roots_are_distinct_from_consumed_attempt05(self):
        executor = load_lightweight_executor()
        self.assertNotEqual(executor.P189_RUN_ROOT, executor.P187_RUN_ROOT)
        self.assertNotEqual(executor.P189_ENDPOINT_ROOT, executor.P187_RUN_ROOT)
        self.assertNotEqual(executor.P189_STATUS_ROOT, executor.P187_RUN_ROOT)
        self.assertIn("protocol189", executor.P189_RUN_ROOT.name)
        self.assertIn("protocol189", executor.P189_ENDPOINT_ROOT.name)
        self.assertIn("protocol189", executor.P189_STATUS_ROOT.name)

    def test_protocol189_binding_is_new_and_never_rewrites_legacy_sidecar(self):
        executor = load_lightweight_executor()
        self.assertNotEqual(executor.P189_EXECUTION_BINDING, executor.R3_ROOT / "data/execution_manifest_protocol187.json")
        self.assertEqual(
            executor.P187_BINDING_SHA256,
            "bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae",
        )
        binding = {"status": "R3_PROTOCOL189_EXECUTION_BINDING_FROZEN", "helper": "a" * 64}
        executor.require_exact_binding(binding, dict(binding))
        with self.assertRaises(RuntimeError):
            executor.require_exact_binding(binding, {**binding, "helper": "b" * 64})

    def test_real_trainer_has_claim_then_tokenizer_then_model_boundary(self):
        trainer_path = ROOT / "scripts/r3_train_sft.py"
        tree = ast.parse(trainer_path.read_text(encoding="utf-8"))
        train = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "train"
        )
        calls: list[tuple[int, str, str]] = []
        for node in ast.walk(train):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name):
                calls.append((node.lineno, node.func.id, ""))
                continue
            if not isinstance(node.func, ast.Attribute):
                continue
            owner = node.func.value
            if isinstance(owner, ast.Name):
                calls.append((node.lineno, owner.id, node.func.attr))
        claim = next(row[0] for row in calls if row[1:] == ("claim_shared_run_root", ""))
        tokenizer = next(row[0] for row in calls if row[1:] == ("AutoTokenizer", "from_pretrained"))
        model = next(row[0] for row in calls if row[1:] == ("AutoModelForCausalLM", "from_pretrained"))
        self.assertLess(claim, tokenizer)
        self.assertLess(tokenizer, model)

    def test_boundary_worker_runs_real_train_function_and_intercepts_nccl_only(self):
        worker_path = ROOT / "scripts/r3_sft_protocol189_premodel_worker.py"
        source = worker_path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        attrs = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertIn("trainer", names)
        self.assertIn("train", attrs)
        self.assertIn("PremodelBoundaryReached", names)
        self.assertIn("attach_protocol189_binding", names)
        self.assertIn('kwargs["backend"] = "gloo"', source)
        self.assertIn("AutoTokenizer.from_pretrained", source)
        self.assertIn("AutoModelForCausalLM.from_pretrained", source)
        self.assertIn("torch.cuda.is_initialized()", source)


if __name__ == "__main__":
    unittest.main()
