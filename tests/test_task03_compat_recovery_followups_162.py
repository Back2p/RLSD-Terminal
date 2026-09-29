"""Model-free unit tests for the Protocol 162 U10/U20 copy helper."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/formal_v23"))
import task03_compat_recovery_followups_162 as recovery  # noqa: E402


class FollowupCompatibility162Tests(unittest.TestCase):
    def test_config_transform_changes_only_architecture_string(self) -> None:
        original = (
            b'{\n  "architectures": ["FSDPQwen3ForCausalLM"],\n'
            b'  "model_type": "qwen3",\n  "hidden_size": 8\n}\n'
        )
        transformed = recovery.transform_config(original)
        expected = original.replace(
            b'"FSDPQwen3ForCausalLM"', b'"Qwen3ForCausalLM"', 1
        )
        self.assertEqual(transformed, expected)
        self.assertEqual(json.loads(transformed)["model_type"], "qwen3")
        self.assertEqual(
            json.loads(transformed)["architectures"], ["Qwen3ForCausalLM"]
        )

    def test_u10_u20_gate_a_makes_unique_architecture_only_copies(self) -> None:
        config = (
            b'{\n  "architectures": ["FSDPQwen3ForCausalLM"],\n'
            b'  "model_type": "qwen3",\n  "hidden_size": 8\n}\n'
        )
        expected_source = hashlib.sha256(config).hexdigest()
        expected_compat = hashlib.sha256(recovery.transform_config(config)).hexdigest()
        with tempfile.TemporaryDirectory(prefix="task03-followups-162-") as tmp:
            root = Path(tmp)
            for update in (10, 20):
                source, compat, evidence = recovery.paths(root, update)
                source.mkdir(parents=True)
                (source / "config.json").write_bytes(config)
                (source / "model.safetensors.index.json").write_bytes(b'{"weight_map":{}}\n')
                (source / "shard.safetensors").write_bytes(b"fixture")
                with patch.object(recovery, "MIN_FREE_BYTES", 1), patch.object(
                    recovery, "EXPECTED_SOURCE_CONFIG_SHA256", expected_source
                ), patch.object(recovery, "EXPECTED_COMPAT_CONFIG_SHA256", expected_compat):
                    result = recovery.gate_a(root, update)
                self.assertEqual(
                    result["status"], f"TASK03_U{update}_COMPAT_COPY_METADATA_ONLY_PASS"
                )
                self.assertEqual((source / "config.json").read_bytes(), config)
                self.assertEqual(
                    (compat / "config.json").read_bytes(), recovery.transform_config(config)
                )
                self.assertEqual(
                    (source / "shard.safetensors").read_bytes(),
                    (compat / "shard.safetensors").read_bytes(),
                )
                self.assertTrue((evidence / f"metadata_only_diff_u{update}.json").is_file())

    def test_only_frozen_u10_and_u20_are_accepted(self) -> None:
        with self.assertRaises(ValueError):
            recovery.paths(Path("/tmp/task"), 5)
        with self.assertRaises(ValueError):
            recovery.paths(Path("/tmp/task"), 15)


if __name__ == "__main__":
    unittest.main()
