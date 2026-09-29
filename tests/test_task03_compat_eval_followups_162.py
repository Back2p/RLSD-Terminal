"""Static/model-free tests for Protocol 162 U10/U20 endpoint routing."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/formal_v23"))
import task03_compat_eval_followups_162 as router  # noqa: E402


class FollowupEvalRouter162Tests(unittest.TestCase):
    def test_only_frozen_updates_10_and_20_have_distinct_paths(self) -> None:
        u10 = router.paths(10)
        u20 = router.paths(20)
        self.assertEqual(u10["condition"], "TASK03_GRPO_UPDATE_10")
        self.assertEqual(u20["condition"], "TASK03_GRPO_UPDATE_20")
        self.assertNotEqual(u10["compat"], u20["compat"])
        self.assertNotEqual(u10["run_dir"], u20["run_dir"])
        self.assertNotEqual(u10["authorization"], u20["authorization"])
        for invalid in (5, 15, 21):
            with self.assertRaises(ValueError):
                router.paths(invalid)

    def test_only_one_delegated_endpoint_call_exists(self) -> None:
        source = Path(router.__file__).read_text()
        tree = ast.parse(source)
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "run_base"
        ]
        self.assertEqual(len(calls), 1)
        self.assertIsInstance(calls[0].func.value, ast.Name)
        self.assertEqual(calls[0].func.value.id, "evaluator")
        self.assertNotIn("LLM(", source)
        self.assertNotIn(".generate(", source)
        self.assertNotIn("u5_router.write_new_json", source)
        self.assertEqual(source.count("evaluator.write_new_json("), 2)

    def test_gate_e_hash_set_is_checkpoint_specific_and_complete(self) -> None:
        expected_names = {
            "original_export_file_hashes_u{u}.json",
            "compat_export_file_hashes_u{u}.json",
            "metadata_only_diff_u{u}.json",
            "model_free_preflight_u{u}.json",
        }
        for update in (10, 20):
            names = set(router.GATE_E_HASHES[update])
            self.assertEqual(
                names,
                {name.format(u=update) for name in expected_names},
            )


if __name__ == "__main__":
    unittest.main()
