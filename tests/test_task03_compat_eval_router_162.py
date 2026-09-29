"""Static regression checks for the Protocol 162 one-shot eval router."""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROUTER = ROOT / "scripts/formal_v23/task03_compat_eval_162.py"


class CompatEvalRouter162Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = ROUTER.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def test_base_and_export_config_hashes_are_distinct_and_correctly_routed(self) -> None:
        constants = {
            node.targets[0].id: ast.literal_eval(node.value)
            for node in self.tree.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in {
                "BASE_MODEL_CONFIG_SHA256",
                "SOURCE_EXPORT_CONFIG_SHA256",
            }
        }
        self.assertEqual(
            constants,
            {
                "BASE_MODEL_CONFIG_SHA256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
                "SOURCE_EXPORT_CONFIG_SHA256": "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8",
            },
        )
        self.assertIn("!= SOURCE_EXPORT_CONFIG_SHA256", self.source)
        self.assertIn('report["base_model_config_sha256"] = BASE_MODEL_CONFIG_SHA256', self.source)

    def test_resource_snapshots_are_attempt_scoped_and_exclusive(self) -> None:
        self.assertIn("eval_resource_preflight_u5_attempt03.json", self.source)
        self.assertIn("TASK03_U5_COMPAT_EVAL_AUTHORIZED_attempt02.json", self.source)
        self.assertIn("if PREFLIGHT.exists() or RESOURCE_PREFLIGHT.exists()", self.source)

    def test_router_contains_no_generation_call_site(self) -> None:
        self.assertIsNone(re.search(r"\.generate\s*\(", self.source))


if __name__ == "__main__":
    unittest.main()
