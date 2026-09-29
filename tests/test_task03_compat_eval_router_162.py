"""Static regression checks for the Protocol 162 one-shot eval router."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROUTER = ROOT / "scripts/formal_v23/task03_compat_eval_162.py"
EVIDENCE = ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/compat_recovery_162"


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
        self.assertIn("TASK03_U5_COMPAT_EVAL_AUTHORIZED_attempt03.json", self.source)
        self.assertIn("if PREFLIGHT.exists() or RESOURCE_PREFLIGHT.exists()", self.source)

    def test_authorization_hashes_match_router_and_frozen_preflights(self) -> None:
        auth = json.loads((EVIDENCE / "TASK03_U5_COMPAT_EVAL_AUTHORIZED_attempt03.json").read_text())
        preflight = EVIDENCE / "eval_preflight_u5.json"
        resource = EVIDENCE / "eval_resource_preflight_u5_attempt03.json"
        expected_manifest = next(
            ast.literal_eval(node.value)
            for node in self.tree.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "EXPECTED_MANIFEST_SHA256"
        )
        frozen_manifest = ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_eval_manifest.json"
        self.assertEqual(auth["eval_manifest_sha256"], expected_manifest)
        self.assertEqual(hashlib.sha256(frozen_manifest.read_bytes()).hexdigest(), expected_manifest)
        self.assertEqual(auth["preflight_sha256"], hashlib.sha256(preflight.read_bytes()).hexdigest())
        self.assertEqual(auth["resource_preflight_sha256"], hashlib.sha256(resource.read_bytes()).hexdigest())
        self.assertEqual(auth["compat_router_sha256"], hashlib.sha256(ROUTER.read_bytes()).hexdigest())
        self.assertEqual(auth["endpoint_trajectories"], 40)

    def test_router_contains_no_generation_call_site(self) -> None:
        self.assertIsNone(re.search(r"\.generate\s*\(", self.source))


if __name__ == "__main__":
    unittest.main()
